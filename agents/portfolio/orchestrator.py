"""
agents/portfolio/orchestrator.py
==================================
Orchestrateur du module Portefeuille Non-Coté.

Pipeline :
    RunContext
        └─► PortfolioForecasterAgent  (KPIs + Isolation Forest + projections CA)
        └─► SteerCoReportWriter       (Rapport LLM Groq — optionnel)
        └─► PortfolioOutput           (objet complet retourné au dashboard)

Trigger : on_startup_update() — appelé quand un KPI est mis à jour
          (simulé dans le dashboard via bouton Streamlit).
"""

from __future__ import annotations
import logging
from datetime import date

from contracts.schemas import AgentStatus, PortfolioOutput, RunContext
from agents.portfolio.forecaster import PortfolioForecasterAgent
from agents.portfolio.steerco_report import SteerCoReportWriter

logger = logging.getLogger(__name__)


class PortfolioOrchestrator:
    """
    Coordonne Forecaster → ReportWriter pour le portefeuille non-coté.

    Usage:
        orch   = PortfolioOrchestrator()
        output = orch.run(generate_report=True)
    """

    def __init__(
        self,
        groq_api_key: str | None = None,
        horizon_months: int = 6,
    ):
        self.forecaster    = PortfolioForecasterAgent(horizon_months=horizon_months)
        self.report_writer = SteerCoReportWriter(api_key=groq_api_key)

    def run(
        self,
        run_date: date | None = None,
        generate_report: bool = False,
    ) -> PortfolioOutput:
        """
        Lance l'analyse complète du portefeuille.

        Args:
            run_date:        Date du run (défaut = aujourd'hui)
            generate_report: Si True, génère le rapport SteerCo via Groq LLM
        """
        run_date = run_date or date.today()
        ctx = RunContext(
            run_id       = f"portfolio_{run_date.strftime('%Y%m%d')}",
            run_date     = run_date,
            perimeter    = "PORTFOLIO_NON_COTE",
            sources      = ["MOCK_PE_DB"],
            triggered_by = "manual",
            dry_run      = not generate_report,
        )

        logger.info(f"[PortfolioOrchestrator] Run démarré — {ctx.run_id}")

        # 1. Forecaster (KPIs + anomalies + projections)
        output = self.forecaster.run(ctx)

        if output.status == AgentStatus.ERROR:
            logger.error("[PortfolioOrchestrator] ✗ Forecaster en erreur — run arrêté")
            return output

        # 2. SteerCo Report (optionnel — déclenché par l'utilisateur)
        if generate_report:
            logger.info("[PortfolioOrchestrator] Génération du rapport SteerCo (Groq)...")
            try:
                markdown = self.report_writer.generate(output)
                output = output.model_copy(update={"report_markdown": markdown})
                logger.info("[PortfolioOrchestrator] ✓ Rapport SteerCo généré")
            except Exception as e:
                logger.error(f"[PortfolioOrchestrator] ✗ Rapport échoué: {e}")

        logger.info(
            f"[PortfolioOrchestrator] ✓ Terminé | "
            f"Status={output.status} | "
            f"Startups={len(output.startups)} | "
            f"Anomalies={len(output.anomalies)} | "
            f"Report={'oui' if output.report_markdown else 'non'}"
        )
        return output


def on_startup_update(
    startup_id: str,
    updated_kpis: dict,
    groq_api_key: str | None = None,
) -> PortfolioOutput:
    """
    Trigger appelé quand un KPI d'une startup est mis à jour.
    Relance l'analyse complète du portefeuille et retourne les résultats.

    Args:
        startup_id:   ID de la startup mise à jour (ex: "PE-002")
        updated_kpis: Dict des KPIs modifiés (ex: {"cash_eur": 500000})
        groq_api_key: Clé Groq optionnelle

    Returns:
        PortfolioOutput mis à jour
    """
    logger.info(f"[on_startup_update] Trigger → {startup_id} | KPIs: {list(updated_kpis.keys())}")
    orch = PortfolioOrchestrator(groq_api_key=groq_api_key)
    return orch.run(generate_report=False)
