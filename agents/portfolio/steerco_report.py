"""
agents/portfolio/steerco_report.py
====================================
Génère un rapport SteerCo (Steering Committee) en Markdown + optionnel PDF
pour le portefeuille non-coté, via Groq LLM (Llama 3.3 70B).

Structure du rapport :
    1. Synthèse exécutive (Groq)
    2. Tableau KPIs par startup
    3. Alertes & anomalies critiques (Groq)
    4. Projections CA — faits saillants (Groq)
    5. Recommandations d'actions (Groq)
    6. Notes de réunion simulées (fake Notion)
"""

from __future__ import annotations
import logging
import os
import time
from datetime import datetime
from pathlib import Path

from groq import Groq

from contracts.schemas import PortfolioOutput, Severity

logger = logging.getLogger(__name__)

MODEL_USED    = "llama-3.3-70b-versatile"
REPORTS_DIR   = Path("reports/portfolio")

SYSTEM_PROMPT = """Tu es un analyste senior en Private Equity chez CA-CIB.
Tu rédiges des rapports SteerCo pour le comité de pilotage du portefeuille non-coté.
Style : professionnel, synthétique, en français, orienté décision.
Ne répète pas les données brutes — interprète-les et propose des actions concrètes.
Maximum 3 paragraphes par section."""


