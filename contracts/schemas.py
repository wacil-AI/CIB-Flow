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
import uuid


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
    DRAFT            = "DRAFT"
    APPROVED         = "APPROVED"
    REJECTED         = "REJECTED"
    PUBLISHED        = "PUBLISHED"
    NEEDS_VALIDATION = "NEEDS_VALIDATION"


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
    staging_path: str                    # ex: "s3://cibflow/staging/2026-02-21/"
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
# Reconciliation Middle-Office (CA-CIB)
# ─────────────────────────────────────────────

class MismatchType(str, Enum):
    PRICE       = "PRICE"        # Ecart de prix FO vs BO
    QUANTITY    = "QUANTITY"     # Ecart de quantite FO vs BO
    MISSING_BO  = "MISSING_BO"  # Trade FO sans contrepartie BO
    MISSING_FO  = "MISSING_FO"  # Enregistrement BO orphelin
    VALUE_DATE  = "VALUE_DATE"  # Ecart de date de valeur


class Trade(BaseModel):
    """Ticket de trading Front-Office."""
    trade_id:     str
    instrument:   str
    isin:         Optional[str]
    side:         str            # BUY / SELL
    quantity:     float
    price:        float
    currency:     str
    trader:       str
    desk:         str
    trade_date:   date
    value_date:   date
    counterparty: str
    status:       str            # PENDING / CONFIRMED / CANCELLED


class Settlement(BaseModel):
    """Enregistrement de reglement-livraison Back-Office."""
    trade_id:          str
    instrument:        str
    settled_quantity:  float
    settled_price:     float
    currency:          str
    settlement_date:   date
    status:            str       # MATCHED / PENDING / FAILED


class Mismatch(BaseModel):
    """Ecart identifie entre FO et BO."""
    trade_id:      str
    instrument:    str
    desk:          str
    mismatch_type: MismatchType
    fo_value:      Optional[float] = None
    bo_value:      Optional[float] = None
    delta:         Optional[float] = None
    delta_pct:     Optional[float] = None
    severity:      Severity
    description:   str
    detected_at:   datetime = Field(default_factory=datetime.utcnow)


class FOScanOutput(BaseModel):
    """Sortie de l'agent Front-Scanner."""
    run_id:       str
    status:       AgentStatus
    trade_date:   date
    total_trades: int
    trades:       list[Trade]


class BOAuditOutput(BaseModel):
    """Sortie de l'agent Back-Auditor."""
    run_id:            str
    status:            AgentStatus
    total_settlements: int
    settlements:       list[Settlement]


class ReconciliationOutput(BaseModel):
    """Sortie de l'agent Mediator — resultat de la reconciliation."""
    run_id:          str
    status:          AgentStatus
    trade_date:      date
    total_trades:    int
    matched:         int
    mismatches:      list[Mismatch]
    critical_count:  int
    high_count:      int
    match_rate_pct:  float


# ─────────────────────────────────────────────
# Portfolio Non-Coté (Private Equity / CIB)
# ─────────────────────────────────────────────

class StartupKPI(BaseModel):
    """KPIs d'une startup du portefeuille non-coté."""
    startup_id:        str
    name:              str
    sector:            str             # ex: "FinTech", "SaaS B2B", "BioTech"
    vintage_year:      int             # Année d'entrée au portefeuille
    investment_eur:    float           # Montant investi (€)
    valuation_eur:     float           # Valorisation actuelle (€)
    revenue_eur:       float           # CA annualisé (€)
    revenue_growth_pct:float           # Croissance CA YoY (%)
    burn_rate_eur:     float           # Consommation mensuelle de cash (€)
    cash_eur:          float           # Trésorerie disponible (€)
    runway_months:     float           # Cash / Burn rate (mois)
    arr_eur:           Optional[float] = None   # Annual Recurring Revenue (SaaS)
    churn_pct:         Optional[float] = None   # Churn mensuel (%)
    employees:         Optional[int]   = None
    last_updated:      date            = Field(default_factory=date.today)


class PortfolioAnomaly(BaseModel):
    """Anomalie détectée sur un KPI startup (Isolation Forest)."""
    startup_id:     str
    startup_name:   str
    kpi_name:       str              # ex: "burn_rate_eur", "revenue_growth_pct"
    observed_value: float
    expected_range: tuple[float, float]
    anomaly_score:  float            # Score Isolation Forest [-1, 0] — plus négatif = plus anormal
    severity:       Severity
    description:    str
    detected_at:    datetime = Field(default_factory=datetime.utcnow)


