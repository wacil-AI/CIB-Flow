"""
contracts/schemas.py
====================
Pydantic contracts stricts pour tous les agents.
Chaque agent INPUT et OUTPUT sont validés — rien ne circule sans schéma.
"""

from __future__ import annotations
from datetime import date, datetime
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field, validator
import hashlib
import json


# ─────────────────────────────────────────────
# Enums partagés
# ─────────────────────────────────────────────

class AgentStatus(str, Enum):
    OK              = "OK"
    WARN            = "WARN"
    ERROR           = "ERROR"
    NEEDS_APPROVAL  = "NEEDS_APPROVAL"


class Severity(str, Enum):
    LOW      = "LOW"
    MEDIUM   = "MEDIUM"
    HIGH     = "HIGH"
    CRITICAL = "CRITICAL"


class ReportStatus(str, Enum):
    DRAFT     = "DRAFT"
    APPROVED  = "APPROVED"
    REJECTED  = "REJECTED"
    PUBLISHED = "PUBLISHED"


# ─────────────────────────────────────────────
# Run Context (propagé à tous les agents)
# ─────────────────────────────────────────────

class RunContext(BaseModel):
    run_id: str = Field(..., description="UUID unique du run, ex: 2026-02-21_risk_ts")
    run_date: date
    perimeter: str                       # ex: "RISK_DAILY", "PNL_WEEKLY"
    sources: list[str]                   # ex: ["DW_RISK", "EXPORT_PNL"]
    triggered_by: str                    # "cron" | "manual" | "event"
    dry_run: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ─────────────────────────────────────────────
# Data Quality
# ─────────────────────────────────────────────

class DQIssue(BaseModel):
    table: str
    column: Optional[str]
    check_name: str
    severity: Severity
    detail: str
    affected_rows: Optional[int] = None


class DQOutput(BaseModel):
    run_id: str
    status: AgentStatus
    quality_score: float = Field(..., ge=0.0, le=1.0)
    issues: list[DQIssue] = []
    tables_checked: int
    rows_checked: int
    data_hash: str                       # SHA256 du dataset validé


# ─────────────────────────────────────────────
# Anomaly Detection
# ─────────────────────────────────────────────

class AnomalyItem(BaseModel):
    series: str
    anomaly_date: date
    observed_value: float
    expected_range: tuple[float, float]
    severity: Severity
    detector: str                        # "isolation_forest" | "ruptures" | "zscore"
    reason: str
    recommendation: str


class AnomalyOutput(BaseModel):
    run_id: str
    status: AgentStatus
    anomalies: list[AnomalyItem] = []
    has_critical: bool = False
    series_analyzed: int
    data_hash: str
    model_version: str

    @validator("has_critical", always=True)
    def compute_has_critical(cls, v, values):
        anomalies = values.get("anomalies", [])
        return any(a.severity == Severity.CRITICAL for a in anomalies)


# ─────────────────────────────────────────────
# Forecasting
# ─────────────────────────────────────────────

class ForecastPoint(BaseModel):
    ds: date
    p10: float
    p50: float
    p90: float


class ForecastMetrics(BaseModel):
    series: str
    mae: float
    rmse: float
    mape: float
    coverage_90: float                   # % des réalisations dans l'intervalle p10-p90


class ForecastOutput(BaseModel):
    run_id: str
    status: AgentStatus
    forecasts: dict[str, list[ForecastPoint]]   # series_name -> points
    metrics: list[ForecastMetrics]
    horizon_days: int
    model_version: str
    data_hash: str


# ─────────────────────────────────────────────
# Ingestion
# ─────────────────────────────────────────────

class IngestionOutput(BaseModel):
    run_id: str
    status: AgentStatus
    tables_loaded: list[str]
    rows_loaded: dict[str, int]          # table -> count
    sources_used: list[str]
    data_hash: str
    staging_path: str                    # ex: "s3://polaris/staging/2026-02-21/"
    load_duration_seconds: float


# ─────────────────────────────────────────────
# Report Writer
# ─────────────────────────────────────────────

class ReportSection(BaseModel):
    title: str
    content: str
    section_type: str                    # "summary" | "anomalies" | "forecast" | "actions"


class ReportOutput(BaseModel):
    run_id: str
    status: ReportStatus = ReportStatus.DRAFT
    sections: list[ReportSection]
    artifact_path: Optional[str] = None  # S3 path du PDF
    prompt_version: str
    model_used: str
    tokens_used: int


# ─────────────────────────────────────────────
# Compliance / Guardrails
# ─────────────────────────────────────────────

class ComplianceCheck(BaseModel):
    check_name: str
    passed: bool
    detail: Optional[str] = None


class ComplianceOutput(BaseModel):
    run_id: str
    status: AgentStatus
    checks: list[ComplianceCheck]
    requires_human_approval: bool
    approval_ticket: Optional[str] = None   # Jira/ServiceNow ticket ID
    report_status: ReportStatus


# ─────────────────────────────────────────────
# Alerting
# ─────────────────────────────────────────────

class Alert(BaseModel):
    alert_id: str
    run_id: str
    severity: Severity
    title: str
    body: str
    channels: list[str]                  # ["teams", "email", "jira"]
    sent_at: Optional[datetime] = None
    suppressed: bool = False
    suppression_reason: Optional[str] = None


class AlertingOutput(BaseModel):
    run_id: str
    status: AgentStatus
    alerts_sent: list[Alert]
    alerts_suppressed: int


# ─────────────────────────────────────────────
# Global Run State (LangGraph StateGraph)
# ─────────────────────────────────────────────

class RunState(BaseModel):
    context: RunContext
    ingestion:   Optional[IngestionOutput]  = None
    dq:          Optional[DQOutput]         = None
    forecast:    Optional[ForecastOutput]   = None
    anomaly:     Optional[AnomalyOutput]    = None
    report:      Optional[ReportOutput]     = None
    compliance:  Optional[ComplianceOutput] = None
    alerting:    Optional[AlertingOutput]   = None
    errors:      list[str]                  = []
    aborted:     bool                       = False

    class Config:
        use_enum_values = True


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def compute_hash(data: Any) -> str:
    """SHA256 d'un objet sérialisable — pour audit lineage."""
    serialized = json.dumps(data, default=str, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()
