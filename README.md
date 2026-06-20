# CIB Flow — AI-Powered Financial Risk & Reconciliation Platform

![Version](https://img.shields.io/badge/version-2.0-blue)
![Python](https://img.shields.io/badge/python-3.10+-green)
![License](https://img.shields.io/badge/license-proprietary-red)

## Overview

**CIB Flow** is an enterprise-grade, multi-agent AI system designed for **Corporate & Investment Banking (CIB)** operations. It automates three critical financial processes:

1. **Risk Management & Forecasting** — Real-time anomaly detection, GARCH volatility forecasting, KPI monitoring
2. **Middle-Office Reconciliation** — Front-Office (FO) ↔ Back-Office (BO) trade reconciliation with mismatch detection
3. **Portfolio & Fraud Monitoring** — Non-listed (PE) portfolio KPI tracking and dividend tax fraud (CumCum/CumEx) detection

Built on **LangGraph orchestration** with **15 specialized agents**, CIB Flow provides a **Streamlit control room** for real-time monitoring and **automated report generation** via Groq LLM.

---

## 🎯 Visual Dashboard Overview

### 1. Main Control Room — Risk & Forecast

Real-time monitoring of all 7 agents with KPIs and forecast accuracy.

![Risk & Forecast Dashboard](images/image5.png)

**Key Metrics:**
- 7/7 agents active
- 12 reports generated last 24h
- 1 critical alert
- Forecast score: 85.6% (+1.3% vs previous day)

---

### 2. System Reports & KPI Summary

Historical reports and performance metrics per module.

![Reports Summary](images/image6.png)

**Modules Tracked:**
- Orchestrator — Agent execution count & run IDs
- Reporting — Number of generated reports
- Forecasting — MAPE score & trend
- Alerting — Critical & warning counts
- Data Quality — Overall quality score

---

### 3. Middle-Office Reconciliation

Automated FO (Murex) ↔ BO (Broadridge) trade matching.

![Middle-Office Reconciliation](images/image1.png)

**Match Summary:**
- 50 Front-Office trades (Murex)
- 49 Back-Office settlements (Broadridge)
- **86% matched** (43 trades)
- **8 mismatches** — 4 CRITICAL, 2 HIGH, 2 MEDIUM

---

### 4. Mismatch Detail Analysis

Deep dive into detected discrepancies with severity scoring.

![Mismatch Details](images/image2.png)

**Mismatch Types:**
- Price delta divergence
- Missing in Back-Office
- Quantity variance
- Orphaned Back-Office entries

Each mismatch is severity-scored (CRITICAL/HIGH/MEDIUM) with Trade ID & Instrument traceability.

---

### 5. Data Integrity & Proactive Sync

Multi-source synchronization status with automatic resolution.

![Data Integrity](images/image3.png)

**Data Sources:**
- Affinity CRM — ✅ SYNCED
- Notion (Data Shared) — ✅ SYNCED
- Back-Office Broadridge — ⚠️ STALE

**Proactive Sync Agent:**
- Detects synchronization gaps
- Proposes automatic resolutions (+2% match rate estimated)
- Escalates if human review needed

---

### 6. Venture & Risk Monitor — Portfolio

Non-listed (PE) portfolio KPI tracking with covenant breach forecasting.

![Venture Risk Monitor](images/image.png)

**Portfolio Metrics:**
- **MRR** (Monthly Recurring Revenue): €1,070K
- **Burn Multiple**: 7.32x
- **Runway**: 2.0 months
- **ML Anomalies Detected**: 3

**Covenant Monitoring:**
- AI forecast vs. Series B objectives (H1 2026)
- Automatic alerts on breach risk
- Manual / simulated KPI updates

---

### 7. Fraud & Compliance Escalation

Real-time fraud pattern detection and compliance workflow.

![Fraud & Compliance](images/image4.png)

**Active Escalations:**
- **BO-ORPHAN-001** — Manual verification required (orphaned settlement)
- **4 unsettled trades** at 23:00 cutoff (CRITICAL)

**Portfolio at Risk:**
- **MedTrace**: -26.8% vs. target → 🔴 **CRITICAL**
- **SecureAuth**: -22.3% vs. target → 🟠 **ALERT**
- Covenant breach imminent

---

### Key Features

✅ **15 Specialized AI Agents** — each with a distinct role in the pipeline  
✅ **Multi-Pipeline Architecture** — Risk, Reconciliation, Portfolio, and Fraud detection running in parallel  
✅ **Strict Data Contracts** — Pydantic v2 schemas enforce type safety across agents  
✅ **Real-Time Dashboard** — Streamlit control room with live KPIs and alert management  
✅ **LLM-Powered Reporting** — Groq Llama-3.3-70B generates narrative reports with Jinja2 templates  
✅ **Production-Ready** — Docker infrastructure, MLflow versioning, Jira integration, Teams alerting  
✅ **Audit & Lineage** — Every run traced for compliance and debugging  

---

## Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        DATA INGESTION                           │
│              (SQL, SFTP, APIs, CSV, Excel)                     │
└────────────────────────────┬────────────────────────────────────┘
                             ↓
        ┌────────────────────────────────────────────┐
        │      DATA QUALITY VALIDATION              │
        │  (Completeness, Coherence, Freshness)    │
        └────────────┬───────────────────────────────┘
                     ↓
        ┌─────────────────────────────────────────────────────┐
        │   PARALLEL PROCESSING (Risk + Recon + Fraud)       │
        └──┬──────────────────────────────────────────────────┘
           │
    ┌──────┴──────────────────────┬──────────────────────┐
    ↓                             ↓                       ↓
RISK PIPELINE             RECONCILIATION          PORTFOLIO & FRAUD
├─ Anomaly Detection       ├─ FO Scanner           ├─ Startup KPIs
├─ GARCH Forecasting       ├─ BO Auditor           ├─ CumCum Detector
├─ Statistical Tests       └─ Mediator
└─ Drift Monitoring
    │                             │                       │
    └──────────────┬──────────────┴───────────────────────┘
                   ↓
        ┌──────────────────────────┐
        │   REPORT GENERATION      │
        │  (Groq LLM + Jinja2)    │
        └────────┬─────────────────┘
                 ↓
        ┌──────────────────────────┐
        │  COMPLIANCE APPROVAL     │
        │   (Policy Guardrails)    │
        └────────┬─────────────────┘
                 ↓
        ┌──────────────────────────┐
        │   ALERTING & DELIVERY    │
        │ (Teams, Email, Jira)     │
        └──────────────────────────┘
```

### Agent Inventory

| Agent | Pipeline | Purpose | Status |
|-------|----------|---------|--------|
| **Ingestion** | Risk | Load & normalize data from multi-source connectors | ✅ Active |
| **Data Quality** | Risk | Validate completeness, coherence, freshness, rules | ✅ Active |
| **Anomaly Detector** | Risk | Isolation Forest, change-point detection, Z-score, PSI drift | ✅ Active |
| **Forecaster** | Risk | AutoETS, AutoARIMA, GARCH volatility, rolling backtest | ✅ Active |
| **Report Writer** | Risk | LLM-generated narrative reports (Markdown + PDF) | ✅ Active |
| **Compliance** | Risk | Policy guardrails, Jira ticketing for approval | ✅ Active |
| **Alerting** | Risk | Rule-based alerts, anti-spam deduplication, delivery | ✅ Active |
| **Front-Scanner** | Recon | FO trade scanner (Murex/Calypso style) | ✅ Active |
| **Back-Auditor** | Recon | BO settlement auditor | ✅ Active |
| **Mediator** | Recon | FO ↔ BO mismatch detection & severity scoring | ✅ Active |
| **Data Integrity** | Recon | Multi-source sync (CRM ↔ Notion ↔ BO) | ✅ Active |
| **Startup Reporter** | Portfolio | PE portfolio KPI reports (MRR, burn, MOIC, runway) | ✅ Active |
| **CumCum Detector** | Fraud | Dividend tax fraud detection (Art. 119bis CGI) | ✅ Active |
| **Supervisor** | Orchestration | LangGraph StateGraph orchestrator | ✅ Active |

---

## Dashboard

CIB Flow provides a **Streamlit control room** with 4 real-time monitoring tabs:

### Tab 1: Risk & Forecast

Real-time KPI monitoring with anomaly detection and forecasting metrics.

**Displays:**
- Latest PnL, VAR (1-day), volatility metrics
- Anomaly detection heatmap (when anomalies detected)
- Forecast vs. actuals chart with backtest metrics (MAE, RMSE, MAPE)
- Model version and execution timestamp

**Example Data:**
- PnL: €2.3M, VAR 1d: €1.2M, Volatility: 14.2%
- Anomaly Score: -0.26 (Isolation Forest)
- Forecast Accuracy: MAPE 3.2%

---

### Tab 2: Reconciliation Middle-Office

Trade matching dashboard for FO ↔ BO reconciliation.

**Displays:**
- Trade summary (total, matched, mismatch count, match rate %)
- Mismatch detail table with severity color-coding:
  - 🔴 **CRITICAL** — Price/Qty delta > 10% or missing trades
  - 🟠 **HIGH** — Price/Qty delta 5–10%
  - 🟡 **MEDIUM** — Price/Qty delta 1–5%
  - 🟢 **LOW** — Value date mismatches
- Mismatch types: PRICE, QUANTITY, MISSING_BO, MISSING_FO, VALUE_DATE

**Example Data:**
- Total FO trades: 145
- Matched: 138 (95.2%)
- Critical mismatches: 3 (qty variance on FO-20260620-0008)
- High severity: 2 (price gaps on FO-20260620-0004, FO-20260620-0028)

---

### Tab 3: Venture & Risk Monitor

Portfolio company KPI tracking for non-listed investments.

**Displays:**
- Portfolio summary: Total companies, companies at risk, aggregated MRR
- Company health status: Green (healthy), Yellow (watch), Red (risk)
- KPI cards per company:
  - **MRR** (Monthly Recurring Revenue) — monthly cash generation
  - **Burn Rate** — monthly cash burn (OPEX)
  - **Runway** — months until cash depletion at current burn
  - **ARR** (Annual Recurring Revenue) — annualized revenue
  - **Churn %** — customer churn rate
  - **Valuation** — latest post-money valuation
  - **MOIC** (Multiple on Invested Capital) — return multiple

**Example Data:**
- PE-001: Startup A | MRR €45K | Burn €32K | Runway 18.5 months | MOIC 2.3x
- PE-002: Startup B | MRR €82K | Burn €28K | Runway 45 months | MOIC 1.8x

---

### Tab 4: Fraud & Compliance

Fraud pattern detection and compliance approval workflow.

**Displays:**
- CumCum fraud patterns detected (dividend tax fraud):
  - Stock symbol, counterparty, ex-dividend date
  - Days to ex-div, transaction volume, risk score
  - Estimated dividend avoided (€)
  - Severity: CRITICAL, HIGH, MEDIUM, LOW
- Compliance check results:
  - Policy violations flagged
  - Approval status (pending, approved, rejected)
  - Jira ticket reference for tracking

**Example Data:**
- CumCum Pattern 506a9443: TotalEnergies | Risk €113.6K | Severity: HIGH
- CumCum Pattern a600b8af: BNP Paribas | Risk €1.035M | Severity: CRITICAL
- Rogue Trade FO-20260620-RT001: IF Score -0.26 | Notional €952.8M

---

## Quick Start

### Prerequisites

- **Python 3.10+**
- **pip** package manager
- **Virtual environment** (recommended)
- **API Keys:**
  - [Groq API key](https://console.groq.com) (free tier available)
  - Optional: Teams webhook, Jira credentials

### Installation

1. **Clone & navigate to project:**
   ```bash
   cd C:\Users\karim\Wacil_AI\Msc\ AI\Projet\Multi\ Agent\ Systemes
   ```

2. **Create virtual environment:**
   ```bash
   python -m venv .venv
   .venv\Scripts\Activate.ps1  # Windows
   source .venv/bin/activate   # macOS/Linux
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   ```bash
   # Copy and edit .env file
   cp .env.example .env
   # Edit .env and add:
   # GROQ_API_KEY=your_groq_key_here
   ```

### Launch Options

**Option 1: Streamlit Dashboard (Recommended for First-Time Users)**
```bash
streamlit run dashboard.py
```
Opens browser to `http://localhost:8501`  
Real-time monitoring of all 4 pipelines in a single control room.

**Option 2: Full Risk Pipeline**
```bash
python main.py --perimeter RISK_DAILY --dry-run
```
Runs complete pipeline: ingestion → data quality → forecast → report → compliance → alerting  
`--dry-run` flag prevents external notifications (Teams, Jira, email)

**Option 3: Middle-Office Reconciliation**
```bash
python main_recon.py --date 2026-02-22 --dry-run
```
Runs FO ↔ BO reconciliation for specified trade date  
Outputs mismatch report and alerts

### Demo Data

The project includes **`demo_data.csv`** with synthetic PnL, VAR, and volatility data for 2025-03-06 to 2025-07-22, enabling immediate testing without external data connectors.

---

## Technology Stack

### Orchestration & Core

| Component | Version | Purpose |
|-----------|---------|---------|
| **LangGraph** | 1.2+ | Agent graph orchestration & execution |
| **LangChain** | 0.2+ | LLM chains & memory management |
| **Pydantic** | 2.6+ | Data validation & serialization |

### Data Processing

| Component | Version | Purpose |
|-----------|---------|---------|
| **Pandas** | 2.2+ | Tabular data manipulation |
| **NumPy** | 1.26+ | Numerical computing |
| **SQLAlchemy** | 2.0+ | ORM & SQL toolkit |
| **PyArrow** | 15+ | Parquet & Arrow formats |

### Analytics & ML

| Component | Version | Purpose |
|-----------|---------|---------|
| **scikit-learn** | 1.4+ | Isolation Forest (anomaly detection) |
| **statsforecast** | 1.7+ | AutoETS, AutoARIMA forecasting |
| **ARCH** | 6.3+ | GARCH volatility models |
| **ruptures** | 1.1.9 | Change-point detection |
| **scipy** | 1.12+ | Statistical tests (KS, PSI, Z-score) |
| **PyOD** | 1.1.3 | Outlier detection toolkit |

### LLM & Reporting

| Component | Version | Purpose |
|-----------|---------|---------|
| **Groq** | 0.9+ | Inference API (llama-3.3-70b) |
| **Jinja2** | 3.1.3 | Template rendering for reports |
| **WeasyPrint** | 61.2+ | PDF generation |
| **Markdown** | 3.6+ | Report formatting |

### Dashboard & Visualization

| Component | Version | Purpose |
|-----------|---------|---------|
| **Streamlit** | 1.35+ | Web UI framework |
| **Plotly** | 5.20+ | Interactive charts & visualizations |

### Storage & Monitoring

| Component | Purpose |
|-----------|---------|
| **PostgreSQL** | Metadata, audit logs, run history |
| **MinIO** | S3-compatible object store (reports, models) |
| **MLflow** | Model versioning & experiment tracking |
| **Prometheus** | Metrics & monitoring |

### Infrastructure

| Component | Purpose |
|-----------|---------|
| **Docker Compose** | Container orchestration |
| **python-dotenv** | Environment variable management |

---

## Data Contracts

All agents communicate via **strict Pydantic v2 schemas**, ensuring type safety across pipelines.

### Core Schemas

#### RunContext
Propagated to all agents; contains run metadata:
```python
class RunContext(BaseModel):
    run_id: str                    # Unique run identifier
    run_date: date                 # Execution date
    perimeter: str                 # Pipeline identifier (RISK_DAILY, RECON, etc.)
    sources: list[str]             # Data sources used
    triggered_by: str              # Trigger (manual, scheduled, API)
    dry_run: bool                  # Dry-run flag (no external notifications)
```

#### Risk Pipeline Outputs

- **DQOutput** — Data quality validation results
  - `quality_score` (0–1), `issues` list, `tables_checked`, `data_hash`

- **AnomalyOutput** — Anomaly detection results
  - `anomalies` list, `has_critical` bool, `detector_type`, `z_scores`

- **ForecastOutput** — Forecasting results
  - `forecasts` (series → [ForecastPoint]), `metrics` (MAE/RMSE/MAPE), `model_version`

- **ReportOutput** — Generated report
  - `sections` (Markdown), `artifact_path` (S3), `tokens_used`, `prompt_version`

#### Reconciliation Schemas

- **Trade** (FO) — Front-Office trade ticket
  - `trade_id`, `instrument`, `ISIN`, `side`, `quantity`, `price`, `currency`, `desk`, `trader`, `counterparty`, `status`

- **Settlement** (BO) — Back-Office settlement record
  - `trade_id`, `settled_qty`, `settled_price`, `settlement_date`, `status`

- **Mismatch** — FO ↔ BO difference
  - `trade_id`, `desk`, `mismatch_type` (PRICE/QUANTITY/MISSING_BO/etc.), `severity`, `delta`, `detected_at`

#### Portfolio & Fraud Schemas

- **StartupKPI** — PE portfolio company metrics
  - `startup_id`, `sector`, `vintage`, `investment`, `valuation`, `revenue`, `growth%`, `burn_rate`, `cash`, `runway_months`, `ARR`, `churn%`, `employees`

- **CumCumPattern** — Dividend tax fraud pattern
  - `trade_ids`, `counterparty`, `ex_div_date`, `days_to_ex_div`, `notional`, `volume_zscore`, `is_round_trip`, `dividend_avoided`, `risk_score`

See `contracts/schemas.py` for complete definitions.

---

## Deployment

### Local Development

**Start infrastructure stack:**
```bash
docker compose -f infra/docker-compose.yml up -d
```

This launches:
- **PostgreSQL 16** (port 5432) — Metadata & audit
- **MinIO** (port 9000 API, 9001 console) — Object store
- **MLflow** (port 5000) — Model tracking
- **n8n** (port 5678) — Workflow orchestration

**Configure .env:**
```bash
DATABASE_URL=postgresql://cibflow:cibflow_secret@localhost:5432/cibflow
GROQ_API_KEY=your_groq_api_key
```

**Run pipeline:**
```bash
python main.py --perimeter RISK_DAILY
```

### Production Deployment

**Environment Configuration:**
- Use **PostgreSQL** (not SQLite) for durability
- Configure **MinIO bucket credentials** with strong passwords
- Set **GROQ_API_KEY**, **TEAMS_WEBHOOK_URL**, **JIRA_* credentials**
- Enable **MLflow** for experiment tracking

**Scaling:**
- Deploy via **Docker Swarm** or **Kubernetes**
- Use **managed PostgreSQL** (AWS RDS, Google Cloud SQL, etc.)
- Use **managed object storage** (AWS S3, Azure Blob Storage, etc.)
- Configure **Prometheus** for metrics & alerting

**Security:**
- Store secrets in **environment-specific .env** files (not in version control)
- Use **IAM roles** for cloud service authentication
- Enable **TLS/SSL** for all external connections
- Restrict **Teams webhook**, **Jira API tokens** to service accounts

---

## Monitoring & Audit

All runs are tracked in the **audit database** for compliance and debugging:

### Tables

- **cibflow_runs** — Run metadata
  - `run_id`, `run_date`, `perimeter`, `triggered_by`, `status`, `duration_ms`, `created_at`, `finished_at`, `error_summary`

- **cibflow_agent_audits** — Per-agent execution logs
  - `agent_name`, `run_id`, `status`, `data_hash`, `duration_ms`, `prompt_version`, `model_version`, `output_summary`, `created_at`

- **cibflow_approvals** — Compliance approval tracking
  - `approval_id`, `run_id`, `policy_violated`, `severity`, `jira_ticket`, `status`, `approved_by`, `approved_at`

### Lineage Tracking

Every agent output is hashed (SHA256) for audit trail:
```python
data_hash = sha256(json.dumps(output_data, sort_keys=True).encode()).hexdigest()
```

This enables:
- **Root cause analysis** — Trace data lineage backward
- **Reproducibility** — Recreate exact run with same hash
- **Compliance** — Prove data integrity for regulatory submissions

---

## Development

### Adding a New Agent

1. **Create agent file:** `agents/your_agent/agent.py`

2. **Inherit from BaseAgent:**
   ```python
   from agents.base import BaseAgent
   from contracts.schemas import RunContext, YourOutput
   
   class YourAgent(BaseAgent):
       async def run(self, ctx: RunContext) -> YourOutput:
           logger.info(f"[YourAgent] Starting...")
           # Your agent logic here
           return YourOutput(...)
   ```

3. **Add Pydantic schema:** Define `YourOutput` in `contracts/schemas.py`

4. **Register in orchestrator:** Add to `orchestrator/supervisor.py`

5. **Write tests:** Add test in `tests/test_your_agent.py`

### Code Standards

- **Type hints:** All functions must have type hints (PEP 484)
- **Docstrings:** Module, class, and function docstrings required
- **Logging:** Use structured logging (`logger.info`, `logger.error`)
- **Data validation:** Use Pydantic for all inputs/outputs
- **Error handling:** Graceful degradation with error accumulation

### Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=agents --cov-report=html

# Run specific test
pytest tests/test_anomaly_agent.py -v
```

---

## Contributing

1. **Create feature branch:** `git checkout -b feature/your-feature`
2. **Make changes** with tests & documentation
3. **Lint & format:** `ruff check . && ruff format .`
4. **Type check:** `mypy agents/ --strict`
5. **Run tests:** `pytest --cov`
6. **Submit pull request** with description

---

## Troubleshooting

### Streamlit "use_container_width" Warning
**Issue:** Deprecation warning on Streamlit 1.35+  
**Fix:** Already fixed in this version; uses `width='stretch'` instead

### Groq API Rate Limits
**Issue:** "429 Too Many Requests" from Groq  
**Fix:** Implement request throttling or upgrade to paid tier

### PostgreSQL Connection Refused
**Issue:** `psycopg2.OperationalError: could not connect to server`  
**Fix:** Verify `DATABASE_URL` in `.env` and ensure Postgres container is running (`docker ps`)

### MinIO Bucket Not Found
**Issue:** `NoSuchBucket` when uploading reports  
**Fix:** Manually create bucket via MinIO console (http://localhost:9001) or set up bucket policy

### No Anomalies Detected
**Issue:** Dashboard shows zero anomalies  
**Fix:** Normal behavior with synthetic demo data; run on production data to trigger detection

---

## License & Support

**Project:** CIB Flow  
**Version:** 2.0  
**Date:** 2026-06-20  
**Status:** Production-Ready  

For support, contact your organization's financial engineering team.

---

## Acknowledgments

Built with:
- **LangGraph** (agent orchestration)
- **Groq** (LLM inference)
- **Streamlit** (dashboard)
- **Pydantic** (data validation)
- **scikit-learn** (ML models)

---

**Last Updated:** 2026-06-20