class TurnoverForecast(BaseModel):
    """Projection de CA pour une startup."""
    startup_id:      str
    startup_name:    str
    horizon_months:  int
    actuals:         list[tuple[str, float]]     # [(YYYY-MM, value), ...]
    projected:       list[tuple[str, float]]     # [(YYYY-MM, value), ...]
    lower_bound:     list[tuple[str, float]]
    upper_bound:     list[tuple[str, float]]
    model_used:      str             # "ETS", "ARIMA", "linear_trend"


class PortfolioOutput(BaseModel):
    """Sortie complète de l'agent Portefeuille Non-Coté."""
    run_id:          str
    status:          AgentStatus
    as_of_date:      date
    startups:        list[StartupKPI]
    anomalies:       list[PortfolioAnomaly]
    forecasts:       list[TurnoverForecast]
    critical_count:  int
    total_invested_eur: float
    total_valuation_eur: float
    avg_runway_months:   float
    report_markdown: Optional[str] = None
    report_path:     Optional[str] = None


# ─────────────────────────────────────────────
# Data Integrity — Multi-Source Reconciliation
# ─────────────────────────────────────────────

class DataSourceStatus(BaseModel):
    """Statut d'une source de données (CRM, Wiki, BO) au moment du check."""
    source:        str           # identifiant machine : "affinity_crm", "notion", "back_office"
    display_name:  str           # nom affiché : "Affinity CRM"
    icon:          str           # emoji pour l'UI
    last_sync:     datetime      # horodatage de la dernière synchronisation réussie
    lag_minutes:   int           # retard en minutes vs. la source la plus fraîche
    records_count: int           # nombre d'enregistrements au moment du check
    status:        str           # "SYNCED" | "STALE" | "ERROR"


class SyncAction(BaseModel):
    """Action de synchronisation proposée ou exécutée par le DataIntegrityAgent."""
    action_id:      str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    trade_id:       str
    mismatch_type:  str
    source_from:    str          # source d'origine des données fiables
    source_to:      str          # destination à mettre à jour
    description:    str
    auto_resolve:   bool = False  # True = peut être résolu sans intervention humaine
    status:         str = "PROPOSED"  # "PROPOSED"|"EXECUTED"|"REJECTED"|"ESCALATED"
    proposed_at:    datetime = Field(default_factory=datetime.utcnow)
    executed_at:    Optional[datetime] = None
    executed_by:    str = "agent"
    impact_on_rate: float = 0.0   # amélioration estimée du match rate (%) si exécuté


class IntegrityReport(BaseModel):
    """Rapport d'intégrité multi-sources produit par DataIntegrityAgent."""
    run_id:            str
    checked_at:        datetime = Field(default_factory=datetime.utcnow)
    sources:           list[DataSourceStatus]
    proposed_actions:  list[SyncAction]
    has_sync_gap:      bool
    gap_severity:      str = "ok"        # "ok" | "warning" | "critical"
    gap_description:   Optional[str] = None
    match_rate_before: float
    match_rate_after:  float             # estimé si toutes les sync auto sont exécutées
    auto_resolvable:   int = 0           # nb d'actions auto
    needs_escalation:  int = 0           # nb d'actions nécessitant humain


# ─────────────────────────────────────────────
# Venture & Risk Monitor — Reporting Startup
# ─────────────────────────────────────────────

class ContractualTarget(BaseModel):
    """Objectif de CA mensuel contractuel (covenant investisseur / term sheet)."""
    startup_id:     str
    startup_name:   str
    milestone:      str            # "Covenant Series B", "Bridge Loan Milestone"
    month:          str            # "YYYY-MM"
    mrr_target_eur: float          # Objectif MRR mensuel contractuel


class StartupReport(BaseModel):
    """Rapport KPI généré automatiquement par l'agent StartupReporter."""
    startup_id:      str
    startup_name:    str
    generated_at:    datetime = Field(default_factory=datetime.utcnow)
    trigger:         str            # "manual" | "kpi_update" | "anomaly"
    mrr_eur:         float          # Monthly Recurring Revenue
    mrr_growth_pct:  float          # Croissance YoY
    burn_rate_eur:   float          # Consommation mensuelle
    runway_months:   float          # Cash / Burn rate
    burn_multiple:   Optional[float] = None  # Net Burn / Net New ARR (< 1.5x = bien)
    rule_of_40:      Optional[float] = None  # Growth% + Profit Margin% (> 40 = bien)
    arr_eur:         Optional[float] = None
    churn_pct:       Optional[float] = None
    key_insights:    list[str]
    risk_flags:      list[str]
    report_markdown: str
    report_status:   ReportStatus


