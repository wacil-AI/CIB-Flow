"""
main.py
========
CIB Flow — Entry point for risk management pipeline.
Instantiates all agents, wires them to LangGraph supervisor,
and runs complete workflows on demo data.

Usage:
    python main.py
    python main.py --perimeter RISK_DAILY --dry-run
"""

from __future__ import annotations
import argparse
import logging
import os
import sys
from datetime import date

import numpy as np
import pandas as pd
import sqlalchemy as sa

# ── Setup logging ────────────────────────────────────────
logging.basicConfig(
    level   = os.environ.get("LOG_LEVEL", "INFO"),
    format  = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers= [logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("cibflow.main")

# ── Imports ───────────────────────────────────────────────
from audit.lineage          import LineageManager
from agents.ingestion.agent import IngestionAgent, FileConnector
from agents.data_quality.agent import (
    DataQualityAgent, check_no_nulls, check_no_duplicates,
    check_freshness, check_value_range,
)
from agents.anomaly.agent      import AnomalyAgent
from agents.forecasting.agent  import ForecastingAgent
from agents.report_writer.agent import ReportWriterAgent
from agents.compliance.agent   import ComplianceAgent
from agents.alerting.agent     import AlertingAgent, TeamsNotifier
from orchestrator.supervisor   import build_supervisor, make_run_id


# ─────────────────────────────────────────────
# Demo data generator
# ─────────────────────────────────────────────

def generate_demo_data(n_days: int = 252) -> pd.DataFrame:
    """Generates synthetic PnL + VaR time series with injected anomalies."""
    np.random.seed(42)
    dates = pd.bdate_range(end=date.today(), periods=n_days)
    pnl   = np.cumsum(np.random.normal(0, 1, n_days)) * 10_000

    # Inject anomaly at day 200
    pnl[200] += 150_000

    var   = np.abs(pnl) * 0.05 + np.random.normal(0, 500, n_days)
    vol   = np.abs(np.random.normal(0.15, 0.02, n_days))

    df = pd.DataFrame({
        "date":      dates,
        "pnl":       pnl,
        "var_1d":    var,
        "volatility":vol,
        "book":      "DESK_A",
    })
    return df


def save_demo_csv(df: pd.DataFrame, path: str = "demo_data.csv") -> str:
    df.to_csv(path, index=False)
    return path


# ─────────────────────────────────────────────
# Agent factory
# ─────────────────────────────────────────────

def build_agents(df: pd.DataFrame, staging_engine: sa.Engine):

    # ── Ingestion ──────────────────────────────────────────
    csv_path = save_demo_csv(df)
    ingestion = IngestionAgent(staging_engine)
    ingestion.add_source("risk_series", FileConnector(csv_path))

    # ── Data Quality ───────────────────────────────────────
    dq = DataQualityAgent(min_quality_score=0.80)
    dq.add_checks("risk_series", df, [
        check_no_nulls("risk_series",      ["date", "pnl", "var_1d"]),
        check_no_duplicates("risk_series", ["date", "book"]),
        check_freshness("risk_series",     "date", max_lag_days=3),
        check_value_range("risk_series",   "volatility", 0.0, 1.0),
    ])

    # ── Anomaly ────────────────────────────────────────────
    anomaly = AnomalyAgent()
    anomaly.add_timeseries(
        "PnL", df["pnl"], df["date"],
        detectors=["zscore", "changepoint"],
        zscore_threshold=3.5,
    )
    anomaly.add_timeseries(
        "VaR_1d", df["var_1d"], df["date"],
        detectors=["zscore"],
    )
    anomaly.add_multivariate(
        "RiskFactors", df, ["pnl", "var_1d", "volatility"],
        date_col="date", contamination=0.03,
    )

    # ── Forecasting ────────────────────────────────────────
    forecast = ForecastingAgent(horizon_days=5, freq="B")
    forecast.add_series("PnL",        df["pnl"],       df["date"], model="autoets", backtest_splits=10)
    forecast.add_series("Volatility", df["volatility"],df["date"], model="garch",   backtest_splits=5)

    # ── Report Writer ──────────────────────────────────────
    report = ReportWriterAgent(
        api_key     = os.environ.get("GROQ_API_KEY"),
        output_dir  = "reports/",
        template_dir= "agents/report_writer/templates/",
    )

    # ── Compliance ─────────────────────────────────────────
    compliance = ComplianceAgent(min_dq_score=0.80, min_forecast_coverage=0.65)

    # ── Alerting ───────────────────────────────────────────
    teams_url = os.environ.get("TEAMS_WEBHOOK_URL")
    alerting  = AlertingAgent(
        teams           = TeamsNotifier(teams_url) if teams_url else None,
        active_channels = ["teams"] if teams_url else [],
        cooldown_hours  = 4,
    )

    return ingestion, dq, forecast, anomaly, report, compliance, alerting


# ─────────────────────────────────────────────
# Main runner
# ─────────────────────────────────────────────

def run(perimeter: str = "RISK_DAILY", dry_run: bool = False):
    # ── Database ───────────────────────────────────────────
    db_url  = os.environ.get("DATABASE_URL", "sqlite:///polaris_local.db")
    engine  = sa.create_engine(db_url)

    # ── Lineage ────────────────────────────────────────────
    lineage = LineageManager(engine)
    lineage.init_db()

    # ── Demo data ──────────────────────────────────────────
    logger.info("Generating demo data...")
    df = generate_demo_data(n_days=252)

    # ── Build agents ───────────────────────────────────────
    ingestion, dq, forecast, anomaly, report, compliance, alerting = build_agents(df, engine)

    # ── Build supervisor ───────────────────────────────────
    app = build_supervisor(
        ingestion_agent  = ingestion,
        dq_agent         = dq,
        forecast_agent   = forecast,
        anomaly_agent    = anomaly,
        report_agent     = report,
        compliance_agent = compliance,
        alerting_agent   = alerting,
        lineage          = lineage,
    )

    # ── Run context ────────────────────────────────────────
    run_id = make_run_id(perimeter)
    initial_state = {
        "run_id":       run_id,
        "run_date":     date.today().isoformat(),
        "perimeter":    perimeter,
        "triggered_by": "manual",
        "dry_run":      dry_run,
        "errors":       [],
        "aborted":      False,
    }

    from contracts.schemas import RunState, RunContext
    lineage.start_run(RunState(context=RunContext(**{
        "run_id":       run_id,
        "run_date":     date.today(),
        "perimeter":    perimeter,
        "sources":      ["demo_csv"],
        "triggered_by": "manual",
        "dry_run":      dry_run,
    })))

    # ── Execute ────────────────────────────────────────────
    logger.info(f"\n{'='*60}")
    logger.info(f"  CIB FLOW RUN STARTED: {run_id}")
    logger.info(f"  Perimeter: {perimeter} | DryRun: {dry_run}")
    logger.info(f"{'='*60}\n")

    result = app.invoke(initial_state)

    # ── Summary ────────────────────────────────────────────
    errors  = result.get("errors", [])
    aborted = result.get("aborted", False)
    status  = "ABORTED" if aborted else ("ERROR" if errors else "OK")

    lineage.finish_run(
        RunState(context=RunContext(**{
            "run_id":       run_id,
            "run_date":     date.today(),
            "perimeter":    perimeter,
            "sources":      ["demo_csv"],
            "triggered_by": "manual",
        }), errors=errors, aborted=aborted),
        final_status=status,
    )

    logger.info(f"\n{'='*60}")
    logger.info(f"  CIB FLOW RUN COMPLETE: {status}")
    if result.get("report") and result["report"].get("artifact_path"):
        logger.info(f"  Report: {result['report']['artifact_path']}")
    if result.get("compliance"):
        comp = result["compliance"]
        if comp.get("approval_ticket"):
            logger.info(f"  Approval ticket: {comp['approval_ticket']}")
    if errors:
        logger.warning(f"  Errors: {errors}")
    logger.info(f"{'='*60}\n")

    return result


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CIB Flow Multi-Agent System")
    parser.add_argument("--perimeter", default="RISK_DAILY",
                        help="Run perimeter (default: RISK_DAILY)")
    parser.add_argument("--dry-run",   action="store_true",
                        help="Dry run — no external notifications sent")
    args = parser.parse_args()

    run(perimeter=args.perimeter, dry_run=args.dry_run)