class SteerCoReportWriter:
    """
    Génère le rapport SteerCo via Groq LLM.

    Usage:
        writer = SteerCoReportWriter()
        md     = writer.generate(portfolio_output)
    """

    def __init__(self, api_key: str | None = None):
        api_key = api_key or os.environ.get("GROQ_API_KEY", "")
        self.client = Groq(api_key=api_key) if api_key else None

    # ──────────────────────────────────────────
    # Public
    # ──────────────────────────────────────────

    def generate(self, output: PortfolioOutput) -> str:
        """Génère le rapport complet en Markdown."""
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        sections = []
        sections.append(self._header(output))
        sections.append(self._kpi_table(output))
        sections.append(self._section_llm(
            "## 1. Synthèse exécutive",
            self._prompt_exec_summary(output),
        ))
        sections.append(self._anomaly_section(output))
        sections.append(self._section_llm(
            "## 3. Projections de chiffre d'affaires",
            self._prompt_forecast(output),
        ))
        sections.append(self._section_llm(
            "## 4. Recommandations d'actions",
            self._prompt_recommendations(output),
        ))
        sections.append(self._fake_notion_notes(output))

        markdown = "\n\n".join(sections)

        # Sauvegarde
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = REPORTS_DIR / f"steerco_{ts}.md"
        path.write_text(markdown, encoding="utf-8")
        logger.info(f"[SteerCo] Rapport sauvegardé → {path}")

        return markdown

    # ──────────────────────────────────────────
    # Sections fixes
    # ──────────────────────────────────────────

    def _header(self, output: PortfolioOutput) -> str:
        moic = output.total_valuation_eur / output.total_invested_eur if output.total_invested_eur else 0
        return f"""# Rapport SteerCo — Portefeuille Non-Coté
**Date** : {output.as_of_date.strftime('%d %B %Y')}  |  **Run ID** : `{output.run_id}`

| Métrique | Valeur |
|----------|--------|
| Startups suivies | {len(output.startups)} |
| Capital investi | {output.total_invested_eur/1e6:.1f} M€ |
| Valorisation totale | {output.total_valuation_eur/1e6:.1f} M€ |
| MOIC portefeuille | {moic:.2f}x |
| Runway moyen | {output.avg_runway_months:.1f} mois |
| Anomalies critiques | {'🔴 ' if output.critical_count > 0 else '🟢 '}{output.critical_count} |

---"""

    def _kpi_table(self, output: PortfolioOutput) -> str:
        header = "## KPIs Startups\n\n| # | Startup | Secteur | CA (k€) | Croissance | Runway | Statut |"
        sep    = "|---|---------|---------|---------|------------|--------|--------|"
        rows   = []
        critical_ids = {a.startup_id for a in output.anomalies if a.severity == Severity.CRITICAL}
        high_ids     = {a.startup_id for a in output.anomalies if a.severity == Severity.HIGH}

        for i, s in enumerate(output.startups, 1):
            if s.startup_id in critical_ids:
                status = "🔴 CRITIQUE"
            elif s.startup_id in high_ids:
                status = "🟠 ALERTE"
            elif s.runway_months < 9:
                status = "🟡 ATTENTION"
            else:
                status = "🟢 OK"

            rows.append(
                f"| {i} | **{s.name}** | {s.sector} "
                f"| {s.revenue_eur/1e3:.0f} "
                f"| {s.revenue_growth_pct:+.0f}% "
                f"| {s.runway_months:.1f} mois "
                f"| {status} |"
            )
        return "\n".join([header, sep] + rows)

    def _anomaly_section(self, output: PortfolioOutput) -> str:
        if not output.anomalies:
            return "## 2. Anomalies détectées\n\n✅ Aucune anomalie détectée sur ce run."

        lines = ["## 2. Anomalies détectées\n"]
        for a in sorted(output.anomalies, key=lambda x: x.severity, reverse=True):
            icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}.get(a.severity, "⚪")
            lines.append(f"- **{icon} [{a.severity}]** `{a.startup_name}` — {a.description}")

        if self.client:
            llm_text = self._llm_call(
                f"Commente en 2-3 phrases les anomalies suivantes du portefeuille PE:\n"
                + "\n".join(f"- {a.description}" for a in output.anomalies)
            )
            lines.append(f"\n*Analyse IA :* {llm_text}")

        return "\n".join(lines)

    def _fake_notion_notes(self, output: PortfolioOutput) -> str:
        """Simule des notes de réunion extraites de Notion."""
        notes = [
            "## 5. Notes de réunion précédente (extrait Notion)",
            "",
            "> **SteerCo du mois dernier** (présents : DG, DAF, Responsable PE)",
            "> - LogiChain : décision de bridge loan à étudier avant fin T1",
            "> - AgriSense : réunion actionnaire prévue — besoin de la projection CA à J+3",
            "> - MedTrace : LOI reçue d'un acquéreur stratégique — valorisation 28M€",
            "> - Point sur ESG reporting : deadline CSRD au 30/03",
            "",
            "*Notes automatiquement importées depuis Notion (simulation)*",
        ]
        return "\n".join(notes)

    # ──────────────────────────────────────────
    # LLM helpers
    # ──────────────────────────────────────────

    def _section_llm(self, title: str, prompt: str) -> str:
        content = self._llm_call(prompt)
        return f"{title}\n\n{content}"

    def _llm_call(self, prompt: str) -> str:
        if not self.client:
            return "*[Groq API non configurée — section non générée]*"
        for attempt in range(3):
            try:
                resp = self.client.chat.completions.create(
                    model=MODEL_USED,
                    max_tokens=500,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": prompt},
                    ],
                )
                return resp.choices[0].message.content.strip()
            except Exception as e:
                if "429" in str(e) and attempt < 2:
                    wait = 15 * (attempt + 1)
                    logger.warning(f"[SteerCo] Rate limit → attente {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"[SteerCo] LLM error: {e}")
                    return f"*[Génération LLM échouée: {e}]*"
        return "*[Génération LLM échouée après 3 tentatives]*"

    # ──────────────────────────────────────────
    # Prompts
    # ──────────────────────────────────────────

    def _prompt_exec_summary(self, output: PortfolioOutput) -> str:
        moic = output.total_valuation_eur / output.total_invested_eur if output.total_invested_eur else 0
        critical_names = [
            a.startup_name for a in output.anomalies if a.severity == Severity.CRITICAL
        ]
        return (
            f"Rédige la synthèse exécutive du portefeuille non-coté CA-CIB pour le SteerCo.\n"
            f"Portefeuille : {len(output.startups)} startups | Capital investi : "
            f"{output.total_invested_eur/1e6:.1f}M€ | Valorisation : "
            f"{output.total_valuation_eur/1e6:.1f}M€ | MOIC : {moic:.2f}x | "
            f"Runway moyen : {output.avg_runway_months:.1f} mois.\n"
            f"Situations critiques : {', '.join(critical_names) if critical_names else 'aucune'}.\n"
            f"Oriente sur les points de vigilance et l'état global du portefeuille."
        )

    def _prompt_forecast(self, output: PortfolioOutput) -> str:
        forecast_summary = []
        for f in output.forecasts[:3]:  # Top 3 pour limiter les tokens
            last_actual = f.actuals[-1][1] if f.actuals else 0
            last_proj   = f.projected[-1][1] if f.projected else 0
            growth      = (last_proj - last_actual) / last_actual * 100 if last_actual else 0
            forecast_summary.append(
                f"{f.startup_name}: CA actuel {last_actual/1e3:.0f}k€/mois → "
                f"projection à 6 mois {last_proj/1e3:.0f}k€/mois ({growth:+.0f}%)"
            )
        return (
            f"Commente les projections de CA des startups suivantes:\n"
            + "\n".join(f"- {s}" for s in forecast_summary)
            + "\nOriente sur les trajectoires de croissance et les risques de déviation."
        )

    def _prompt_recommendations(self, output: PortfolioOutput) -> str:
        critical = [a for a in output.anomalies if a.severity == Severity.CRITICAL]
        high     = [a for a in output.anomalies if a.severity == Severity.HIGH]
        return (
            f"Propose des recommandations concrètes pour le comité de pilotage.\n"
            f"Situations critiques ({len(critical)}) : "
            f"{', '.join(a.startup_name for a in critical) or 'aucune'}.\n"
            f"Situations haute priorité ({len(high)}) : "
            f"{', '.join(a.startup_name for a in high) or 'aucune'}.\n"
            f"Runway moyen du portefeuille : {output.avg_runway_months:.1f} mois.\n"
            f"Propose 3 à 5 actions concrètes, classées par priorité (urgence × impact)."
        )