# ─────────────────────────────────────────────
# Fraude Financière — CumCum / Rogue Trading
# ─────────────────────────────────────────────

class CumCumPattern(BaseModel):
    """
    Pattern de fraude fiscale aux dividendes détecté (schéma CumCum/CumEx).

    Réglementation applicable :
        - Art. 119bis CGI : retenue à la source 30% sur dividendes versés à non-résidents
        - DAC6 Hallmark E3 (Directive 2018/822/UE) : dispositifs transfrontaliers
        - MAR (Règlement 596/2014) : manipulation de marché
    """
    pattern_id:           str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    trade_ids:            list[str]
    isin:                 str
    instrument_name:      str
    counterparty:         str
    counterparty_country: str
    ex_div_date:          date
    days_to_ex_div:       int           # négatif = avant ex-div, positif = après
    notional_eur:         float
    volume_zscore:        float         # z-score vs volume historique de l'instrument
    is_round_trip:        bool          # aller-retour (BUY puis SELL, ou inverse)
    dividend_avoided_eur: float         # retenue à la source évitée estimée
    withholding_rate:     float = 0.30  # taux standard art. 119bis CGI
    risk_score:           float         # [0-1]  score de risque composite
    anomaly_score:        float         # Isolation Forest score (négatif = anormal)
    severity:             Severity
    dac6_reportable:      bool = True
    description:          str
    detected_at:          datetime = Field(default_factory=datetime.utcnow)


class FraudAlert(BaseModel):
    """Alerte de fraude générique (CumCum, Rogue Trading, AML, Circulaire)."""
    alert_id:             str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    pattern_type:         str           # "CUMCUM" | "ROGUE_TRADING" | "AML" | "CIRCULAR"
    severity:             Severity
    trade_ids:            list[str]
    instrument:           Optional[str] = None
    counterparty:         Optional[str] = None
    desk:                 Optional[str] = None
    notional_eur:         Optional[float] = None
    anomaly_score:        Optional[float] = None
    description:          str
    recommended_action:   str
    escalation_required:  bool
    regulatory_reference: Optional[str] = None   # "DAC6", "MAR", "EMIR", "AML"
    detected_at:          datetime = Field(default_factory=datetime.utcnow)


class FraudReport(BaseModel):
    """Rapport complet de surveillance fraude produit par CumCumDetectorAgent."""
    run_id:                str
    generated_at:          datetime = Field(default_factory=datetime.utcnow)
    run_date:              date
    total_trades_scanned:  int
    fr_equity_trades:      int           # actions françaises analysées
    cumcum_patterns:       list[CumCumPattern] = []
    rogue_trading_alerts:  list[FraudAlert]    = []
    aml_alerts:            list[FraudAlert]    = []
    total_tax_risk_eur:    float = 0.0   # total retenues à la source évitées
    critical_count:        int   = 0
    high_count:            int   = 0
    dac6_patterns_count:   int   = 0
    status:                str   = "CLEAN"  # "CLEAN" | "SUSPICIOUS" | "HIGH_RISK"


# ─────────────────────────────────────────────
# Model Drift Monitoring
# ─────────────────────────────────────────────

class DriftMetric(BaseModel):
    """Métrique de drift pour un modèle de prévision."""
    series:          str
    metric_name:     str          # "mape_drift" | "psi" | "coverage_drop" | "ks_pvalue"
    baseline_value:  float
    current_value:   float
    drift_pct:       float        # écart relatif vs baseline
    severity:        str          # "ok" | "warning" | "critical"
    threshold:       float
    checked_at:      datetime = Field(default_factory=datetime.utcnow)


class DriftReport(BaseModel):
    """Rapport de drift des modèles produit par ModelDriftMonitor."""
    run_id:          str
    generated_at:    datetime = Field(default_factory=datetime.utcnow)
    metrics:         list[DriftMetric] = []
    has_critical:    bool = False
    models_checked:  int  = 0
    retrain_needed:  list[str] = []   # séries nécessitant re-entraînement


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def compute_hash(data: Any) -> str:
    """SHA256 d'un objet sérialisable — pour audit lineage."""
    serialized = json.dumps(data, default=str, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()
