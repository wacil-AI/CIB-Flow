"""
main_recon.py
=============
CIB Flow — Middle-Office Reconciliation Pipeline Entry Point.

Sequential pipeline:
    FrontScanner → BackAuditor → Mediator → Alerting

Usage:
    python main_recon.py
    python main_recon.py --date 2026-02-22 --dry-run
"""

from __future__ import annotations
import argparse
import logging
import os
import sys
import uuid
from datetime import date

import sqlalchemy as sa
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level  = os.environ.get("LOG_LEVEL", "INFO"),
    format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("cibflow.recon")

from audit.lineage                import LineageManager
from contracts.schemas            import RunContext, Severity
from agents.front_scanner.agent   import FrontScannerAgent
from agents.back_auditor.agent    import BackAuditorAgent
from agents.mediator.agent        import MediatorAgent
from agents.alerting.agent        import AlertingAgent, TeamsNotifier, Alert


def run(trade_date: date, dry_run: bool = False):
    run_id = f"{trade_date.isoformat()}_RECON_{uuid.uuid4().hex[:8]}"

    logger.info(f"\n{'='*60}")
    logger.info(f"  CIB FLOW RECON STARTED: {run_id}")
    logger.info(f"  Trade date: {trade_date} | DryRun: {dry_run}")
    logger.info(f"{'='*60}\n")

    ctx = RunContext(
        run_id       = run_id,
        run_date     = trade_date,
        perimeter    = "RECON_DAILY",
        sources      = ["fo_tickets", "bo_settlements"],
        triggered_by = "manual",
        dry_run      = dry_run,
    )

    # ── Agent A : Front-Scanner ────────────────────────────
    front_agent  = FrontScannerAgent(n_trades=50)
    fo_output    = front_agent.run(ctx)

    if fo_output.total_trades == 0:
        logger.error("[Recon] Aucun ticket FO — pipeline interrompu.")
        return None

    # ── Agent B : Back-Auditor ─────────────────────────────
    back_agent   = BackAuditorAgent()
    bo_output    = back_agent.run(ctx, fo_output)

    # ── Agent C : Mediator ─────────────────────────────────
    mediator     = MediatorAgent(price_tolerance_bps=5.0, qty_tolerance_pct=0.001)
    recon_output = mediator.run(ctx, fo_output, bo_output)

    # ── Alerting ───────────────────────────────────────────
    teams_url = os.environ.get("TEAMS_WEBHOOK_URL")
    alerting  = AlertingAgent(
        teams           = TeamsNotifier(teams_url) if (teams_url and not dry_run) else None,
        active_channels = ["teams"] if (teams_url and not dry_run) else [],
        cooldown_hours  = 1,
    )

    alerts = _build_alerts(recon_output, ctx)
    for alert in alerts:
        alerting._dispatch(alert, ctx)

    # ── Summary ────────────────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info(f"  CIB FLOW RECON COMPLETE")
    logger.info(f"  Trades FO  : {recon_output.total_trades}")
    logger.info(f"  Matched    : {recon_output.matched} ({recon_output.match_rate_pct}%)")
    logger.info(f"  Mismatches : {len(recon_output.mismatches)}")
    logger.info(f"  Critical   : {recon_output.critical_count}")
    logger.info(f"  High       : {recon_output.high_count}")
    logger.info(f"{'='*60}\n")

    if recon_output.mismatches:
        logger.info("  Détail des mismatches :")
        for m in recon_output.mismatches:
            icon = "🔴" if m.severity == Severity.CRITICAL else "🟠" if m.severity == Severity.HIGH else "🟡"
            logger.info(f"  {icon} [{m.severity}] {m.mismatch_type} — {m.trade_id}: {m.description}")

    return recon_output


def _build_alerts(recon_output, ctx: RunContext) -> list[Alert]:
    """Construit les alertes à partir des mismatches critiques."""
    alerts = []
    for m in recon_output.mismatches:
        if m.severity in (Severity.CRITICAL, Severity.HIGH):
            alerts.append(Alert(
                alert_id  = f"RECON-{ctx.run_id[-8:]}-{m.trade_id[-6:]}",
                run_id    = ctx.run_id,
                agent     = "mediator",
                severity  = m.severity,
                title     = f"[RECON] {m.mismatch_type} {m.severity} — {m.instrument}",
                body      = m.description,
                channels  = ["teams"],
            ))
    return alerts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CIB Flow — Middle-Office Reconciliation")
    parser.add_argument("--date",    default=date.today().isoformat(),
                        help="Date de trading (YYYY-MM-DD), défaut: aujourd'hui")
    parser.add_argument("--dry-run", action="store_true",
                        help="Dry run — pas d'alertes externes envoyées")
    args = parser.parse_args()

    run(trade_date=date.fromisoformat(args.date), dry_run=args.dry_run)
