"""
agents/startup_reporter/agent.py
===================================
Agent StartupReporter — Venture & Risk Monitor (CA-CIB CIB).

Rôle :
    Génère automatiquement un rapport KPI Markdown pour une startup
    dès qu'une mise à jour est détectée (trigger: kpi_update) ou à la demande.

KPIs calculés :
    - MRR          : Monthly Recurring Revenue (ARR/12 ou Revenue/12)
    - Burn Multiple : Net Burn / Net New ARR  (< 1.5x = efficient)
    - Rule of 40   : Growth% + Profit Margin% (> 40 = healthy)
    - LTV proxy    : MRR / churn_rate  (si churn disponible)

Triggers :
    "manual"     → Action utilisateur dashboard
    "kpi_update" → Fichier KPI mis à jour (watchdog FileSystemEventHandler en prod)
    "anomaly"    → Isolation Forest a détecté une anomalie sur cette startup
"""

from __future__ import annotations
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from contracts.schemas import (
    AgentStatus, PortfolioAnomaly, ReportStatus, RunContext,
    StartupKPI, StartupReport,
)

logger = logging.getLogger(__name__)

REPORTS_DIR = Path("reports/startup")


class StartupReporterAgent:
    """
    Génère automatiquement des rapports KPI Markdown pour chaque startup.

    Usage (manuel):
        agent  = StartupReporterAgent()
        ctx    = RunContext(run_id="...", run_date=date.today(), ...)
        report = agent.run(ctx, startup, anomalies=[], trigger="manual")

    Usage (trigger KPI update):
        report = agent.watch_and_report(startup, anomalies)
    """

    def run(
        self,
        ctx: RunContext,
        startup: StartupKPI,
        anomalies: list[PortfolioAnomaly] | None = None,
        trigger: str = "manual",
    ) -> StartupReport:
        anomalies = anomalies or []
        logger.info(f"[StartupReporter] Rapport pour {startup.name} — trigger={trigger}")

        # ── KPI computation ───────────────────────────────────
        mrr           = self._compute_mrr(startup)
        burn_multiple = self._compute_burn_multiple(startup, mrr)
        rule_of_40    = self._compute_rule_of_40(startup)
        ltv           = self._compute_ltv(startup, mrr)

        # ── Intelligence ──────────────────────────────────────
        insights   = self._generate_insights(startup, mrr, burn_multiple, rule_of_40, ltv)
        risk_flags = self._detect_risk_flags(startup, anomalies)

        # ── Markdown ──────────────────────────────────────────
        md = self._build_markdown(
            startup, mrr, burn_multiple, rule_of_40, ltv,
            insights, risk_flags, trigger,
        )

        # ── Save to disk ──────────────────────────────────────
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = REPORTS_DIR / f"{startup.startup_id}_{ts}.md"
        path.write_text(md, encoding="utf-8")
        logger.info(f"[StartupReporter] ✓ Rapport sauvegardé → {path}")

        status = (
            ReportStatus.NEEDS_VALIDATION if risk_flags
            else ReportStatus.APPROVED
        )

        return StartupReport(
            startup_id      = startup.startup_id,
            startup_name    = startup.name,
            trigger         = trigger,
            mrr_eur         = mrr,
            mrr_growth_pct  = startup.revenue_growth_pct,
            burn_rate_eur   = startup.burn_rate_eur,
            runway_months   = startup.runway_months,
            burn_multiple   = burn_multiple,
            rule_of_40      = rule_of_40,
            arr_eur         = startup.arr_eur,
            churn_pct       = startup.churn_pct,
            key_insights    = insights,
            risk_flags      = risk_flags,
            report_markdown = md,
            report_status   = status,
        )

    def watch_and_report(
        self,
        startup: StartupKPI,
        anomalies: list[PortfolioAnomaly] | None = None,
    ) -> StartupReport:
        """
        Simule un déclencheur automatique sur mise à jour KPI.
        En production : remplacer par watchdog.FileSystemEventHandler
        sur le répertoire data/kpi_updates/.
        """
        ctx = RunContext(
            run_id       = f"reporter_{startup.startup_id}_{uuid.uuid4().hex[:6]}",
            run_date     = date.today(),
            perimeter    = "STARTUP_REPORTING",
            sources      = ["kpi_feed"],
            triggered_by = "kpi_update",
        )
        return self.run(ctx, startup, anomalies=anomalies, trigger="kpi_update")

    # ──────────────────────────────────────────
    # KPI computation
    # ──────────────────────────────────────────

    def _compute_mrr(self, s: StartupKPI) -> float:
        """MRR = ARR/12 (SaaS) ou Revenue annuel / 12."""
        if s.arr_eur:
            return round(s.arr_eur / 12, 0)
        return round(s.revenue_eur / 12, 0)

    def _compute_burn_multiple(self, s: StartupKPI, mrr: float) -> Optional[float]:
        """
        Burn Multiple = Annual Net Cash Burned / Annual Net New ARR.
        Annual Burn    = burn_rate × 12.
        Annual New ARR = ARR × growth_rate%.
        Benchmark : < 1.0x excellent · 1-1.5x ok · 1.5-2.5x attention · > 2.5x alarmant.
        """
        arr            = mrr * 12
        annual_new_arr = arr * s.revenue_growth_pct / 100
        annual_burn    = s.burn_rate_eur * 12
        if annual_new_arr > 1_000:
            return round(annual_burn / annual_new_arr, 2)
        return None

    def _compute_rule_of_40(self, s: StartupKPI) -> Optional[float]:
        """
        Rule of 40 = Croissance YoY (%) + Marge opérationnelle (%).
        Marge ≈ (Revenue - Burn annuel) / Revenue.
        Benchmark : > 40 excellent · 20-40 acceptable · < 20 insuffisant.
        """
        if not s.revenue_eur:
            return None
        annual_burn    = s.burn_rate_eur * 12
        margin_pct     = (s.revenue_eur - annual_burn) / s.revenue_eur * 100
        return round(s.revenue_growth_pct + margin_pct, 1)

    def _compute_ltv(self, s: StartupKPI, mrr: float) -> Optional[float]:
        """LTV proxy = MRR / churn_rate mensuel (si disponible)."""
        if s.churn_pct and s.churn_pct > 0:
            return round(mrr / (s.churn_pct / 100), 0)
        return None

    # ──────────────────────────────────────────
    # Intelligence
    # ──────────────────────────────────────────

    def _generate_insights(
        self,
        s: StartupKPI,
        mrr: float,
        burn_multiple: Optional[float],
        rule_of_40: Optional[float],
        ltv: Optional[float],
    ) -> list[str]:
        insights = []

        # Runway
        if s.runway_months >= 18:
            insights.append(f"Runway confortable : {s.runway_months:.1f} mois — horizon de levée serein")
        elif s.runway_months >= 12:
            insights.append(f"Runway correct : {s.runway_months:.1f} mois — anticiper la prochaine levée H2")
        elif s.runway_months >= 6:
            insights.append(f"Runway sous surveillance : {s.runway_months:.1f} mois — process de levée à initier")
        else:
            insights.append(f"Runway critique : {s.runway_months:.1f} mois — action immédiate requise")

        # Burn Multiple
        if burn_multiple is not None:
            bm = burn_multiple
            if bm < 1.0:
                insights.append(f"Burn Multiple excellent ({bm:.2f}x) — croissance très capital-efficiente")
            elif bm < 1.5:
                insights.append(f"Burn Multiple dans la norme ({bm:.2f}x)")
            elif bm < 2.5:
                insights.append(f"Burn Multiple élevé ({bm:.2f}x) — optimiser les dépenses commerciales")
            else:
                insights.append(f"Burn Multiple alarmant ({bm:.2f}x) — revoir le modèle d'acquisition client")

        # Croissance
        g = s.revenue_growth_pct
        if g > 100:
            insights.append(f"Hypercroissance : +{g:.0f}% YoY — traction exceptionnelle")
        elif g > 50:
            insights.append(f"Forte croissance : +{g:.0f}% YoY — sur trajectoire Series B")
        elif g > 15:
            insights.append(f"Croissance saine : +{g:.0f}% YoY")
        elif g > 0:
            insights.append(f"Croissance faible : +{g:.0f}% YoY — accélération nécessaire")
        else:
            insights.append(f"Contraction revenue : {g:.0f}% YoY — investigation urgente")

        # Rule of 40
        if rule_of_40 is not None:
            r40 = rule_of_40
            if r40 >= 40:
                insights.append(f"Rule of 40 : {r40:.0f} — entreprise financièrement saine")
            elif r40 >= 20:
                insights.append(f"Rule of 40 : {r40:.0f} — en dessous du seuil optimal (40)")
            else:
                insights.append(f"Rule of 40 : {r40:.0f} — modèle à revoir (seuil: 40)")

        # Churn
        if s.churn_pct is not None:
            if s.churn_pct < 1.0:
                insights.append(f"Churn mensuel faible : {s.churn_pct:.1f}% — rétention client excellente")
            elif s.churn_pct < 3.0:
                insights.append(f"Churn mensuel : {s.churn_pct:.1f}% — dans la norme SaaS B2B")
            else:
                insights.append(f"Churn mensuel élevé : {s.churn_pct:.1f}% — risque d'érosion de la base ARR")

        # LTV
        if ltv is not None:
            insights.append(f"LTV estimée : {ltv/1e3:.0f} k€ par client (proxy MRR/churn)")

        return insights

    def _detect_risk_flags(
        self, s: StartupKPI, anomalies: list[PortfolioAnomaly]
    ) -> list[str]:
        flags = []

        if s.runway_months < 3:
            flags.append(f"CRITICAL: Runway {s.runway_months:.1f} mois — risque de défaut imminent, bridge loan urgent")
        elif s.runway_months < 6:
            flags.append(f"HIGH: Runway {s.runway_months:.1f} mois — bridge ou levée à déclencher en urgence")

        if s.revenue_growth_pct < 0:
            flags.append(f"HIGH: Contraction revenue {s.revenue_growth_pct:.0f}% YoY — investigation opérationnelle")
        elif s.revenue_growth_pct < 10 and s.runway_months < 12:
            flags.append(f"MEDIUM: Croissance faible ({s.revenue_growth_pct:.0f}%) combinée à runway court")

        for a in anomalies:
            if a.startup_id == s.startup_id:
                flags.append(
                    f"{a.severity}: Anomalie ML — {a.kpi_name} = {a.observed_value:.1f} "
                    f"(hors plage [{a.expected_range[0]:.0f}–{a.expected_range[1]:.0f}], "
                    f"IF score: {a.anomaly_score:.3f})"
                )

        return flags

    # ──────────────────────────────────────────
    # Markdown builder
    # ──────────────────────────────────────────

    def _build_markdown(
        self,
        s: StartupKPI,
        mrr: float,
        burn_multiple: Optional[float],
        rule_of_40: Optional[float],
        ltv: Optional[float],
        insights: list[str],
        risk_flags: list[str],
        trigger: str,
    ) -> str:
        now = datetime.now()
        trigger_label = {
            "manual":     "📋 Génération manuelle",
            "kpi_update": "⚡ Mise à jour KPI automatique",
            "anomaly":    "🚨 Anomalie ML détectée",
        }.get(trigger, trigger)

        def sig(val, good_if_above, medium_if_above):
            return "🟢" if val >= good_if_above else "🟡" if val >= medium_if_above else "🔴"

        lines = [
            f"# Rapport KPI — {s.name}",
            f"**Date** : {now.strftime('%d/%m/%Y à %H:%M:%S')}  ·  "
            f"**Trigger** : {trigger_label}  ·  "
            f"**Secteur** : {s.sector}  ·  "
            f"**Vintage** : {s.vintage_year}",
            "",
            "---",
            "",
            "## 📊 Métriques Clés",
            "",
            "| KPI | Valeur | Signal | Benchmark |",
            "|-----|--------|--------|-----------|",
            f"| MRR | **{mrr/1e3:.1f} k€/mois** | "
            f"{sig(mrr, 150_000, 50_000)} | > 100k€ = Series A |",
            f"| Burn Rate | **{s.burn_rate_eur/1e3:.0f} k€/mois** | "
            f"{'🟢' if s.burn_rate_eur < 200_000 else '🟡' if s.burn_rate_eur < 400_000 else '🔴'} "
            f"| < 200k€/m = lean |",
            f"| Runway | **{s.runway_months:.1f} mois** | "
            f"{sig(s.runway_months, 18, 6)} | > 18 mois = serein |",
            f"| Croissance YoY | **{s.revenue_growth_pct:+.0f}%** | "
            f"{sig(s.revenue_growth_pct, 50, 15)} | > 50% = fort |",
        ]

        if burn_multiple is not None:
            bm_sig = "🟢" if burn_multiple < 1.0 else "🟡" if burn_multiple < 2.0 else "🔴"
            lines.append(
                f"| Burn Multiple | **{burn_multiple:.2f}x** | {bm_sig} | < 1.5x = efficient |"
            )

        if rule_of_40 is not None:
            r40_sig = "🟢" if rule_of_40 >= 40 else "🟡" if rule_of_40 >= 20 else "🔴"
            lines.append(
                f"| Rule of 40 | **{rule_of_40:.0f}** | {r40_sig} | > 40 = excellent |"
            )

        if s.arr_eur:
            lines.append(f"| ARR | **{s.arr_eur/1e6:.2f} M€** | — | Annual Recurring Rev. |")

        if s.churn_pct is not None:
            churn_sig = "🟢" if s.churn_pct < 1 else "🟡" if s.churn_pct < 3 else "🔴"
            lines.append(f"| Churn mensuel | **{s.churn_pct:.1f}%** | {churn_sig} | < 1% = excellent |")

        if ltv is not None:
            lines.append(f"| LTV (proxy) | **{ltv/1e3:.0f} k€** | — | MRR ÷ churn |")

        lines += [
            "",
            "## 🏢 Informations Startup",
            "",
            f"- **Valorisation** : {s.valuation_eur/1e6:.1f} M€",
            f"- **Capital investi CA-CIB** : {s.investment_eur/1e6:.1f} M€",
            f"- **MOIC actuel** : {s.valuation_eur/s.investment_eur:.2f}x",
            f"- **Trésorerie** : {s.cash_eur/1e3:.0f} k€",
            f"- **Effectif** : {s.employees or 'N/A'} collaborateurs",
            "",
            "## 💡 Analyse & Insights",
            "",
        ]

        for insight in insights:
            lines.append(f"- {insight}")

        if risk_flags:
            lines += [
                "",
                "## ⚠️ Signaux d'Alerte",
                "",
            ]
            for flag in risk_flags:
                sev = flag.split(":")[0] if ":" in flag else "INFO"
                emoji = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡"}.get(sev, "⚪")
                lines.append(f"- {emoji} **{flag}**")
        else:
            lines += [
                "",
                "✅ **Aucun signal d'alerte critique détecté sur ce run.**",
            ]

        lines += [
            "",
            "---",
            f"*Generated by CIB FLOW StartupReporter Agent — CA-CIB Venture & Risk Monitor*  ",
            f"*Run ID : {s.startup_id}_{now.strftime('%Y%m%d_%H%M%S')}*",
        ]

        return "\n".join(lines)
