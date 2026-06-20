"""
agents/fraud/cumcum_detector.py
=================================
CumCumDetectorAgent — Détection de fraude fiscale aux dividendes (CumCum/CumEx)
et de rogue trading par Isolation Forest.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCHÉMA CUMCUM (Arbitrage de Dividendes)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Une entité étrangère détient des actions françaises soumises à retenue
à la source (art. 119bis CGI, ~30%). Pour éviter cette retenue :

    J-5 à J-1   Entité étrangère VEND les titres à une entité française
    J0          L'entité française perçoit le dividende (sans retenue)
    J+1 à J+5   L'entité française re-VEND les titres à l'entité étrangère
    → Le gain fiscal est partagé : la retenue a été évitée illégalement

Signaux détectés :
    ① Volume spike z-score > 2.5σ sur actions françaises (ISIN FR*)
    ② Contrepartie dans pays à fiscalité favorable (LU, IE, NL, CH...)
    ③ Aller-retour court terme (< 10 jours), quantités quasi-identiques
    ④ Concentration temporelle autour de la date ex-dividende (±5j)
    ⑤ Notionnel ≥ 500 000€ (seuil DAC6)

Réglementation :
    - Art. 119bis du CGI — retenue à la source sur dividendes non-résidents
    - DAC6 Hallmark E3 (Directive 2018/822/UE) — dispositifs transfrontaliers
    - MAR Règlement 596/2014 — manipulation de marché
    - FATF R.12 — PEP et banque correspondante

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ROGUE TRADING (Isolation Forest)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Détecte les trades atypiques (prix/volume/notionnel) pouvant indiquer
une fraude interne ou une prise de position non autorisée.

En production :
    - Remplacer _generate_mock_trades() par API Murex / FO system
    - Enrichir avec l'API Euronext pour le calendrier dividendes live
    - Intégrer avec le système de surveillance MAR (Market Abuse Regulation)
"""

