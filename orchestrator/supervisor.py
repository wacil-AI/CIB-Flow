"""
orchestrator/supervisor.py
===========================
CIB Flow Supervisor — LangGraph StateGraph.
Orchestrates all agents with conditional routing and human-in-the-loop.

Flow:
  ingestion → data_quality → [forecast + anomaly] → report → compliance
           → [publish | request_approval] → alerting → END
"""

from __future__ import annotations
import logging
import uuid
from datetime import date
from typing import Literal, Optional

from langgraph.graph import END, StateGraph

from audit.lineage import LineageManager
from contracts.schemas import (
    AgentStatus,
    AnomalyOutput,
    ComplianceOutput,
    DQOutput,
    ForecastOutput,
    IngestionOutput,
    ReportOutput,
    RunContext,
    RunState,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# LangGraph State dict (TypedDict-compatible)
# ─────────────────────────────────────────────
# We use plain dict here to stay compatible with LangGraph's reducer model.
# All values are Pydantic models serialized as dicts in practice.

from typing import TypedDict

class GraphState(TypedDict, total=False):
    run_id:           str
    run_date:         str
    perimeter:        str
    triggered_by:     str
    dry_run:          bool
    ingestion:        Optional[dict]
    dq:               Optional[dict]
    forecast:         Optional[dict]
    anomaly:          Optional[dict]
    report:           Optional[dict]
    compliance:       Optional[dict]
    alerting:         Optional[dict]
    errors:           list[str]
    aborted:          bool


# ─────────────────────────────────────────────
# Node factories (closures inject agent instances)
# ─────────────────────────────────────────────

def make_ingestion_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → INGESTION (run={ctx.run_id})")
        import time; t0 = time.time()
        try:
            out   = agent.run(ctx)
            state["ingestion"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "ingestion", out.status,
                              data_hash=out.data_hash,
                              duration_ms=int((time.time()-t0)*1000))
        except Exception as e:
            err = f"Ingestion crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
            state["aborted"] = True
        return state
    return node


def make_dq_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → DATA QUALITY (run={ctx.run_id})")
        import time; t0 = time.time()
        try:
            out  = agent.run(ctx)
            state["dq"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "data_quality", out.status,
                              data_hash=out.data_hash,
                              duration_ms=int((time.time()-t0)*1000),
                              output_summary={"quality_score": out.quality_score,
                                              "issues_count": len(out.issues)})
        except Exception as e:
            err = f"DataQuality crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


def make_forecast_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → FORECASTING (run={ctx.run_id})")
        import time; t0 = time.time()
        try:
            out  = agent.run(ctx)
            state["forecast"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "forecasting", out.status,
                              data_hash=out.data_hash,
                              model_version=out.model_version,
                              duration_ms=int((time.time()-t0)*1000))
        except Exception as e:
            err = f"Forecasting crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


def make_anomaly_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → ANOMALY DETECTION (run={ctx.run_id})")
        import time; t0 = time.time()
        try:
            out  = agent.run(ctx)
            state["anomaly"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "anomaly", out.status,
                              data_hash=out.data_hash,
                              model_version=out.model_version,
                              duration_ms=int((time.time()-t0)*1000),
                              output_summary={"n_anomalies": len(out.anomalies),
                                              "has_critical": out.has_critical})
        except Exception as e:
            err = f"Anomaly crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


def make_report_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → REPORT WRITER (run={ctx.run_id})")
        import time; t0 = time.time()

        dq_out       = _parse_output(state.get("dq"),       DQOutput)
        anomaly_out  = _parse_output(state.get("anomaly"),  AnomalyOutput)
        forecast_out = _parse_output(state.get("forecast"), ForecastOutput)

        try:
            out  = agent.run(ctx, dq=dq_out, anomaly=anomaly_out, forecast=forecast_out)
            state["report"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "report_writer", out.status,
                              prompt_version=out.prompt_version,
                              duration_ms=int((time.time()-t0)*1000),
                              output_summary={"tokens": out.tokens_used,
                                              "artifact": out.artifact_path})
        except Exception as e:
            err = f"ReportWriter crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


def make_compliance_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → COMPLIANCE (run={ctx.run_id})")
        import time; t0 = time.time()

        dq_out       = _parse_output(state.get("dq"),       DQOutput)
        anomaly_out  = _parse_output(state.get("anomaly"),  AnomalyOutput)
        forecast_out = _parse_output(state.get("forecast"), ForecastOutput)
        report_out   = _parse_output(state.get("report"),   ReportOutput)

        try:
            out  = agent.run(ctx, dq=dq_out, anomaly=anomaly_out,
                             forecast=forecast_out, report=report_out)
            state["compliance"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "compliance", out.status,
                              duration_ms=int((time.time()-t0)*1000),
                              output_summary={"requires_approval": out.requires_human_approval,
                                              "ticket": out.approval_ticket})
        except Exception as e:
            err = f"Compliance crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


def make_alerting_node(agent, lineage: LineageManager):
    def node(state: GraphState) -> GraphState:
        ctx = _get_ctx(state)
        logger.info(f"[Supervisor] → ALERTING (run={ctx.run_id})")
        import time; t0 = time.time()

        dq_out         = _parse_output(state.get("dq"),         DQOutput)
        anomaly_out    = _parse_output(state.get("anomaly"),     AnomalyOutput)
        compliance_out = _parse_output(state.get("compliance"),  ComplianceOutput)

        try:
            out  = agent.run(ctx, dq=dq_out, anomaly=anomaly_out, compliance=compliance_out)
            state["alerting"] = out.model_dump()
            lineage.log_agent(ctx.run_id, "alerting", out.status,
                              duration_ms=int((time.time()-t0)*1000),
                              output_summary={"alerts_sent": len(out.alerts_sent),
                                              "suppressed": out.alerts_suppressed})
        except Exception as e:
            err = f"Alerting crashed: {e}"
            logger.error(err)
            state["errors"] = state.get("errors", []) + [err]
        return state
    return node


# ─────────────────────────────────────────────
# Routing conditions
# ─────────────────────────────────────────────

def route_after_ingestion(state: GraphState) -> Literal["data_quality", "abort"]:
    if state.get("aborted"):
        return "abort"
    return "data_quality"


def route_after_dq(state: GraphState) -> Literal["forecast", "alerting"]:
    dq = state.get("dq")
    if dq and dq.get("status") == AgentStatus.ERROR:
        logger.warning("[Supervisor] DQ ERROR — skipping forecast, going to alert.")
        return "alerting"
    return "forecast"


def abort_node(state: GraphState) -> GraphState:
    logger.error(f"[Supervisor] ⛔ RUN ABORTED: {state.get('run_id')}")
    state["aborted"] = True
    return state


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _get_ctx(state: GraphState) -> RunContext:
    return RunContext(
        run_id       = state["run_id"],
        run_date     = date.fromisoformat(state["run_date"]),
        perimeter    = state["perimeter"],
        sources      = state.get("sources", ["demo_csv"]),
        triggered_by = state.get("triggered_by", "unknown"),
        dry_run      = state.get("dry_run", False),
    )


def _parse_output(data: Optional[dict], model_class):
    if data is None:
        return None
    try:
        return model_class(**data)
    except Exception:
        return None


# ─────────────────────────────────────────────
# Supervisor Builder
# ─────────────────────────────────────────────

def build_supervisor(
    ingestion_agent,
    dq_agent,
    forecast_agent,
    anomaly_agent,
    report_agent,
    compliance_agent,
    alerting_agent,
    lineage: LineageManager,
):
    """
    Builds and compiles the LangGraph supervisor.

    Usage:
        app = build_supervisor(...)
        result = app.invoke({
            "run_id":      "2026-02-21_RISK",
            "run_date":    "2026-02-21",
            "perimeter":   "RISK_DAILY",
            "triggered_by":"cron",
        })
    """
    graph = StateGraph(GraphState)

    # Add nodes
    graph.add_node("ingestion",    make_ingestion_node(ingestion_agent,   lineage))
    graph.add_node("data_quality", make_dq_node(dq_agent,                 lineage))
    graph.add_node("forecast",     make_forecast_node(forecast_agent,     lineage))
    graph.add_node("anomaly",      make_anomaly_node(anomaly_agent,       lineage))
    graph.add_node("report",       make_report_node(report_agent,         lineage))
    graph.add_node("compliance",   make_compliance_node(compliance_agent, lineage))
    graph.add_node("alerting",     make_alerting_node(alerting_agent,     lineage))
    graph.add_node("abort",        abort_node)

    # Entry point
    graph.set_entry_point("ingestion")

    # Edges
    graph.add_conditional_edges("ingestion",    route_after_ingestion,
                                {"data_quality": "data_quality", "abort": "abort"})
    graph.add_conditional_edges("data_quality", route_after_dq,
                                {"forecast": "forecast", "alerting": "alerting"})
    graph.add_edge("forecast",   "anomaly")
    graph.add_edge("anomaly",    "report")
    graph.add_edge("report",     "compliance")
    graph.add_edge("compliance", "alerting")
    graph.add_edge("alerting",   END)
    graph.add_edge("abort",      END)

    return graph.compile()


# ─────────────────────────────────────────────
# Run helper
# ─────────────────────────────────────────────

def make_run_id(perimeter: str) -> str:
    today = date.today().isoformat()
    uid   = str(uuid.uuid4())[:8]
    return f"{today}_{perimeter}_{uid}"
