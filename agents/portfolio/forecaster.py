"""
agents/portfolio/forecaster.py
================================
Agent Forecaster — Gestion de Portefeuille Non-Coté (CIB).

Rôle :
    1. Charge les KPIs des startups du portefeuille (mock réaliste PE/CIB)
    2. Détecte les anomalies via Isolation Forest (scikit-learn)
    3. Projette le chiffre d'affaires sur 6 mois (tendance linéaire + bruit)
    4. Identifie les startups en zone critique (Runway < 6 mois)

Architecture : appelle le Forecaster AVANT le ReportWriter (Groq LLM).
"""

from __future__ import annotations
import logging
import random
from datetime import date, timedelta
from typing import Optional

import numpy as np
from sklearn.ensemble import IsolationForest

from contracts.schemas import (
    AgentStatus, PortfolioAnomaly, PortfolioOutput,
    RunContext, Severity, StartupKPI, TurnoverForecast,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Mock portfolio réaliste CA-CIB Private Equity
# ─────────────────────────────────────────────

MOCK_PORTFOLIO = [
    {
        "startup_id": "PE-001", "name": "PayEdge", "sector": "FinTech",
        "vintage_year": 2021, "investment_eur": 5_000_000, "valuation_eur": 18_000_000,
        "revenue_eur": 2_400_000, "revenue_growth_pct": 42.0,
        "burn_rate_eur": 180_000, "cash_eur": 2_100_000,
        "arr_eur": 2_400_000, "churn_pct": 1.8, "employees": 34,
    },
    {
        "startup_id": "PE-002", "name": "AgriSense", "sector": "AgriTech",
        "vintage_year": 2020, "investment_eur": 3_000_000, "valuation_eur": 7_500_000,
        "revenue_eur": 980_000, "revenue_growth_pct": 18.0,
        "burn_rate_eur": 210_000, "cash_eur": 840_000,  # Runway ~4 mois → CRITICAL
        "arr_eur": None, "churn_pct": None, "employees": 22,
    },
    {
        "startup_id": "PE-003", "name": "MedTrace", "sector": "HealthTech",
        "vintage_year": 2022, "investment_eur": 8_000_000, "valuation_eur": 24_000_000,
        "revenue_eur": 3_100_000, "revenue_growth_pct": 65.0,
        "burn_rate_eur": 320_000, "cash_eur": 5_800_000,
        "arr_eur": 3_100_000, "churn_pct": 0.9, "employees": 51,
    },
    {
        "startup_id": "PE-004", "name": "CarbonLedger", "sector": "GreenTech",
        "vintage_year": 2023, "investment_eur": 2_000_000, "valuation_eur": 4_200_000,
        "revenue_eur": 310_000, "revenue_growth_pct": 120.0,
        "burn_rate_eur": 95_000, "cash_eur": 1_400_000,
        "arr_eur": 310_000, "churn_pct": 3.2, "employees": 12,
    },
    {
        "startup_id": "PE-005", "name": "LogiChain", "sector": "Logistique",
        "vintage_year": 2021, "investment_eur": 4_500_000, "valuation_eur": 9_800_000,
        "revenue_eur": 4_200_000, "revenue_growth_pct": 8.0,
        "burn_rate_eur": 580_000, "cash_eur": 1_160_000,  # Runway ~2 mois → CRITICAL
        "arr_eur": None, "churn_pct": None, "employees": 78,
    },
    {
        "startup_id": "PE-006", "name": "SecureAuth", "sector": "Cybersécurité",
        "vintage_year": 2022, "investment_eur": 6_000_000, "valuation_eur": 22_000_000,
        "revenue_eur": 1_850_000, "revenue_growth_pct": 87.0,
        "burn_rate_eur": 240_000, "cash_eur": 4_320_000,
        "arr_eur": 1_850_000, "churn_pct": 0.5, "employees": 29,
    },
]

# Série historique de CA mensuel (12 mois) pour chaque startup
# Format : liste de 12 valeurs en € (du plus ancien au plus récent)
_REVENUE_HISTORY: dict[str, list[float]] = {
    "PE-001": [155000, 165000, 172000, 178000, 188000, 195000,
               198000, 203000, 210000, 218000, 225000, 230000],
    "PE-002": [72000, 74000, 76000, 79000, 81000, 80000,
               82000, 83000, 85000, 84000, 83000, 82000],   # stagnation récente
    "PE-003": [195000, 210000, 228000, 245000, 255000, 268000,
               272000, 280000, 291000, 298000, 305000, 312000],
    "PE-004": [14000, 18000, 22000, 26000, 30000, 34000,
               36000, 38000, 41000, 44000, 47000, 52000],   # hypercroissance
    "PE-005": [320000, 325000, 330000, 338000, 345000, 350000,
               351000, 350000, 348000, 345000, 342000, 338000],  # déclin
    "PE-006": [92000, 105000, 118000, 128000, 140000, 152000,
               160000, 165000, 171000, 178000, 184000, 190000],
}


class PortfolioForecasterAgent:
    """
    Analyse le portefeuille non-coté et détecte les anomalies KPI.

    Usage:
        agent  = PortfolioForecasterAgent()
        output = agent.run(ctx)
    """

    def __init__(self, seed: int = 42, horizon_months: int = 6):
        self.seed = seed
        self.horizon = horizon_months

    def run(self, ctx: RunContext) -> PortfolioOutput:
        logger.info(f"[PortfolioForecaster] Analyse du portefeuille PE pour {ctx.run_date}...")
        try:
            startups  = self._load_startups()
            anomalies = self._detect_anomalies(startups)
            forecasts = self._build_forecasts(startups)

            critical_count      = sum(1 for a in anomalies if a.severity == Severity.CRITICAL)
            total_invested      = sum(s.investment_eur for s in startups)
            total_valuation     = sum(s.valuation_eur for s in startups)
            avg_runway          = round(
                sum(s.runway_months for s in startups) / len(startups), 1
            ) if startups else 0.0

            logger.info(
                f"[PortfolioForecaster] ✓ {len(startups)} startups | "
                f"{len(anomalies)} anomalies | "
                f"{critical_count} critiques | "
                f"Runway moy. = {avg_runway} mois"
            )

            return PortfolioOutput(
                run_id               = ctx.run_id,
                status               = (AgentStatus.NEEDS_APPROVAL if critical_count > 0
                                        else AgentStatus.WARN if anomalies else AgentStatus.OK),
                as_of_date           = ctx.run_date,
                startups             = startups,
                anomalies            = anomalies,
                forecasts            = forecasts,
                critical_count       = critical_count,
                total_invested_eur   = total_invested,
                total_valuation_eur  = total_valuation,
                avg_runway_months    = avg_runway,
            )
        except Exception as e:
            logger.error(f"[PortfolioForecaster] ✗ Erreur: {e}", exc_info=True)
            return PortfolioOutput(
                run_id=ctx.run_id, status=AgentStatus.ERROR,
                as_of_date=ctx.run_date, startups=[], anomalies=[], forecasts=[],
                critical_count=0, total_invested_eur=0, total_valuation_eur=0,
                avg_runway_months=0,
            )

    # ──────────────────────────────────────────
    # Internals
    # ──────────────────────────────────────────

    def _load_startups(self) -> list[StartupKPI]:
        """Charge le portefeuille mock (à remplacer par requête DB/API)."""
        result = []
        for raw in MOCK_PORTFOLIO:
            runway = round(raw["cash_eur"] / raw["burn_rate_eur"], 1)
            result.append(StartupKPI(
                startup_id         = raw["startup_id"],
                name               = raw["name"],
                sector             = raw["sector"],
                vintage_year       = raw["vintage_year"],
                investment_eur     = raw["investment_eur"],
                valuation_eur      = raw["valuation_eur"],
                revenue_eur        = raw["revenue_eur"],
                revenue_growth_pct = raw["revenue_growth_pct"],
                burn_rate_eur      = raw["burn_rate_eur"],
                cash_eur           = raw["cash_eur"],
                runway_months      = runway,
                arr_eur            = raw.get("arr_eur"),
                churn_pct          = raw.get("churn_pct"),
                employees          = raw.get("employees"),
                last_updated       = date.today(),
            ))
        return result

    def _detect_anomalies(self, startups: list[StartupKPI]) -> list[PortfolioAnomaly]:
        """
        Isolation Forest sur les KPIs numériques clés.
        Détecte aussi automatiquement les runways < 6 mois.
        """
        if not startups:
            return []

        # Features pour l'Isolation Forest
        feature_names = ["revenue_growth_pct", "burn_rate_eur", "runway_months", "revenue_eur"]
        X = np.array([
            [s.revenue_growth_pct, s.burn_rate_eur, s.runway_months, s.revenue_eur]
            for s in startups
        ])

        # Normalisation simple (min-max) pour que les features soient comparables
        X_norm = (X - X.min(axis=0)) / (X.max(axis=0) - X.min(axis=0) + 1e-9)

        clf = IsolationForest(contamination=0.3, random_state=self.seed, n_estimators=100)
        scores = clf.fit(X_norm).score_samples(X_norm)   # score : plus négatif = plus anormal
        labels = clf.predict(X_norm)                       # -1 = anomalie, 1 = normal

        anomalies: list[PortfolioAnomaly] = []

        for i, (startup, score, label) in enumerate(zip(startups, scores, labels)):

            # Runway critique → toujours signalé, même si Isolation Forest ne détecte rien
            if startup.runway_months < 6.0:
                severity = Severity.CRITICAL if startup.runway_months < 3.0 else Severity.HIGH
                anomalies.append(PortfolioAnomaly(
                    startup_id     = startup.startup_id,
                    startup_name   = startup.name,
                    kpi_name       = "runway_months",
                    observed_value = startup.runway_months,
                    expected_range = (6.0, 18.0),
                    anomaly_score  = float(score),
                    severity       = severity,
                    description    = (
                        f"{startup.name} : Runway = {startup.runway_months:.1f} mois "
                        f"(cash={startup.cash_eur/1e6:.1f}M€ / burn={startup.burn_rate_eur/1e3:.0f}k€/mois). "
                        f"{'Action urgente requise.' if severity == Severity.CRITICAL else 'Surveillance renforcée.'}"
                    ),
                ))
                continue

            # Isolation Forest — autres anomalies
            if label == -1:
                # Identifier le KPI le plus déviant
                deviations = np.abs(X_norm[i] - X_norm.mean(axis=0))
                worst_idx  = int(deviations.argmax())
                kpi_name   = feature_names[worst_idx]
                obs_val    = X[i][worst_idx]
                q25, q75   = float(np.percentile(X[:, worst_idx], 25)), float(np.percentile(X[:, worst_idx], 75))

                severity = Severity.HIGH if score < -0.15 else Severity.MEDIUM
                anomalies.append(PortfolioAnomaly(
                    startup_id     = startup.startup_id,
                    startup_name   = startup.name,
                    kpi_name       = kpi_name,
                    observed_value = round(obs_val, 2),
                    expected_range = (round(q25, 2), round(q75, 2)),
                    anomaly_score  = round(float(score), 4),
                    severity       = severity,
                    description    = (
                        f"{startup.name} : KPI '{kpi_name}' = {obs_val:.1f} "
                        f"hors plage attendue [{q25:.1f} – {q75:.1f}] "
                        f"(score Isolation Forest: {score:.3f})."
                    ),
                ))

        return anomalies

    def _build_forecasts(self, startups: list[StartupKPI]) -> list[TurnoverForecast]:
        """Projection CA sur `horizon` mois — tendance linéaire + bruit gaussien."""
        np.random.seed(self.seed)
        forecasts = []

        today = date.today()
        # Générer les labels des 12 derniers mois
        history_labels = []
        for m in range(11, -1, -1):
            d = date(today.year, today.month, 1) - timedelta(days=30 * m)
            history_labels.append(f"{d.year}-{d.month:02d}")

        for startup in startups:
            history = _REVENUE_HISTORY.get(startup.startup_id, [])
            if len(history) < 4:
                continue

            # Ajustement linéaire sur l'historique
            y = np.array(history, dtype=float)
            x = np.arange(len(y))
            coeffs = np.polyfit(x, y, 1)   # [slope, intercept]
            slope, intercept = coeffs

            actuals  = list(zip(history_labels, [round(v, 0) for v in history]))

            # Projection
            proj_labels, proj_vals, lb_vals, ub_vals = [], [], [], []
            noise_std = float(np.std(y) * 0.12)   # 12% de volatilité

            for step in range(1, self.horizon + 1):
                d = date(today.year, today.month, 1) + timedelta(days=30 * step)
                label = f"{d.year}-{d.month:02d}"
                base  = slope * (len(y) + step - 1) + intercept
                base  = max(base, 0)
                proj_labels.append(label)
                proj_vals.append(round(base, 0))
                lb_vals.append(round(max(base - 1.645 * noise_std, 0), 0))
                ub_vals.append(round(base + 1.645 * noise_std, 0))

            forecasts.append(TurnoverForecast(
                startup_id     = startup.startup_id,
                startup_name   = startup.name,
                horizon_months = self.horizon,
                actuals        = actuals,
                projected      = list(zip(proj_labels, proj_vals)),
                lower_bound    = list(zip(proj_labels, lb_vals)),
                upper_bound    = list(zip(proj_labels, ub_vals)),
                model_used     = "linear_trend",
            ))

        return forecasts