from __future__ import annotations
import logging
from datetime import date, datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from contracts.schemas import (
    CumCumPattern, FraudAlert, FraudReport, Severity,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Calendrier dividendes (mock Euronext)
# En prod : GET https://api.euronext.com/dividends?market=XPAR
# ─────────────────────────────────────────────

_DIVIDEND_CALENDAR: list[dict] = [
    {"isin": "FR0000120271", "ticker": "TTE",  "name": "TotalEnergies",    "ex_div_date": date(2026, 3, 18),  "amount_eur": 0.79},
    {"isin": "FR0000131104", "ticker": "BNP",  "name": "BNP Paribas",      "ex_div_date": date(2026, 5, 19),  "amount_eur": 4.60},
    {"isin": "FR0000120628", "ticker": "ACA",  "name": "Crédit Agricole",  "ex_div_date": date(2026, 5, 26),  "amount_eur": 1.05},
    {"isin": "FR0000120737", "ticker": "SAN",  "name": "Sanofi",           "ex_div_date": date(2026, 5,  5),  "amount_eur": 3.76},
    {"isin": "FR0000045072", "ticker": "GLE",  "name": "Société Générale", "ex_div_date": date(2026, 5, 19),  "amount_eur": 1.75},
    {"isin": "FR0000125338", "ticker": "CAP",  "name": "Capgemini",        "ex_div_date": date(2026, 4, 24),  "amount_eur": 3.50},
    {"isin": "FR0011981968", "ticker": "ORA",  "name": "Orange",           "ex_div_date": date(2026, 6,  9),  "amount_eur": 0.30},
    {"isin": "FR0010220475", "ticker": "VIV",  "name": "Vivendi",          "ex_div_date": date(2026, 4, 30),  "amount_eur": 0.25},
]

# Pays à fiscalité favorable (retenue à la source réduite ou nulle)
_FOREIGN_COUNTRIES: frozenset[str] = frozenset({
    "LU",  # Luxembourg       → 0% withholding (directive mère-filiale)
    "IE",  # Irlande          → 0% sous convention fiscale
    "NL",  # Pays-Bas         → 15% → possibilité d'optimisation
    "CH",  # Suisse           → 35% → remboursable sous traité
    "GB",  # Royaume-Uni      → 0% post-Brexit (hors directive)
    "DE",  # Allemagne        → 26.375% → schémas CumEx historiques
    "BE",  # Belgique         → 30% → schémas de prêt de titres
    "US",  # États-Unis       → 15% → FATCA
    "SG",  # Singapour        → 0%  → centres financiers offshore
    "HK",  # Hong-Kong        → 0%  → centres financiers offshore
    "KY",  # Caïmans          → 0%  → paradis fiscal
    "JE",  # Jersey           → 0%  → paradis fiscal
    "BM",  # Bermudes         → 0%  → paradis fiscal
})

# ─────────────────────────────────────────────
# Paramètres de détection
# ─────────────────────────────────────────────

_WINDOW_DAYS      = 5       # fenêtre ±5j autour de la date ex-dividende
_ZSCORE_THRESHOLD = 2.5     # seuil z-score volume (>2.5σ = anormal)
_MIN_NOTIONAL_EUR = 500_000 # seuil minimal pour alerte (€) — aligné DAC6
_ROUNDTRIP_TOL    = 0.02    # tolérance aller-retour : quantités à ±2% pour matcher
_WITHHOLDING_RATE = 0.30    # art. 119bis CGI — taux standard France
_IF_CONTAMINATION = 0.08    # Isolation Forest : 8% de trades attendus anormaux


class CumCumDetectorAgent:
    """
    Détecte les schémas de fraude CumCum/CumEx et de rogue trading.

    Usage :
        agent  = CumCumDetectorAgent()
        report = agent.run(run_date)
        # Ou avec trades externes :
        report = agent.run(run_date, fo_trades_df=my_dataframe)
    """

    def run(
        self,
        run_date:     date,
        fo_trades_df: Optional[pd.DataFrame] = None,
        run_id:       str = "",
    ) -> FraudReport:
        logger.info("[CumCum] Démarrage analyse fraude dividendes + rogue trading...")

        if fo_trades_df is None:
            fo_trades_df = self._generate_mock_trades(run_date)

        fo_trades_df = self._preprocess(fo_trades_df)
        total        = len(fo_trades_df)
        fr_trades    = fo_trades_df[fo_trades_df["isin"].str.startswith("FR", na=False)]
        n_fr         = len(fr_trades)

        # ── 1. Détection CumCum ────────────────────────────────────
        cumcum_patterns = self._detect_cumcum(fo_trades_df, fr_trades)

        # ── 2. Rogue Trading (Isolation Forest sur tous les trades) ─
        rogue_alerts = self._detect_rogue_trading(fo_trades_df)

        # ── 3. Consolidation ──────────────────────────────────────
        total_risk     = sum(p.dividend_avoided_eur for p in cumcum_patterns)
        n_critical     = sum(1 for p in cumcum_patterns if p.severity == Severity.CRITICAL)
        n_high         = sum(1 for p in cumcum_patterns if p.severity == Severity.HIGH)
        n_dac6         = sum(1 for p in cumcum_patterns if p.dac6_reportable)

        status = (
            "HIGH_RISK"   if n_critical > 0 or total_risk > 1_000_000 else
            "SUSPICIOUS"  if cumcum_patterns or rogue_alerts else
            "CLEAN"
        )

        logger.info(
            f"[CumCum] Trades={total} | FR={n_fr} | CumCum={len(cumcum_patterns)} "
            f"(crit={n_critical}) | RogueTrading={len(rogue_alerts)} | "
            f"RisqueFiscal={total_risk:,.0f}€ | Status={status}"
        )

        return FraudReport(
            run_id               = run_id or f"fraud_{run_date.isoformat()}",
            run_date             = run_date,
            total_trades_scanned = total,
            fr_equity_trades     = n_fr,
            cumcum_patterns      = cumcum_patterns,
            rogue_trading_alerts = rogue_alerts,
            total_tax_risk_eur   = round(total_risk, 2),
            critical_count       = n_critical,
            high_count           = n_high,
            dac6_patterns_count  = n_dac6,
            status               = status,
        )

    # ──────────────────────────────────────────
    # Détection CumCum
    # ──────────────────────────────────────────

    def _detect_cumcum(
        self,
        all_trades: pd.DataFrame,
        fr_trades:  pd.DataFrame,
    ) -> list[CumCumPattern]:
        patterns: list[CumCumPattern] = []

        for div in _DIVIDEND_CALENDAR:
            isin    = div["isin"]
            ex_div  = div["ex_div_date"]
            w_start = ex_div - timedelta(days=_WINDOW_DAYS)
            w_end   = ex_div + timedelta(days=_WINDOW_DAYS)

            # Trades sur cet ISIN dans la fenêtre ex-div
            mask_win = (
                (fr_trades["isin"] == isin) &
                (fr_trades["trade_date"] >= w_start) &
                (fr_trades["trade_date"] <= w_end)
            )
            window_trades = fr_trades[mask_win].copy()

            if window_trades.empty:
                continue

            # Baseline volume (hors fenêtre)
            mask_out = (fr_trades["isin"] == isin) & ~mask_win
            outside  = fr_trades[mask_out]["quantity"]
            base_mean = outside.mean() if not outside.empty else window_trades["quantity"].mean()
            base_std  = outside.std()  if len(outside) > 1  else base_mean * 0.35
            base_std  = max(base_std, 1.0)

            # Regrouper par contrepartie → identifier aller-retours
            for counterparty, cp_trades in window_trades.groupby("counterparty"):
                country    = cp_trades["counterparty_country"].iloc[0]
                is_foreign = country in _FOREIGN_COUNTRIES

                buys  = cp_trades[cp_trades["side"] == "BUY"]
                sells = cp_trades[cp_trades["side"] == "SELL"]

                # Vérifier aller-retour (round-trip)
                is_round_trip = False
                if not buys.empty and not sells.empty:
                    buy_qty  = buys["quantity"].sum()
                    sell_qty = sells["quantity"].sum()
                    match    = min(buy_qty, sell_qty) / max(buy_qty, sell_qty)
                    is_round_trip = match >= (1 - _ROUNDTRIP_TOL)

                # Ne garder que les cas suspects
                vol_zscore = float(
                    (cp_trades["quantity"].max() - base_mean) / base_std
                )
                notional   = float(cp_trades["notional_eur"].sum())

                if notional < _MIN_NOTIONAL_EUR:
                    continue

                # Score de risque composite [0-1]
                risk_score = self._compute_risk_score(
                    is_foreign, is_round_trip, vol_zscore,
                    abs((ex_div - cp_trades["trade_date"].min()).days),
                    notional,
                )

                if risk_score < 0.35 and not is_round_trip:
                    continue

                # Estimation retenue à la source évitée
                qty_at_risk         = min(
                    buys["quantity"].sum()  if not buys.empty  else 0,
                    sells["quantity"].sum() if not sells.empty else cp_trades["quantity"].max(),
                )
                dividend_avoided    = qty_at_risk * div["amount_eur"] * _WITHHOLDING_RATE
                days_to_ex          = (ex_div - cp_trades["trade_date"].min()).days

                severity = (
                    Severity.CRITICAL if risk_score >= 0.75 and is_foreign and dividend_avoided > 500_000 else
                    Severity.HIGH     if risk_score >= 0.55 and is_foreign else
                    Severity.MEDIUM   if risk_score >= 0.35 else
                    Severity.LOW
                )

                if severity == Severity.LOW and not is_foreign:
                    continue

                pattern = CumCumPattern(
                    trade_ids            = cp_trades["trade_id"].tolist(),
                    isin                 = isin,
                    instrument_name      = div["name"],
                    counterparty         = counterparty,
                    counterparty_country = country,
                    ex_div_date          = ex_div,
                    days_to_ex_div       = days_to_ex,
                    notional_eur         = round(notional, 2),
                    volume_zscore        = round(vol_zscore, 2),
                    is_round_trip        = is_round_trip,
                    dividend_avoided_eur = round(dividend_avoided, 2),
                    withholding_rate     = _WITHHOLDING_RATE,
                    risk_score           = round(risk_score, 3),
                    anomaly_score        = round(-risk_score, 3),
                    severity             = severity,
                    dac6_reportable      = is_foreign and dividend_avoided >= 100_000,
                    description          = self._build_description(
                        div, counterparty, country, days_to_ex,
                        vol_zscore, is_round_trip, dividend_avoided,
                    ),
                )
                patterns.append(pattern)
                logger.warning(
                    f"[CumCum] Pattern {pattern.pattern_id} détecté — {div['name']} "
                    f"({isin}) | {counterparty} ({country}) | "
                    f"Risque fiscal: {dividend_avoided:,.0f}€ | Sév: {severity}"
                )

        return patterns

    # ──────────────────────────────────────────
    # Rogue Trading (Isolation Forest)
    # ──────────────────────────────────────────

    def _detect_rogue_trading(self, df: pd.DataFrame) -> list[FraudAlert]:
        """
        Isolation Forest multivariée sur [price, quantity, notional, price_deviation].
        Détecte les trades avec combinaison atypique de prix/volume pouvant indiquer
        une prise de position non autorisée ou une fraude interne.
        """
        if len(df) < 20:
            return []

        # Features pour l'Isolation Forest
        df = df.copy()
        df["price_deviation"] = df.groupby("isin")["price"].transform(
            lambda x: (x - x.mean()).abs() / (x.std() + 1e-6)
        )

        feature_cols = ["quantity", "price", "notional_eur", "price_deviation"]
        X = df[feature_cols].fillna(0).values

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        clf = IsolationForest(
            n_estimators  = 200,
            contamination = _IF_CONTAMINATION,
            random_state  = 42,
        )
        labels = clf.fit_predict(X_scaled)
        scores = clf.decision_function(X_scaled)

        outliers_idx = np.where(labels == -1)[0]
        alerts: list[FraudAlert] = []

        for idx in outliers_idx:
            row   = df.iloc[idx]
            score = float(scores[idx])

            # Filtrer le bruit : garder seulement les anomalies significatives
            if score > -0.15:
                continue

            severity = (
                Severity.CRITICAL if score < -0.35 else
                Severity.HIGH     if score < -0.25 else
                Severity.MEDIUM
            )

            alerts.append(FraudAlert(
                pattern_type          = "ROGUE_TRADING",
                severity              = severity,
                trade_ids             = [row["trade_id"]],
                instrument            = row.get("isin", "N/A"),
                counterparty          = row.get("counterparty", "N/A"),
                desk                  = row.get("desk", "N/A"),
                notional_eur          = round(float(row["notional_eur"]), 2),
                anomaly_score         = round(score, 4),
                description           = (
                    f"Trade {row['trade_id']} détecté comme outlier multivariée par Isolation Forest "
                    f"(score={score:.4f}). "
                    f"Quantité {row['quantity']:,.0f} × Prix {row['price']:.2f}€ "
                    f"= Notionnel {row['notional_eur']:,.0f}€ — "
                    f"Écart de prix {row['price_deviation']:.2f}σ vs moyenne de l'instrument."
                ),
                recommended_action    = (
                    "Vérification trader autorisée par Compliance. "
                    "Contrôle limit de position desk. "
                    "Escalade Middle-Office si trade non couvert par mandate."
                ),
                escalation_required   = severity in (Severity.CRITICAL, Severity.HIGH),
                regulatory_reference  = "MAR Art. 12 — Manipulation de marché",
            ))
            logger.warning(
                f"[RogueTrading] Trade anormal: {row['trade_id']} | "
                f"Score IF: {score:.4f} | Notionnel: {row['notional_eur']:,.0f}€"
            )

        return alerts

    # ──────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────

    @staticmethod
    def _compute_risk_score(
        is_foreign:    bool,
        is_round_trip: bool,
        vol_zscore:    float,
        days_to_ex:    int,
        notional:      float,
    ) -> float:
        """Score composite CumCum [0-1] pondéré selon les critères réglementaires."""
        score = 0.0
        score += 0.35 * (1.0 if is_foreign    else 0.0)
        score += 0.25 * (1.0 if is_round_trip else 0.0)
        score += 0.20 * min(1.0, max(0.0, vol_zscore) / 5.0)
        score += 0.12 * (1.0 if days_to_ex <= 2 else 0.7 if days_to_ex <= 4 else 0.3)
        score += 0.08 * min(1.0, notional / 5_000_000)
        return round(score, 4)

    @staticmethod
    def _build_description(
        div:           dict,
        counterparty:  str,
        country:       str,
        days_to_ex:    int,
        vol_zscore:    float,
        is_round_trip: bool,
        tax_avoided:   float,
    ) -> str:
        rt_str = "Aller-retour (round-trip) confirmé — " if is_round_trip else ""
        return (
            f"{rt_str}Activité suspecte sur {div['name']} (ISIN {div['isin']}) "
            f"avec la contrepartie {counterparty} ({country}). "
            f"Volume {vol_zscore:.1f}σ au-dessus de la normale, "
            f"détecté {days_to_ex}j avant la date ex-dividende "
            f"({div['ex_div_date']} — dividende {div['amount_eur']}€/action). "
            f"Retenue à la source potentiellement évitée : "
            f"{tax_avoided:,.0f}€ (taux {_WITHHOLDING_RATE:.0%}, art. 119bis CGI). "
            f"{'Reporting DAC6 Hallmark E3 requis.' if country in _FOREIGN_COUNTRIES else ''}"
        )

    @staticmethod
    def _preprocess(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if "trade_date" in df.columns:
            df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        df["notional_eur"] = df["quantity"] * df["price"]
        if "isin" not in df.columns:
            df["isin"] = "UNKNOWN"
        if "counterparty_country" not in df.columns:
            df["counterparty_country"] = "FR"
        return df

    # ──────────────────────────────────────────
    # Mock data (remplacer par API Murex en prod)
    # ──────────────────────────────────────────

    @staticmethod
    def _generate_mock_trades(run_date: date) -> pd.DataFrame:
        """
        Génère un flux FO réaliste incluant des patterns CumCum suspects
        et des trades normaux. En production : GET /api/murex/trades?date=...
        """
        rng    = np.random.default_rng(seed=int(run_date.strftime("%Y%m%d")) % 9999)
        isins  = [d["isin"] for d in _DIVIDEND_CALENDAR]
        desks  = ["EQUITY_PARIS", "EQUITY_STRATS", "DELTA_ONE", "PRIME_BROK"]
        rows   = []

        # ── Trades normaux (60 lignes) ─────────────────────────────
        for i in range(60):
            isin    = rng.choice(isins)
            country = rng.choice(
                ["FR", "FR", "FR", "FR", "DE", "GB", "US"],
                p=[0.50, 0.12, 0.12, 0.08, 0.08, 0.06, 0.04],
            )
            rows.append({
                "trade_id":            f"FO-{run_date.strftime('%Y%m%d')}-{i+1000:04d}",
                "isin":                isin,
                "side":                rng.choice(["BUY", "SELL"]),
                "quantity":            float(rng.integers(5_000, 80_000)),
                "price":               round(float(rng.uniform(15.0, 180.0)), 2),
                "trade_date":          run_date - timedelta(days=int(rng.integers(0, 45))),
                "counterparty":        f"COUNTER_{country}_{i:04d}",
                "counterparty_country": country,
                "desk":                rng.choice(desks),
                "trader":              f"TRADER_{rng.integers(1, 15):02d}",
            })

        # ── Pattern CumCum #1 — TotalEnergies + LuxCo ─────────────
        # Entité luxembourgeoise vend TTE 3j avant ex-div puis rachète 5j après
        tte_ex = date(2026, 3, 18)
        rows += [
            {
                "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-CC001",
                "isin":                 "FR0000120271",
                "side":                 "BUY",
                "quantity":             480_000.0,      # volume ×6 vs normal
                "price":                58.50,
                "trade_date":           tte_ex - timedelta(days=3),
                "counterparty":         "LUXCO_HOLDINGS_SA",
                "counterparty_country": "LU",
                "desk":                 "DELTA_ONE",
                "trader":               "TRADER_07",
            },
            {
                "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-CC002",
                "isin":                 "FR0000120271",
                "side":                 "SELL",
                "quantity":             479_200.0,      # ≈même quantité (−0.17%)
                "price":                57.80,
                "trade_date":           tte_ex + timedelta(days=5),
                "counterparty":         "LUXCO_HOLDINGS_SA",
                "counterparty_country": "LU",
                "desk":                 "DELTA_ONE",
                "trader":               "TRADER_07",
            },
        ]

        # ── Pattern CumCum #2 — BNP Paribas + Dublin Fund ─────────
        # Fonds irlandais, 2j avant ex-div, notionnel >50M€
        bnp_ex = date(2026, 5, 19)
        rows += [
            {
                "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-CC003",
                "isin":                 "FR0000131104",
                "side":                 "BUY",
                "quantity":             750_000.0,
                "price":                72.10,
                "trade_date":           bnp_ex - timedelta(days=2),
                "counterparty":         "DUBLIN_EQUITY_FUND_IE",
                "counterparty_country": "IE",
                "desk":                 "PRIME_BROK",
                "trader":               "TRADER_03",
            },
            {
                "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-CC004",
                "isin":                 "FR0000131104",
                "side":                 "SELL",
                "quantity":             750_000.0,
                "price":                71.95,
                "trade_date":           bnp_ex + timedelta(days=4),
                "counterparty":         "DUBLIN_EQUITY_FUND_IE",
                "counterparty_country": "IE",
                "desk":                 "PRIME_BROK",
                "trader":               "TRADER_03",
            },
        ]

        # ── Pattern CumCum #3 — Sanofi + Cayman SPV ──────────────
        # SPV Caïmans, 1j avant ex-div, pas d'aller-retour détecté mais volume spike
        san_ex = date(2026, 5, 5)
        rows.append({
            "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-CC005",
            "isin":                 "FR0000120737",
            "side":                 "BUY",
            "quantity":             920_000.0,    # pic très élevé
            "price":                91.40,
            "trade_date":           san_ex - timedelta(days=1),
            "counterparty":         "CAYMAN_ALPHA_FUND_KY",
            "counterparty_country": "KY",
            "desk":                 "EQUITY_STRATS",
            "trader":               "TRADER_11",
        })

        # ── Trade anormal (Rogue Trading candidate) ────────────────
        rows.append({
            "trade_id":             f"FO-{run_date.strftime('%Y%m%d')}-RT001",
            "isin":                 "FR0000125338",   # Capgemini
            "side":                 "BUY",
            "quantity":             4_800_000.0,      # quantité ×100 vs normale
            "price":                198.50,           # prix hors marché (+15%)
            "trade_date":           run_date,
            "counterparty":         "OPAQUE_ENTITY_LU",
            "counterparty_country": "LU",
            "desk":                 "EQUITY_PARIS",
            "trader":               "TRADER_09",
        })

        return pd.DataFrame(rows)
