"""
dashboard.py
============
CIB Flow — Multi-Agent Control Room Dashboard.
Real-time SaaS interface for agent monitoring and oversight.

Usage:
    streamlit run dashboard.py
"""

from __future__ import annotations
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime, date, timedelta
from typing import Optional

# ─────────────────────────────────────────────
# Config Page (doit être le 1er appel Streamlit)
# ─────────────────────────────────────────────

st.set_page_config(
    page_title = "CIB Flow — Control Room",
    page_icon  = "🎯",
    layout     = "wide",
    initial_sidebar_state = "expanded",
)

# ─────────────────────────────────────────────
# CSS Corporate Theme
# ─────────────────────────────────────────────

CORPORATE_CSS = """
<style>
    /* Background */
    .stApp { background-color: #0f1117; }
    [data-testid="stSidebar"] {
        background-color: #0d1117;
        border-right: 1px solid #21262d;
    }

    /* KPI Cards */
    .kpi-card {
        background: linear-gradient(135deg, #1e2130 0%, #252a3d 100%);
        border: 1px solid #2d3561;
        border-radius: 12px;
        padding: 22px 20px;
        text-align: center;
        height: 120px;
    }
    .kpi-label {
        font-size: 11px;
        font-weight: 700;
        color: #8892b0;
        text-transform: uppercase;
        letter-spacing: 1.5px;
        margin-bottom: 10px;
    }
    .kpi-value {
        font-size: 38px;
        font-weight: 800;
        color: #e6f1ff;
        line-height: 1;
        margin-bottom: 6px;
    }
    .kpi-delta-pos { color: #64ffda; font-size: 12px; font-weight: 600; }
    .kpi-delta-neg { color: #ff6b6b; font-size: 12px; font-weight: 600; }
    .kpi-delta-neu { color: #8892b0; font-size: 12px; }

    /* Alert items */
    .alert-item {
        border-radius: 8px;
        padding: 10px 14px;
        margin-bottom: 8px;
        border-left: 4px solid;
    }
    .alert-critical { background: rgba(255,68,68,0.08);  border-color: #ff4444; }
    .alert-warning  { background: rgba(255,165,0,0.08);  border-color: #ffa500; }
    .alert-info     { background: rgba(100,255,218,0.06); border-color: #64ffda; }

    /* Section titles */
    .section-title {
        font-size: 12px;
        font-weight: 700;
        color: #8892b0;
        text-transform: uppercase;
        letter-spacing: 2px;
        margin-bottom: 14px;
        padding-bottom: 8px;
        border-bottom: 1px solid #21262d;
    }

    /* Live badge */
    .live-badge {
        background: #0d2b1f;
        border: 1px solid #64ffda;
        border-radius: 6px;
        padding: 5px 14px;
        font-size: 12px;
        font-weight: 700;
        color: #64ffda;
    }

    /* Hide Streamlit chrome */
    #MainMenu, footer, header { visibility: hidden; }
    .stDeployButton { display: none; }

    /* ── Venture & Risk Monitor ── */
    .countdown-box { border-radius: 10px; padding: 14px 16px; text-align: center; }
    .countdown-ok       { background: rgba(100,255,218,0.04); border: 1px solid rgba(100,255,218,.35); }
    .countdown-warning  { background: rgba(255,165,0,0.06);   border: 1px solid rgba(255,165,0,.7); }
    .countdown-critical { background: rgba(255,68,68,0.08);   border: 1px solid rgba(255,68,68,.8); }
    .beat-badge { border-radius: 6px; padding: 5px 12px; font-size: 12px; font-weight: 700; display: inline-block; }
    .beat-pos { background: rgba(100,255,218,0.1); border: 1px solid #64ffda; color: #64ffda; }
    .beat-neg { background: rgba(255,68,68,0.1);   border: 1px solid #ff4444; color: #ff4444; }
    .vrm-kpi { background: #141824; border: 1px solid #1e2640; border-radius: 10px; padding: 14px 16px; text-align: center; }
    .vrm-kpi-val { font-size: 26px; font-weight: 800; color: #e6f1ff; line-height: 1.1; }
    .vrm-kpi-lbl { font-size: 10px; font-weight: 700; color: #8892b0; text-transform: uppercase; letter-spacing: 1.5px; margin-bottom: 6px; }
    .vrm-kpi-sub { font-size: 10px; color: #4a5568; margin-top: 4px; }
</style>
"""

# ─────────────────────────────────────────────
# Data Layer — Mock (remplacer par vrais loaders)
# ─────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_kpis(run_date: date) -> dict:
    """
    KPIs du jour.
    Remplacer par :
        SELECT COUNT(*), AVG(score) FROM audit.runs WHERE run_date = :run_date
    """
    np.random.seed(int(run_date.strftime("%Y%m%d")) % 999)
    n_alertes = np.random.randint(0, 5)
    return {
        "agents_actifs":     7,
        "rapports_24h":      np.random.randint(4, 14),
        "alertes_critiques": n_alertes,
        "score_forecast":    round(np.random.uniform(72.0, 97.0), 1),
        "delta_rapports":    "+2 vs hier",
        "delta_alertes":     f"{'-' if n_alertes < 3 else '+'}{abs(n_alertes-3)} vs hier",
        "delta_score":       "+1.3% vs hier",
        "alertes_ok":        n_alertes == 0,
    }


@st.cache_data(ttl=60)
def load_forecast_data(series_name: str = "PnL") -> pd.DataFrame:
    """
    Historique + forecast pour le graphique.
    Remplacer par :
        SELECT * FROM bronze.risk_series + forecasting_output WHERE series = :series_name
    """
    seeds = {"PnL": 42, "VaR_1d": 7, "Volatility": 13}
    np.random.seed(seeds.get(series_name, 42))

    n_hist      = 60
    dates_hist  = pd.bdate_range(end=date.today(), periods=n_hist)
    values_hist = np.cumsum(np.random.normal(0, 1, n_hist)) * (10_000 if series_name == "PnL" else 500 if series_name == "VaR_1d" else 0.01)
    if series_name == "Volatility":
        values_hist = np.abs(values_hist) + 0.12

    horizon     = 5
    dates_fore  = pd.bdate_range(start=dates_hist[-1] + timedelta(days=1), periods=horizon)
    last_val    = values_hist[-1]
    values_fore = last_val + np.cumsum(np.random.normal(0, 0.5, horizon)) * (8_000 if series_name == "PnL" else 400 if series_name == "VaR_1d" else 0.008)
    spread      = np.abs(values_fore) * 0.08 + np.random.uniform(200, 800, horizon)
    ci_up       = values_fore + spread
    ci_lo       = values_fore - spread

    hist = pd.DataFrame({"date": dates_hist, "value": values_hist, "type": "Historique", "ci_up": np.nan, "ci_lo": np.nan})
    fore = pd.DataFrame({"date": dates_fore, "value": values_fore, "type": "Forecast",   "ci_up": ci_up,  "ci_lo": ci_lo})
    return pd.concat([hist, fore], ignore_index=True)


@st.cache_data(ttl=60)
def load_alerts(filters: tuple[str, ...]) -> pd.DataFrame:
    """
    Alertes système récentes.
    Remplacer par :
        SELECT * FROM audit.agent_logs WHERE severity IN (...) ORDER BY ts DESC LIMIT 30
    """
    raw = [
        {"time": "01:43:47", "severity": "CRITICAL", "agent": "Anomaly",       "message": "3 anomalies CRITICAL détectées — PnL DESK_A"},
        {"time": "01:43:46", "severity": "WARNING",  "agent": "Compliance",    "message": "Check no_critical_anomalies échoué — approbation requise"},
        {"time": "01:43:45", "severity": "CRITICAL", "agent": "Anomaly",       "message": "Isolation Forest: 8 outliers RiskFactors multivariés"},
        {"time": "01:43:44", "severity": "INFO",     "agent": "Alerting",      "message": "3 alertes envoyées Teams · 3 supprimées (cooldown 4h)"},
        {"time": "01:43:43", "severity": "INFO",     "agent": "Report Writer", "message": "Rapport RISK_DAILY_6100acc6 généré (Markdown)"},
        {"time": "01:43:42", "severity": "INFO",     "agent": "Data Quality",  "message": "Score DQ 100% · 4 checks passés sans anomalie"},
        {"time": "01:43:41", "severity": "WARNING",  "agent": "Forecasting",   "message": "PnL backtest: All arrays must be of the same length (10/10 splits)"},
        {"time": "01:43:40", "severity": "INFO",     "agent": "Anomaly",       "message": "VaR_1d z-score: 4 anomalies · PnL changepoint: 4 ruptures"},
        {"time": "01:43:39", "severity": "INFO",     "agent": "Ingestion",     "message": "252 lignes chargées → bronze.risk_series (hash OK)"},
    ]
    df = pd.DataFrame(raw)
    severity_map = {"Critique": "CRITICAL", "Warning": "WARNING", "Info": "INFO"}
    active = [severity_map[f] for f in filters if f in severity_map]
    if active:
        df = df[df["severity"].isin(active)]
    return df.reset_index(drop=True)


@st.cache_data(ttl=60)
def load_reports(run_date: date) -> pd.DataFrame:
    """
    Derniers rapports générés.
    Remplacer par :
        SELECT * FROM audit.runs WHERE run_date >= :run_date ORDER BY created_at DESC LIMIT 10
    """
    rows = [
        {"Run ID": f"RISK_DAILY_6100acc6",  "Périmètre": "RISK_DAILY",   "Heure": "01:43:47", "DQ Score": "100.0%", "Agents": "7/7", "Statut": "Validé ✓"},
        {"Run ID": f"PNL_WEEKLY_3f2a1b",    "Périmètre": "PNL_WEEKLY",   "Heure": "00:15:02", "DQ Score": "98.5%",  "Agents": "7/7", "Statut": "Validé ✓"},
        {"Run ID": f"CREDIT_DAILY_9c8e7d",  "Périmètre": "CREDIT_DAILY", "Heure": "23:55:11", "DQ Score": "87.2%",  "Agents": "6/7", "Statut": "En cours ⏳"},
        {"Run ID": f"MARKET_RISK_2b4f6a",   "Périmètre": "MARKET_RISK",  "Heure": "22:30:44", "DQ Score": "—",      "Agents": "3/7", "Statut": "Erreur ✗"},
        {"Run ID": f"RISK_DAILY_1a0d9c",    "Périmètre": "RISK_DAILY",   "Heure": "21:10:09", "DQ Score": "94.1%",  "Agents": "7/7", "Statut": "Validé ✓"},
    ]
    return pd.DataFrame(rows)


# ─────────────────────────────────────────────
# Components
# ─────────────────────────────────────────────

def render_kpi_card(label: str, value: str, delta: str, positive: bool = True, neutral: bool = False):
    delta_class = "kpi-delta-neu" if neutral else ("kpi-delta-pos" if positive else "kpi-delta-neg")
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">{label}</div>
        <div class="kpi-value">{value}</div>
        <div class="{delta_class}">{delta}</div>
    </div>
    """, unsafe_allow_html=True)


def render_kpi_table(rows: list[dict], status_col: str = "Statut") -> None:
    """Affiche un DataFrame stylisté des KPIs avec coloration du statut."""
    df = pd.DataFrame(rows)

    def _style_statut(val):
        v = str(val)
        if "🔴" in v or "CRIT" in v: return "color:#ff4444; font-weight:700"
        if "⚠️" in v or "WARN" in v:  return "color:#ffa500; font-weight:700"
        if "✅" in v or "OK"   in v:  return "color:#64ffda; font-weight:600"
        return "color:#8892b0"

    styled = df.style.map(_style_statut, subset=[status_col])
    st.dataframe(styled, use_container_width=True,hide_index=True)


def render_forecast_chart(df: pd.DataFrame, series_name: str) -> go.Figure:
    hist = df[df["type"] == "Historique"]
    fore = df[df["type"] == "Forecast"]

    fig = go.Figure()

    # Confidence interval band
    fig.add_trace(go.Scatter(
        x    = pd.concat([fore["date"], fore["date"][::-1]]),
        y    = pd.concat([fore["ci_up"], fore["ci_lo"][::-1]]),
        fill = "toself",
        fillcolor = "rgba(100,255,218,0.07)",
        line      = dict(color="rgba(255,255,255,0)"),
        name      = "IC 80%",
        hoverinfo = "skip",
    ))
    # Historical
    fig.add_trace(go.Scatter(
        x    = hist["date"], y = hist["value"],
        mode = "lines",
        name = "Historique",
        line = dict(color="#64b5f6", width=2),
    ))
    # Forecast
    fig.add_trace(go.Scatter(
        x      = fore["date"], y = fore["value"],
        mode   = "lines+markers",
        name   = "Forecast",
        line   = dict(color="#64ffda", width=2.5, dash="dash"),
        marker = dict(size=7, color="#64ffda", symbol="diamond"),
    ))

    split_date = hist["date"].iloc[-1]
    fig.add_vline(x=str(split_date), line_dash="dot", line_color="#3d4f6e", line_width=1.5)
    fig.add_annotation(
        x=str(split_date), y=1.04, yref="paper",
        text="↑ Aujourd'hui", showarrow=False,
        font=dict(color="#8892b0", size=11), xanchor="left",
    )

    fig.update_layout(
        paper_bgcolor = "#1e2130",
        plot_bgcolor  = "#1e2130",
        font          = dict(color="#8892b0", family="Inter, sans-serif"),
        legend        = dict(bgcolor="rgba(0,0,0,0)", orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis         = dict(gridcolor="#1a2030", zeroline=False, showline=False),
        yaxis         = dict(gridcolor="#1a2030", zeroline=False, showline=False),
        margin        = dict(l=10, r=10, t=40, b=10),
        height        = 370,
        hovermode     = "x unified",
    )
    return fig


def render_alert_item(row: pd.Series):
    css_map  = {"CRITICAL": "alert-critical", "WARNING": "alert-warning", "INFO": "alert-info"}
    icon_map = {"CRITICAL": "🔴", "WARNING": "🟠", "INFO": "🔵"}
    css  = css_map.get(row["severity"], "alert-info")
    icon = icon_map.get(row["severity"], "⚪")
    st.markdown(f"""
    <div class="alert-item {css}">
        <div style="display:flex; justify-content:space-between; margin-bottom:3px;">
            <span style="font-size:12px; font-weight:700; color:#ccd6f6;">{icon} {row['agent']}</span>
            <span style="font-size:11px; color:#8892b0;">{row['time']}</span>
        </div>
        <div style="font-size:12px; color:#a8b2d8; line-height:1.4;">{row['message']}</div>
    </div>
    """, unsafe_allow_html=True)


def render_reports_table(df: pd.DataFrame):
    def style_statut(val: str) -> str:
        if "Validé"   in val: return "color: #64ffda; font-weight: 700"
        if "En cours" in val: return "color: #ffa500; font-weight: 700"
        if "Erreur"   in val: return "color: #ff6b6b; font-weight: 700"
        return ""
    styled = df.style.map(style_statut, subset=["Statut"])
    st.dataframe(styled, use_container_width=True,hide_index=True, height=225)


# ─────────────────────────────────────────────
# Portfolio Non-Coté — Data & Components
# ─────────────────────────────────────────────

@st.cache_data(ttl=120)
def load_portfolio_data(run_date: date) -> object:
    """Lance l'analyse du portefeuille non-coté via PortfolioOrchestrator."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from agents.portfolio.orchestrator import PortfolioOrchestrator
    orch = PortfolioOrchestrator()
    return orch.run(run_date=run_date, generate_report=False)


# ─────────────────────────────────────────────
# Venture & Risk Monitor — Contractual Targets
# ─────────────────────────────────────────────

# Objectifs de MRR contractuels par startup (term sheet / covenants investisseur).
# Clé = startup_name, valeur = {"milestone": str, "targets": {YYYY-MM: float}}
_CONTRACTUAL_TARGETS: dict[str, dict] = {
    "PayEdge": {
        "milestone": "Covenant Series B — H1 2026",
        "targets": {
            "2025-03": 158_000, "2025-04": 164_000, "2025-05": 170_000,
            "2025-06": 176_000, "2025-07": 183_000, "2025-08": 190_000,
            "2025-09": 196_000, "2025-10": 202_000, "2025-11": 208_000,
            "2025-12": 215_000, "2026-01": 222_000, "2026-02": 228_000,
            "2026-03": 235_000, "2026-04": 242_000, "2026-05": 250_000,
            "2026-06": 258_000, "2026-07": 265_000, "2026-08": 272_000,
        },
    },
    "AgriSense": {
        "milestone": "Bridge Loan Milestone — Q1 2026",
        "targets": {
            "2025-03": 71_000, "2025-04": 73_000, "2025-05": 75_000,
            "2025-06": 77_000, "2025-07": 78_000, "2025-08": 79_000,
            "2025-09": 80_000, "2025-10": 81_000, "2025-11": 82_000,
            "2025-12": 83_000, "2026-01": 84_000, "2026-02": 85_000,
            "2026-03": 86_000, "2026-04": 87_000, "2026-05": 88_000,
            "2026-06": 89_000, "2026-07": 90_000, "2026-08": 91_000,
        },
    },
    "MedTrace": {
        "milestone": "Covenant Series C — Q3 2026",
        "targets": {
            "2025-03": 192_000, "2025-04": 202_000, "2025-05": 215_000,
            "2025-06": 228_000, "2025-07": 240_000, "2025-08": 252_000,
            "2025-09": 262_000, "2025-10": 272_000, "2025-11": 282_000,
            "2025-12": 292_000, "2026-01": 302_000, "2026-02": 312_000,
            "2026-03": 322_000, "2026-04": 332_000, "2026-05": 342_000,
            "2026-06": 352_000, "2026-07": 362_000, "2026-08": 372_000,
        },
    },
    "CarbonLedger": {
        "milestone": "Seed Milestone — H2 2026",
        "targets": {
            "2025-03": 16_000, "2025-04": 19_000, "2025-05": 22_000,
            "2025-06": 26_000, "2025-07": 30_000, "2025-08": 35_000,
            "2025-09": 39_000, "2025-10": 43_000, "2025-11": 47_000,
            "2025-12": 51_000, "2026-01": 55_000, "2026-02": 59_000,
            "2026-03": 63_000, "2026-04": 67_000, "2026-05": 71_000,
            "2026-06": 75_000, "2026-07": 79_000, "2026-08": 83_000,
        },
    },
    "LogiChain": {
        "milestone": "Refinancement conditionné — Q1 2026",
        "targets": {
            "2025-03": 332_000, "2025-04": 335_000, "2025-05": 338_000,
            "2025-06": 342_000, "2025-07": 346_000, "2025-08": 350_000,
            "2025-09": 354_000, "2025-10": 358_000, "2025-11": 362_000,
            "2025-12": 366_000, "2026-01": 370_000, "2026-02": 374_000,
            "2026-03": 378_000, "2026-04": 382_000, "2026-05": 386_000,
            "2026-06": 390_000, "2026-07": 394_000, "2026-08": 398_000,
        },
    },
    "SecureAuth": {
        "milestone": "Covenant Series B — Q2 2026",
        "targets": {
            "2025-03": 94_000, "2025-04": 102_000, "2025-05": 110_000,
            "2025-06": 118_000, "2025-07": 127_000, "2025-08": 136_000,
            "2025-09": 145_000, "2025-10": 154_000, "2025-11": 162_000,
            "2025-12": 168_000, "2026-01": 174_000, "2026-02": 179_000,
            "2026-03": 184_000, "2026-04": 189_000, "2026-05": 194_000,
            "2026-06": 199_000, "2026-07": 204_000, "2026-08": 209_000,
        },
    },
}


def _build_portfolio_context(portfolio) -> str:
    """Construit le contexte textuel du portefeuille pour le Chat Q&A (Groq)."""
    moic = portfolio.total_valuation_eur / portfolio.total_invested_eur if portfolio.total_invested_eur else 0
    lines = [
        f"PORTEFEUILLE CA-CIB PE — {portfolio.as_of_date}",
        f"Capital: {portfolio.total_invested_eur/1e6:.1f}M€ | "
        f"Valorisation: {portfolio.total_valuation_eur/1e6:.1f}M€ | "
        f"MOIC: {moic:.2f}x | Runway moy: {portfolio.avg_runway_months:.1f}m",
        "",
        "STARTUPS:",
    ]
    for s in portfolio.startups:
        mrr = (s.arr_eur or s.revenue_eur) / 12
        tgt = _CONTRACTUAL_TARGETS.get(s.name, {}).get("milestone", "—")
        lines.append(
            f"  - {s.name} ({s.sector}): MRR={mrr/1e3:.0f}k€/m | "
            f"Croissance={s.revenue_growth_pct:+.0f}% | "
            f"Burn={s.burn_rate_eur/1e3:.0f}k€/m | "
            f"Runway={s.runway_months:.1f}m | "
            f"Val={s.valuation_eur/1e6:.1f}M€ | MOIC={s.valuation_eur/s.investment_eur:.2f}x | "
            f"Covenant: {tgt}"
        )
    if portfolio.anomalies:
        lines.append("\nANOMALIES ML (Isolation Forest):")
        for a in portfolio.anomalies:
            lines.append(
                f"  - [{a.severity}] {a.startup_name}: {a.kpi_name}={a.observed_value:.1f} "
                f"(attendu {a.expected_range[0]:.0f}–{a.expected_range[1]:.0f})"
            )
    return "\n".join(lines)


# ─────────────────────────────────────────────
# VRM — Component 2 : Future Turnover Chart
# ─────────────────────────────────────────────

def render_mrr_forecast_chart(portfolio):
    """Graphique MRR réel vs AI Forecast vs Objectif Contractuel."""
    if not portfolio.forecasts:
        st.info("Aucune donnée de forecast disponible.")
        return

    startup_names = [f.startup_name for f in portfolio.forecasts]
    selected = st.selectbox(
        "Startup", startup_names,
        key="vrm_forecast_select", label_visibility="collapsed",
    )
    fc = next((f for f in portfolio.forecasts if f.startup_name == selected), None)
    if not fc:
        return

    meta    = _CONTRACTUAL_TARGETS.get(selected, {})
    targets = meta.get("targets", {})
    milestone = meta.get("milestone", "Objectif contractuel")

    # Data prep
    act_x = [a[0] for a in fc.actuals]
    act_y = [a[1] / 1_000 for a in fc.actuals]
    prj_x = [p[0] for p in fc.projected]
    prj_y = [p[1] / 1_000 for p in fc.projected]
    lb_y  = [p[1] / 1_000 for p in fc.lower_bound]
    ub_y  = [p[1] / 1_000 for p in fc.upper_bound]

    all_x  = act_x + prj_x
    tgt_y  = [targets.get(m, None) for m in all_x]
    tgt_yk = [v / 1_000 if v is not None else None for v in tgt_y]

    # Beat/miss (last actual vs contractual target)
    beat_miss = None
    if act_y and len(act_x) > 0:
        t_at_last = targets.get(act_x[-1])
        if t_at_last:
            beat_miss = (act_y[-1] * 1_000 - t_at_last) / t_at_last * 100

    fig = go.Figure()

    # IC band
    fig.add_trace(go.Scatter(
        x=prj_x + prj_x[::-1], y=ub_y + lb_y[::-1],
        fill="toself", fillcolor="rgba(100,255,218,0.06)",
        line=dict(color="rgba(0,0,0,0)"), name="IC 90%", hoverinfo="skip",
    ))
    # Contractual target
    if any(v is not None for v in tgt_yk):
        fig.add_trace(go.Scatter(
            x=all_x, y=tgt_yk, mode="lines+markers",
            name=f"Objectif · {milestone}",
            line=dict(color="#ffa500", width=2, dash="dot"),
            marker=dict(size=5, color="#ffa500", symbol="square"),
        ))
    # Actuals
    fig.add_trace(go.Scatter(
        x=act_x, y=act_y, mode="lines+markers", name="MRR Réel",
        line=dict(color="#64b5f6", width=2.5),
        marker=dict(size=6, color="#64b5f6"),
    ))
    # AI Forecast
    fig.add_trace(go.Scatter(
        x=prj_x, y=prj_y, mode="lines+markers", name="Forecast IA",
        line=dict(color="#64ffda", width=2.5, dash="dash"),
        marker=dict(size=7, color="#64ffda", symbol="diamond"),
    ))
    if act_x:
        fig.add_vline(x=act_x[-1], line_dash="dot", line_color="#3d4f6e", line_width=1.5)
        fig.add_annotation(
            x=act_x[-1], y=1.06, yref="paper",
            text="↑ Aujourd'hui", showarrow=False,
            font=dict(color="#8892b0", size=10), xanchor="left",
        )
    fig.update_layout(
        paper_bgcolor="#1e2130", plot_bgcolor="#1e2130",
        font=dict(color="#8892b0", family="Inter, sans-serif"),
        yaxis_title="Revenue mensuel (k€)",
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h",
                    yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(gridcolor="#1a2030", zeroline=False, tickangle=-30),
        yaxis=dict(gridcolor="#1a2030", zeroline=False),
        margin=dict(l=10, r=10, t=50, b=10), height=340,
        hovermode="x unified",
    )
    st.plotly_chart(fig, use_container_width=True,config={"displayModeBar": False})

    # Beat/miss badge
    if beat_miss is not None:
        sign   = "+" if beat_miss >= 0 else ""
        cls    = "beat-pos" if beat_miss >= 0 else "beat-neg"
        verdict = "En avance sur objectif" if beat_miss >= 0 else "En retard sur objectif"
        st.markdown(
            f'<span class="beat-badge {cls}">{sign}{beat_miss:.1f}% vs objectif</span>'
            f'<span style="font-size:11px; color:#4a5568; margin-left:10px;">{verdict} · {milestone}</span>',
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────
# VRM — Component 3 : Alertes de Conformité
# ─────────────────────────────────────────────

def render_compliance_alerts(portfolio):
    """Countdown cut-offs + alertes anomalies ML avec temps restant."""
    import calendar
    now = datetime.now()

    # Daily settlement cut-off (17:00)
    daily = now.replace(hour=17, minute=0, second=0, microsecond=0)
    if now >= daily:
        daily += timedelta(days=1)

    # Monthly LP reporting (last calendar day at 18:00)
    last_day    = calendar.monthrange(now.year, now.month)[1]
    monthly     = now.replace(day=last_day, hour=18, minute=0, second=0, microsecond=0)
    if now >= monthly:
        nm = now.month % 12 + 1
        ny = now.year + (1 if nm == 1 else 0)
        monthly = datetime(ny, nm, calendar.monthrange(ny, nm)[1], 18, 0, 0)

    # Next Investment Committee (next Monday 09:00)
    days_to_mon = (7 - now.weekday()) % 7 or 7
    ic_date     = (now + timedelta(days=days_to_mon)).replace(hour=9, minute=0, second=0, microsecond=0)

    def fmt(dt):
        delta = int((dt - now).total_seconds())
        if delta <= 0:
            return "EXPIRÉ", "critical"
        h, r   = divmod(delta, 3600)
        m      = r // 60
        d      = h // 24
        h      = h % 24
        if d > 7:
            return f"{d} jours", "ok"
        if d > 2:
            return f"{d}j {h:02d}h", "warning"
        if h > 4:
            return f"{h}h {m:02d}min", "warning"
        return f"{h}h {m:02d}min", "critical"

    cutoffs = [
        ("⏰", "Cut-off Settlement T+2",    daily,   "Règlement quotidien 17:00 CET"),
        ("📋", "Reporting Mensuel LP",       monthly, "Rapport mensuel Limited Partners"),
        ("🏛️", "Comité d'Investissement",    ic_date, "Prochaine session IC"),
    ]

    st.markdown('<div class="section-title">⚡ Conformité & Échéances Critiques</div>',
                unsafe_allow_html=True)
    cols = st.columns(3)
    color_map = {
        "ok":       ("#64ffda", "countdown-ok"),
        "warning":  ("#ffa500", "countdown-warning"),
        "critical": ("#ff4444", "countdown-critical"),
    }
    for i, (icon, label, dt, desc) in enumerate(cutoffs):
        time_str, urgency = fmt(dt)
        col_hex, css_cls  = color_map[urgency]
        with cols[i]:
            st.markdown(f"""
            <div class="countdown-box {css_cls}">
                <div style="font-size:11px; font-weight:700; color:{col_hex};
                            text-transform:uppercase; letter-spacing:1px; margin-bottom:6px;">
                    {icon} {label}
                </div>
                <div style="font-size:28px; font-weight:900; color:#e6f1ff; line-height:1.1;">
                    {time_str}
                </div>
                <div style="font-size:10px; color:#4a5568; margin-top:6px;">{desc}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Anomaly-driven compliance alerts
    daily_str, _ = fmt(daily)
    criticals = [a for a in portfolio.anomalies if a.severity in ("CRITICAL", "HIGH")]
    if criticals:
        for a in criticals:
            sev_col = "#ff4444" if a.severity == "CRITICAL" else "#ffa500"
            st.markdown(f"""
            <div style="background:rgba(255,68,68,0.06); border:1px solid {sev_col};
                        border-radius:8px; padding:12px 16px; margin-bottom:8px;
                        display:flex; justify-content:space-between; align-items:center;">
                <div style="flex:1;">
                    <div style="font-size:12px; font-weight:700; color:{sev_col};">
                        🚨 [{a.severity}] {a.startup_name} — Anomalie KPI détectée par ML
                    </div>
                    <div style="font-size:11px; color:#8892b0; margin-top:3px; line-height:1.4;">
                        {a.description}
                    </div>
                </div>
                <div style="text-align:right; min-width:110px; padding-left:16px;">
                    <div style="font-size:9px; color:#8892b0; text-transform:uppercase;">Cut-off dans</div>
                    <div style="font-size:18px; font-weight:800; color:{sev_col};">{daily_str}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="background:rgba(100,255,218,0.04); border:1px solid rgba(100,255,218,.25);
                    border-radius:8px; padding:12px 16px; font-size:12px; color:#64ffda;">
            ✅ Aucune anomalie critique — conformité satisfaisante sur ce run.
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# VRM — Component 1 : Startup Reporter Widget
# ─────────────────────────────────────────────

def render_startup_reporter_widget(portfolio):
    """Panneau de génération de rapport KPI startup (manuel + trigger simulé)."""
    import sys, os, uuid
    sys.path.insert(0, os.path.dirname(__file__))
    from agents.startup_reporter.agent import StartupReporterAgent
    from contracts.schemas import RunContext

    st.markdown('<div class="section-title">📄 Startup Reporter</div>', unsafe_allow_html=True)

    startup_names = [s.name for s in portfolio.startups]
    sel_name = st.selectbox("Startup", startup_names, key="vrm_reporter_select",
                             label_visibility="collapsed")
    startup = next((s for s in portfolio.startups if s.name == sel_name), None)
    if not startup:
        return

    anomalies_for = [a for a in portfolio.anomalies if a.startup_id == startup.startup_id]
    has_anomaly   = len(anomalies_for) > 0

    # Status strip
    runway = startup.runway_months
    r_col  = "#ff4444" if runway < 3 else "#ffa500" if runway < 6 else "#64ffda"
    st.markdown(f"""
    <div style="display:flex; gap:10px; margin-bottom:10px; flex-wrap:wrap;">
        <span style="background:rgba(100,181,246,0.1); border:1px solid #64b5f644;
                     border-radius:5px; padding:3px 10px; font-size:11px; color:#64b5f6;">
            MRR {(startup.arr_eur or startup.revenue_eur)/12/1e3:.0f} k€/m
        </span>
        <span style="background:rgba({('255,68,68' if runway<3 else '255,165,0' if runway<6 else '100,255,218')},0.1);
                     border:1px solid {r_col}44; border-radius:5px; padding:3px 10px;
                     font-size:11px; color:{r_col};">
            Runway {runway:.1f} mois
        </span>
        {'<span style="background:rgba(255,68,68,0.1); border:1px solid #ff444444; border-radius:5px; padding:3px 10px; font-size:11px; color:#ff4444;">⚠ Anomalie ML</span>' if has_anomaly else ''}
    </div>
    """, unsafe_allow_html=True)

    col_b1, col_b2 = st.columns(2)
    with col_b1:
        manual_btn = st.button("📋 Rapport Manuel", use_container_width=True,
                               key="vrm_btn_manual")
    with col_b2:
        event_btn  = st.button("⚡ Simuler MAJ KPI", use_container_width=True,
                               key="vrm_btn_event",
                               type="primary" if has_anomaly else "secondary")

    trigger_type = "manual" if manual_btn else ("kpi_update" if event_btn else None)

    if trigger_type:
        ctx = RunContext(
            run_id       = f"reporter_{startup.startup_id}_{uuid.uuid4().hex[:6]}",
            run_date     = date.today(),
            perimeter    = "STARTUP_REPORTING",
            sources      = ["kpi_feed"],
            triggered_by = trigger_type,
        )
        agent = StartupReporterAgent()
        with st.spinner(f"Analyse de {startup.name}..."):
            report = agent.run(ctx, startup, anomalies=anomalies_for, trigger=trigger_type)

        # Quick metrics
        mc1, mc2, mc3 = st.columns(3)
        mc1.metric("MRR", f"{report.mrr_eur/1e3:.1f} k€")
        mc2.metric("Runway", f"{report.runway_months:.1f} m")
        mc3.metric("Burn ×", f"{report.burn_multiple:.2f}x" if report.burn_multiple else "N/A")

        if report.rule_of_40 is not None:
            r40c = "#64ffda" if report.rule_of_40 >= 40 else "#ffa500" if report.rule_of_40 >= 20 else "#ff4444"
            st.markdown(
                f'<div style="font-size:11px; color:{r40c}; padding:4px 0; font-weight:700;">'
                f'Rule of 40 : {report.rule_of_40:.0f}</div>',
                unsafe_allow_html=True,
            )

        for flag in report.risk_flags:
            fc = "#ff4444" if "CRITICAL" in flag else "#ffa500"
            st.markdown(f'<div style="font-size:11px; color:{fc}; padding:2px 0;">⚠ {flag}</div>',
                        unsafe_allow_html=True)

        with st.expander(f"📄 Rapport complet — {startup.name}", expanded=bool(report.risk_flags)):
            st.markdown(report.report_markdown)

        st.download_button(
            "⬇️ Télécharger rapport (.md)",
            data=report.report_markdown,
            file_name=f"kpi_{startup.startup_id}_{date.today().isoformat()}.md",
            mime="text/markdown",
            use_container_width=True,
            key="vrm_dl_report",
        )
    else:
        st.markdown(
            '<div style="font-size:12px; color:#4a5568; padding:16px 0; text-align:center;">'
            'Sélectionnez une startup et déclenchez le rapport.</div>',
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────
# VRM — Component 4 : Chat Q&A (Groq LLM)
# ─────────────────────────────────────────────

def render_chat_qa(portfolio):
    """Interface Chat en langage naturel sur le portefeuille — Groq Llama 3.3 70B."""
    import os

    st.markdown('<div class="section-title">💬 Chat Q&A — Interrogez le Portefeuille</div>',
                unsafe_allow_html=True)

    if "vrm_chat" not in st.session_state:
        st.session_state.vrm_chat = []

    def call_groq(user_msg: str) -> str:
        api_key = os.environ.get("GROQ_API_KEY", "")
        if not api_key:
            return "❌ GROQ_API_KEY non configurée — ajoutez-la dans votre fichier .env"
        try:
            from groq import Groq
            client  = Groq(api_key=api_key)
            context = _build_portfolio_context(portfolio)
            sys_msg = (
                "Tu es un analyste Private Equity senior chez CA-CIB. "
                "Tu as accès en temps réel aux données du portefeuille Venture & Risk Monitor.\n\n"
                f"DONNÉES PORTEFEUILLE:\n{context}\n\n"
                "Réponds en français, de façon concise et orientée décision. "
                "Utilise des chiffres précis quand disponibles. Maximum 250 mots."
            )
            messages = [{"role": "system", "content": sys_msg}]
            messages += st.session_state.vrm_chat
            messages += [{"role": "user", "content": user_msg}]
            resp = client.chat.completions.create(
                model="llama-3.3-70b-versatile", messages=messages, max_tokens=350,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            if "429" in str(e):
                return "⏳ Rate limit Groq atteint — réessayez dans quelques secondes."
            return f"❌ Erreur Groq: {e}"

    # Quick-question buttons
    quick_qs = [
        "Quelle startup a le plus gros risque de défaut de cash ?",
        "Quelles startups battent leurs objectifs contractuels ?",
        "Propose 3 actions prioritaires pour le comité investissement.",
        "Compare MedTrace et LogiChain sur leurs trajectoires de croissance.",
    ]
    st.markdown(
        '<div style="font-size:11px; color:#4a5568; margin-bottom:6px;">'
        'Questions suggérées :</div>',
        unsafe_allow_html=True,
    )
    qcols = st.columns(2)
    for i, q in enumerate(quick_qs):
        with qcols[i % 2]:
            if st.button(q, key=f"vrm_qq_{i}", use_container_width=True):
                with st.spinner("Analyse en cours..."):
                    resp = call_groq(q)
                st.session_state.vrm_chat.append({"role": "user",      "content": q})
                st.session_state.vrm_chat.append({"role": "assistant", "content": resp})
                st.rerun()

    # Chat history
    for msg in st.session_state.vrm_chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Free input
    user_input = st.chat_input("Interrogez le portefeuille en langage naturel...")
    if user_input:
        st.session_state.vrm_chat.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)
        with st.chat_message("assistant"):
            with st.spinner("Analyse..."):
                resp = call_groq(user_input)
            st.markdown(resp)
        st.session_state.vrm_chat.append({"role": "assistant", "content": resp})

    if st.session_state.vrm_chat:
        if st.button("🗑️ Effacer la conversation", key="vrm_clear"):
            st.session_state.vrm_chat = []
            st.rerun()


# ─────────────────────────────────────────────
# VRM — Main Tab Renderer
# ─────────────────────────────────────────────

def render_venture_monitor_tab(portfolio):
    """Rendu complet de l'onglet Venture & Risk Monitor."""
    # ── Header ──────────────────────────────────────────────
    st.markdown("""
    <div style="background:linear-gradient(135deg,#0d1117,#141824,#0d1f2d);
                border:1px solid #1e3050; border-radius:12px; padding:16px 22px; margin-bottom:20px;">
        <div style="font-size:14px; font-weight:800; color:#64b5f6; letter-spacing:2px;">
            🚀 VENTURE &amp; RISK MONITOR — CA-CIB
        </div>
        <div style="font-size:12px; color:#8892b0; margin-top:4px;">
            Live KPI monitoring · Isolation Forest anomaly detection ·
            AI Forecast vs Contractual Targets · Groq-powered Q&amp;A
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── KPI strip ─────────────────────────────────────────────
    moic = portfolio.total_valuation_eur / portfolio.total_invested_eur if portfolio.total_invested_eur else 0

    # Worst runway startup
    worst    = min(portfolio.startups, key=lambda s: s.runway_months) if portfolio.startups else None
    worst_rc = "#ff4444" if worst and worst.runway_months < 3 else \
               "#ffa500" if worst and worst.runway_months < 6 else "#64ffda"

    # Total MRR
    total_mrr = sum((s.arr_eur or s.revenue_eur) / 12 for s in portfolio.startups)

    # Avg Burn Multiple
    from agents.startup_reporter.agent import StartupReporterAgent
    _rep = StartupReporterAgent()
    burn_mults = [
        bm for s in portfolio.startups
        if (bm := _rep._compute_burn_multiple(s, _rep._compute_mrr(s))) is not None
    ]
    avg_bm = round(sum(burn_mults) / len(burn_mults), 2) if burn_mults else None

    import calendar
    now = datetime.now()
    last_day = calendar.monthrange(now.year, now.month)[1]
    days_to_ic = ((7 - now.weekday()) % 7) or 7

    kpi_data = [
        ("MRR Total",           f"{total_mrr/1e3:.0f} k€",
         "Mensuel · Portefeuille", "#64b5f6"),
        ("Burn Multiple Moy.",  f"{avg_bm:.2f}x" if avg_bm else "N/A",
         "< 1.5x = efficient", "#64ffda" if avg_bm and avg_bm < 1.5 else "#ffa500"),
        ("Runway le Plus Court",
         f"{worst.runway_months:.1f} m" if worst else "—",
         worst.name if worst else "—", worst_rc),
        ("Anomalies ML",        str(len(portfolio.anomalies)),
         f"{portfolio.critical_count} critiques", "#ff4444" if portfolio.critical_count else "#64ffda"),
        ("Prochain IC",         f"{days_to_ic}j",
         "Comité d'Investissement", "#ffa500" if days_to_ic <= 3 else "#64ffda"),
    ]

    cols = st.columns(5)
    for col, (lbl, val, sub, col_hex) in zip(cols, kpi_data):
        with col:
            st.markdown(f"""
            <div class="vrm-kpi">
                <div class="vrm-kpi-lbl">{lbl}</div>
                <div class="vrm-kpi-val" style="color:{col_hex};">{val}</div>
                <div class="vrm-kpi-sub">{sub}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Row A : Future Turnover + Reporter ───────────────────
    col_chart, col_reporter = st.columns([3, 2], gap="large")
    with col_chart:
        st.markdown('<div class="section-title">📈 Future Turnover — AI Forecast vs Objectifs Contractuels</div>',
                    unsafe_allow_html=True)
        render_mrr_forecast_chart(portfolio)
    with col_reporter:
        render_startup_reporter_widget(portfolio)

    st.markdown("---")

    # ── Row B : Compliance alerts ─────────────────────────────
    render_compliance_alerts(portfolio)

    st.markdown("---")

    # ── Row C : Chat Q&A ─────────────────────────────────────
    render_chat_qa(portfolio)


def render_runway_card(startup_name: str, runway: float, cash: float, burn: float):
    """Carte KPI 'Time to Default' — rouge si runway < 6 mois."""
    if runway < 3.0:
        color, bg, label = "#ff4444", "rgba(255,68,68,0.1)", "🔴 CRITIQUE"
    elif runway < 6.0:
        color, bg, label = "#ffa500", "rgba(255,165,0,0.1)", "🟠 ALERTE"
    elif runway < 9.0:
        color, bg, label = "#ffd700", "rgba(255,215,0,0.07)", "🟡 ATTENTION"
    else:
        color, bg, label = "#64ffda", "rgba(100,255,218,0.07)", "🟢 OK"

    st.markdown(f"""
    <div style="background:{bg}; border:1px solid {color}; border-radius:10px;
                padding:14px 16px; margin-bottom:8px;">
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
                <div style="font-size:13px; font-weight:700; color:#e6f1ff;">{startup_name}</div>
                <div style="font-size:11px; color:#8892b0; margin-top:2px;">
                    Cash: {cash/1e3:.0f}k€ · Burn: {burn/1e3:.0f}k€/mois
                </div>
            </div>
            <div style="text-align:right;">
                <div style="font-size:26px; font-weight:800; color:{color};">{runway:.1f}m</div>
                <div style="font-size:10px; color:{color}; font-weight:700;">{label}</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def render_turnover_chart(forecasts: list, selected_startup: str) -> go.Figure:
    """Graphique CA Réel vs Projeté pour une startup."""
    fc = next((f for f in forecasts if f.startup_name == selected_startup), None)
    if fc is None:
        return go.Figure()

    act_x  = [a[0] for a in fc.actuals]
    act_y  = [a[1] / 1000 for a in fc.actuals]   # k€
    proj_x = [p[0] for p in fc.projected]
    proj_y = [p[1] / 1000 for p in fc.projected]
    lb_y   = [p[1] / 1000 for p in fc.lower_bound]
    ub_y   = [p[1] / 1000 for p in fc.upper_bound]

    fig = go.Figure()

    # Bande de confiance
    fig.add_trace(go.Scatter(
        x=proj_x + proj_x[::-1], y=ub_y + lb_y[::-1],
        fill="toself", fillcolor="rgba(100,255,218,0.07)",
        line=dict(color="rgba(0,0,0,0)"), name="IC 90%", hoverinfo="skip",
    ))
    # Historique
    fig.add_trace(go.Scatter(
        x=act_x, y=act_y, mode="lines+markers", name="CA Réel",
        line=dict(color="#64b5f6", width=2.5),
        marker=dict(size=6, color="#64b5f6"),
    ))
    # Projection
    fig.add_trace(go.Scatter(
        x=proj_x, y=proj_y, mode="lines+markers", name="CA Projeté",
        line=dict(color="#64ffda", width=2.5, dash="dash"),
        marker=dict(size=7, color="#64ffda", symbol="diamond"),
    ))

    # Ligne de séparation
    if act_x:
        fig.add_vline(x=act_x[-1], line_dash="dot", line_color="#3d4f6e", line_width=1.5)
        fig.add_annotation(
            x=act_x[-1], y=1.04, yref="paper",
            text="↑ Aujourd'hui", showarrow=False,
            font=dict(color="#8892b0", size=10), xanchor="left",
        )

    fig.update_layout(
        paper_bgcolor="#1e2130", plot_bgcolor="#1e2130",
        font=dict(color="#8892b0", family="Inter, sans-serif"),
        yaxis_title="CA (k€/mois)", xaxis_title="",
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(gridcolor="#1a2030", zeroline=False, tickangle=-30),
        yaxis=dict(gridcolor="#1a2030", zeroline=False),
        margin=dict(l=10, r=10, t=40, b=10), height=340,
        hovermode="x unified",
    )
    return fig


def render_portfolio_tab(portfolio):
    """Rendu complet de l'onglet Portefeuille Non-Coté."""
    moic = (portfolio.total_valuation_eur / portfolio.total_invested_eur
            if portfolio.total_invested_eur else 0)

    # ── KPIs portefeuille ────────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Startups suivies", str(len(portfolio.startups)),
                        "Portefeuille actif", neutral=True)
    with c2:
        render_kpi_card("Capital investi", f"{portfolio.total_invested_eur/1e6:.1f}M€",
                        "Engagement total", neutral=True)
    with c3:
        render_kpi_card("MOIC Portefeuille", f"{moic:.2f}x",
                        f"Val. {portfolio.total_valuation_eur/1e6:.1f}M€",
                        positive=(moic >= 1.5))
    with c4:
        n_crit = portfolio.critical_count
        render_kpi_card("Anomalies critiques", str(n_crit),
                        f"Runway moy. {portfolio.avg_runway_months:.1f} mois",
                        positive=(n_crit == 0))

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Runway cards + Tableau KPIs ──────────────────────────
    col_runway, col_kpi = st.columns([1, 2], gap="large")

    with col_runway:
        st.markdown('<div class="section-title">⏱ Time to Default (Runway)</div>',
                    unsafe_allow_html=True)
        # Trier par runway croissant
        sorted_startups = sorted(portfolio.startups, key=lambda s: s.runway_months)
        for s in sorted_startups:
            render_runway_card(s.name, s.runway_months, s.cash_eur, s.burn_rate_eur)

    with col_kpi:
        st.markdown('<div class="section-title">KPIs Startups</div>', unsafe_allow_html=True)
        critical_ids = {a.startup_id for a in portfolio.anomalies
                        if a.severity in ("CRITICAL", "HIGH")}
        rows = []
        for s in portfolio.startups:
            status = "🔴 CRIT" if (s.startup_id in critical_ids and s.runway_months < 3) \
                else "🟠 ALERTE" if s.startup_id in critical_ids \
                else "🟡 ATTN" if s.runway_months < 9 \
                else "🟢 OK"
            rows.append({
                "Startup": s.name,
                "Secteur": s.sector,
                "CA (k€)": f"{s.revenue_eur/1e3:.0f}",
                "Croissance": f"{s.revenue_growth_pct:+.0f}%",
                "Burn (k€/m)": f"{s.burn_rate_eur/1e3:.0f}",
                "Runway": f"{s.runway_months:.1f} m",
                "MOIC": f"{s.valuation_eur/s.investment_eur:.2f}x",
                "Statut": status,
            })
        df_kpi = pd.DataFrame(rows)

        def style_statut_kpi(val):
            if "CRIT"  in str(val): return "color:#ff4444; font-weight:700"
            if "ALERTE" in str(val): return "color:#ffa500; font-weight:700"
            if "ATTN"  in str(val): return "color:#ffd700"
            return "color:#64ffda; font-weight:700"

        styled_kpi = df_kpi.style.map(style_statut_kpi, subset=["Statut"])
        st.dataframe(styled_kpi, use_container_width=True,hide_index=True, height=260)

    st.markdown("---")

    # ── Forecast Chart + Anomalies ────────────────────────────
    col_chart, col_anomalies = st.columns([3, 2], gap="large")

    with col_chart:
        st.markdown('<div class="section-title">Projection CA — Réel vs Projeté</div>',
                    unsafe_allow_html=True)
        if portfolio.forecasts:
            startup_names = [f.startup_name for f in portfolio.forecasts]
            selected = st.selectbox("Startup", startup_names,
                                    key="portfolio_startup_select",
                                    label_visibility="collapsed")
            fig = render_turnover_chart(portfolio.forecasts, selected)
            st.plotly_chart(fig, use_container_width=True,config={"displayModeBar": False})
        else:
            st.info("Aucune projection disponible.")

    with col_anomalies:
        st.markdown('<div class="section-title">Anomalies détectées (Isolation Forest)</div>',
                    unsafe_allow_html=True)
        if portfolio.anomalies:
            for a in sorted(portfolio.anomalies, key=lambda x: x.severity, reverse=True):
                icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}.get(a.severity, "⚪")
                bg   = {"CRITICAL": "rgba(255,68,68,0.08)", "HIGH": "rgba(255,165,0,0.08)",
                        "MEDIUM": "rgba(255,215,0,0.05)"}.get(a.severity, "rgba(100,255,218,0.04)")
                border = {"CRITICAL": "#ff4444", "HIGH": "#ffa500",
                          "MEDIUM": "#ffd700"}.get(a.severity, "#64ffda")
                st.markdown(f"""
                <div style="background:{bg}; border-left:3px solid {border};
                            border-radius:6px; padding:10px 12px; margin-bottom:8px;">
                    <div style="font-size:12px; font-weight:700; color:#e6f1ff;">
                        {icon} {a.startup_name} — {a.kpi_name}
                    </div>
                    <div style="font-size:11px; color:#8892b0; margin-top:3px; line-height:1.4;">
                        {a.description}
                    </div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.success("✅ Aucune anomalie détectée sur ce run.")

    st.markdown("---")

    # ── Bouton Rapport SteerCo ─────────────────────────────
    st.markdown('<div class="section-title">📋 Rapport SteerCo</div>', unsafe_allow_html=True)

    col_btn, col_info = st.columns([2, 3])
    with col_btn:
        generate = st.button("🤖 Générer Rapport SteerCo (Groq LLM)",
                             type="primary", use_container_width=True,
                             key="btn_steerco")
    with col_info:
        st.markdown("""
        <div style="font-size:12px; color:#8892b0; padding-top:8px;">
            Génère un rapport exécutif complet (synthèse, alertes, projections,
            recommandations) via <b>Groq Llama 3.3 70B</b>. Nécessite GROQ_API_KEY.
        </div>
        """, unsafe_allow_html=True)

    if generate:
        import os
        groq_key = os.environ.get("GROQ_API_KEY", "")
        if not groq_key:
            st.error("❌ GROQ_API_KEY non définie — configurez-la dans votre fichier .env")
        else:
            with st.spinner("Génération du rapport SteerCo en cours (Groq LLM)..."):
                from agents.portfolio.steerco_report import SteerCoReportWriter
                writer = SteerCoReportWriter(api_key=groq_key)
                markdown = writer.generate(portfolio)

            st.success("✅ Rapport SteerCo généré avec succès !")
            st.markdown("---")
            with st.expander("📄 Voir le rapport complet", expanded=True):
                st.markdown(markdown)

            st.download_button(
                label="⬇️  Télécharger le rapport (.md)",
                data=markdown,
                file_name=f"steerco_{portfolio.as_of_date.strftime('%Y%m%d')}.md",
                mime="text/markdown",
            )

    # ── Alerte critique globale ─────────────────────────────
    if portfolio.critical_count > 0:
        critical_names = [a.startup_name for a in portfolio.anomalies
                          if a.severity == "CRITICAL"]
        st.markdown(f"""
        <div style="background:rgba(255,68,68,0.08); border:1px solid #ff4444;
                    border-radius:10px; padding:16px 20px; margin-top:16px;">
            <div style="font-size:14px; font-weight:700; color:#ff4444; margin-bottom:6px;">
                🚨 {portfolio.critical_count} situation(s) critique(s) — Action immédiate requise
            </div>
            <div style="font-size:12px; color:#a8b2d8;">
                Startups concernées : <b>{', '.join(critical_names)}</b>.
                Runway insuffisant pour assurer la continuité opérationnelle sans financement additionnel.
                Convoquer un comité de crise ou déclencher la procédure de bridge loan.
            </div>
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Reconciliation Data & Components
# ─────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_recon_data(trade_date: date) -> dict:
    """
    Lance le pipeline de réconciliation et retourne les résultats.
    En prod : remplacer par lecture DB des résultats pré-calculés.
    """
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from contracts.schemas      import RunContext
    from agents.front_scanner.agent import FrontScannerAgent
    from agents.back_auditor.agent  import BackAuditorAgent
    from agents.mediator.agent      import MediatorAgent
    import uuid

    ctx = RunContext(
        run_id       = f"{trade_date.isoformat()}_RECON_{uuid.uuid4().hex[:6]}",
        run_date     = trade_date,
        perimeter    = "RECON_DAILY",
        sources      = ["fo_tickets", "bo_settlements"],
        triggered_by = "dashboard",
        dry_run      = True,
    )
    fo  = FrontScannerAgent(n_trades=50).run(ctx)
    bo  = BackAuditorAgent().run(ctx, fo)
    out = MediatorAgent().run(ctx, fo, bo)
    return {"ctx": ctx, "fo": fo, "bo": bo, "recon": out}


def render_mismatch_gauge(match_rate: float):
    import plotly.graph_objects as go
    color = "#64ffda" if match_rate >= 95 else "#ffa500" if match_rate >= 85 else "#ff4444"
    fig = go.Figure(go.Indicator(
        mode  = "gauge+number",
        value = match_rate,
        number= {"suffix": "%", "font": {"color": "#e6f1ff", "size": 36}},
        gauge = {
            "axis":       {"range": [0, 100], "tickcolor": "#8892b0"},
            "bar":        {"color": color},
            "bgcolor":    "#1e2130",
            "bordercolor":"#2d3561",
            "steps": [
                {"range": [0,  85], "color": "rgba(255,68,68,0.1)"},
                {"range": [85, 95], "color": "rgba(255,165,0,0.1)"},
                {"range": [95,100], "color": "rgba(100,255,218,0.1)"},
            ],
            "threshold": {"line": {"color": "#64ffda", "width": 2}, "value": 95},
        },
    ))
    fig.update_layout(
        paper_bgcolor="#1e2130", font=dict(color="#8892b0"),
        margin=dict(l=20, r=20, t=30, b=10), height=200,
    )
    return fig


def render_mismatch_table(mismatches: list) -> pd.DataFrame:
    rows = []
    for m in mismatches:
        sev_icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "⚪"}.get(m.severity, "⚪")
        type_label = {
            "PRICE": "Ecart Prix", "QUANTITY": "Ecart Quantité",
            "MISSING_BO": "Absent BO", "MISSING_FO": "Orphelin BO",
            "VALUE_DATE": "Date Valeur",
        }.get(m.mismatch_type, m.mismatch_type)
        rows.append({
            "Sév.":       f"{sev_icon} {m.severity}",
            "Type":       type_label,
            "Trade ID":   m.trade_id,
            "Instrument": m.instrument,
            "Desk":       m.desk,
            "Δ Valeur":   f"{m.delta:+.4f}" if m.delta else "—",
            "Δ %":        f"{m.delta_pct:+.2f}{'bps' if m.mismatch_type == 'PRICE' else '%'}" if m.delta_pct else "—",
            "Description":m.description,
        })
    return pd.DataFrame(rows) if rows else pd.DataFrame()


# ─────────────────────────────────────────────
# Fraude — Load & Render
# ─────────────────────────────────────────────

@st.cache_data(ttl=120)
def load_fraud_data(run_date: date):
    """Lance le CumCumDetectorAgent + ModelDriftMonitor."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from agents.fraud.cumcum_detector import CumCumDetectorAgent
    from audit.drift_monitor          import ModelDriftMonitor
    fraud  = CumCumDetectorAgent().run(run_date, run_id=f"fraud_{run_date.isoformat()}")
    drift  = ModelDriftMonitor().run(run_id=f"drift_{run_date.isoformat()}")
    return {"fraud": fraud, "drift": drift}


def render_fraud_tab(data: dict) -> None:
    """Onglet Fraude & Compliance — CumCum, Rogue Trading, Model Drift."""
    fraud = data["fraud"]
    drift = data["drift"]

    # ── Bannière alerte ──────────────────────────────────────
    if fraud.status == "HIGH_RISK":
        st.markdown(f"""
        <div style="background:rgba(255,68,68,0.12); border:2px solid #ff4444;
                    border-radius:10px; padding:14px 20px; margin-bottom:16px;">
            <div style="font-size:14px; font-weight:800; color:#ff4444;">
                🚨 HIGH RISK — {fraud.critical_count} pattern(s) CumCum CRITIQUE(S) détecté(s)
            </div>
            <div style="font-size:12px; color:#a8b2d8; margin-top:4px;">
                Retenue à la source potentiellement évitée : <b style="color:#ff4444;">
                {fraud.total_tax_risk_eur:,.0f}€</b>.
                Reporting DAC6 Hallmark E3 requis. Escalade MLRO immédiate.
            </div>
        </div>
        """, unsafe_allow_html=True)
    elif fraud.status == "SUSPICIOUS":
        st.warning(f"⚠️ {len(fraud.cumcum_patterns)} pattern(s) suspect(s) — Investigation Compliance requise")

    # ── KPI strip ────────────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Trades Scannés", str(fraud.total_trades_scanned),
                        f"{fraud.fr_equity_trades} actions FR", neutral=True)
    with c2:
        render_kpi_card("Patterns CumCum", str(len(fraud.cumcum_patterns)),
                        f"{fraud.critical_count} critiques",
                        positive=(len(fraud.cumcum_patterns) == 0))
    with c3:
        risk_m = fraud.total_tax_risk_eur / 1e6
        render_kpi_card("Risque Fiscal", f"{risk_m:.1f}M€",
                        "Retenue à source évitée",
                        positive=(fraud.total_tax_risk_eur == 0))
    with c4:
        render_kpi_card("DAC6 À Reporter", str(fraud.dac6_patterns_count),
                        "Hallmark E3",
                        positive=(fraud.dac6_patterns_count == 0))
    with c5:
        render_kpi_card("Rogue Trading", str(len(fraud.rogue_trading_alerts)),
                        "Outliers IF",
                        positive=(len(fraud.rogue_trading_alerts) == 0))

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Section CumCum ───────────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-title">🎯 Patterns CumCum / Arbitrage de Dividendes</div>',
                unsafe_allow_html=True)

    if not fraud.cumcum_patterns:
        st.markdown("""
        <div style="background:rgba(100,255,218,0.04); border:1px solid rgba(100,255,218,.2);
                    border-radius:8px; padding:12px 16px; font-size:12px; color:#64ffda;">
            ✅ Aucun pattern CumCum détecté sur la période analysée.
        </div>
        """, unsafe_allow_html=True)
    else:
        # Tableau synthèse
        rows = []
        for p in fraud.cumcum_patterns:
            sev = str(p.severity).replace("Severity.", "")
            rows.append({
                "ID":           p.pattern_id,
                "Instrument":   p.instrument_name,
                "ISIN":         p.isin,
                "Contrepartie": p.counterparty,
                "Pays":         p.counterparty_country,
                "Notionnel":    f"{p.notional_eur/1e6:.1f}M€",
                "Vol. Z-Score": f"{p.volume_zscore:.1f}σ",
                "J/ExDiv":      p.days_to_ex_div,
                "A/R":          "✅" if p.is_round_trip else "—",
                "Retenue évitée": f"{p.dividend_avoided_eur:,.0f}€",
                "DAC6":         "🔴 REQUIS" if p.dac6_reportable else "—",
                "Sévérité":     sev,
                "Score":        f"{p.risk_score:.2f}",
            })
        df_cc = pd.DataFrame(rows)

        def _style_cc(val):
            v = str(val)
            if "CRITICAL" in v: return "color:#ff4444; font-weight:800"
            if "HIGH"     in v: return "color:#ffa500; font-weight:700"
            if "MEDIUM"   in v: return "color:#ffd700"
            if "REQUIS"   in v: return "color:#ff4444; font-weight:700"
            return ""

        styled_cc = df_cc.style.map(_style_cc, subset=["Sévérité", "DAC6"])
        st.dataframe(styled_cc, use_container_width=True,hide_index=True)

        # Détails par pattern (expanders)
        for p in fraud.cumcum_patterns:
            sev     = str(p.severity).replace("Severity.", "")
            sev_col = "#ff4444" if "CRITICAL" in sev else "#ffa500" if "HIGH" in sev else "#ffd700"
            with st.expander(
                f"[{sev}] {p.instrument_name} · {p.counterparty} "
                f"({p.counterparty_country}) · Risque: {p.dividend_avoided_eur:,.0f}€"
            ):
                st.markdown(f"""
                <div style="font-size:12px; color:#a8b2d8; line-height:1.7;
                            background:rgba(255,68,68,0.04); border-radius:6px; padding:10px;">
                    {p.description}
                </div>
                """, unsafe_allow_html=True)

                d1, d2, d3 = st.columns(3)
                with d1:
                    st.markdown(f"**Trades impliqués:** `{'`, `'.join(p.trade_ids)}`")
                    st.markdown(f"**Ex-dividende:** {p.ex_div_date}")
                    st.markdown(f"**Jours avant ex-div:** {p.days_to_ex_div}")
                with d2:
                    st.markdown(f"**Notionnel:** {p.notional_eur:,.0f}€")
                    st.markdown(f"**Volume Z-Score:** {p.volume_zscore:.2f}σ")
                    st.markdown(f"**Aller-retour:** {'✅ Confirmé' if p.is_round_trip else '—'}")
                with d3:
                    st.markdown(f"**Retenue évitée:** {p.dividend_avoided_eur:,.0f}€")
                    st.markdown(f"**Taux retenue:** {p.withholding_rate:.0%} (art. 119bis CGI)")
                    st.markdown(f"**Score risque:** {p.risk_score:.3f}")

                if p.dac6_reportable:
                    st.error(
                        "⚠️ **DAC6 REQUIS** — Hallmark E3 (Directive 2018/822/UE). "
                        "Délai de déclaration : **30 jours**. "
                        "Contacter le département Fiscal & Compliance."
                    )

    # ── Section Rogue Trading ────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-title">🤖 Rogue Trading — Isolation Forest</div>',
                unsafe_allow_html=True)

    if not fraud.rogue_trading_alerts:
        st.markdown("""
        <div style="background:rgba(100,255,218,0.04); border:1px solid rgba(100,255,218,.2);
                    border-radius:8px; padding:12px 16px; font-size:12px; color:#64ffda;">
            ✅ Aucun trade atypique détecté par Isolation Forest.
        </div>
        """, unsafe_allow_html=True)
    else:
        rt_rows = []
        for a in fraud.rogue_trading_alerts:
            sev = str(a.severity).replace("Severity.", "")
            rt_rows.append({
                "Trade ID":    a.trade_ids[0] if a.trade_ids else "?",
                "Instrument":  a.instrument or "N/A",
                "Desk":        a.desk or "N/A",
                "Contrepartie": a.counterparty or "N/A",
                "Notionnel":   f"{a.notional_eur:,.0f}€" if a.notional_eur else "—",
                "Score IF":    f"{a.anomaly_score:.4f}" if a.anomaly_score else "—",
                "Sévérité":    sev,
                "Escalade":    "🔴 OUI" if a.escalation_required else "NON",
            })
        df_rt = pd.DataFrame(rt_rows)

        def _style_rt(val):
            if "CRITICAL" in str(val): return "color:#ff4444; font-weight:800"
            if "HIGH"     in str(val): return "color:#ffa500; font-weight:700"
            if "🔴"       in str(val): return "color:#ff4444; font-weight:700"
            return ""

        st.dataframe(
            df_rt.style.map(_style_rt, subset=["Sévérité", "Escalade"]),
            use_container_width=True,hide_index=True,
        )

    # ── Section Model Drift ──────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-title">📈 Model Drift Monitor</div>',
                unsafe_allow_html=True)

    if drift.retrain_needed:
        st.error(f"🔄 Re-entraînement requis : {', '.join(drift.retrain_needed)}")

    drift_rows = []
    for m in drift.metrics:
        icon = "🔴" if m.severity == "critical" else "🟡" if m.severity == "warning" else "🟢"
        drift_rows.append({
            "Série":      m.series,
            "Métrique":   m.metric_name,
            "Baseline":   f"{m.baseline_value:.4f}",
            "Courant":    f"{m.current_value:.4f}",
            "Drift":      f"{m.drift_pct:+.2%}",
            "Seuil":      f"{m.threshold:.4f}",
            "Statut":     f"{icon} {m.severity.upper()}",
        })

    if drift_rows:
        df_drift = pd.DataFrame(drift_rows)

        def _style_drift(val):
            if "🔴" in str(val) or "CRITICAL" in str(val): return "color:#ff4444; font-weight:700"
            if "🟡" in str(val) or "WARNING"  in str(val): return "color:#ffa500; font-weight:600"
            if "🟢" in str(val) or "OK"       in str(val): return "color:#64ffda"
            return ""

        st.dataframe(
            df_drift.style.map(_style_drift, subset=["Statut"]),
            use_container_width=True,hide_index=True,
        )

    # ── Tableau KPI Fraude ───────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-title">📋 Tableau de Synthèse — KPI Fraude & Compliance</div>',
                unsafe_allow_html=True)
    fraud_kpi_rows = [
        {"Indicateur": "Trades scannés",        "Valeur": str(fraud.total_trades_scanned), "Référentiel": "Flux FO Murex",        "Statut": "✅ OK"},
        {"Indicateur": "Actions FR analysées",  "Valeur": str(fraud.fr_equity_trades),     "Référentiel": "ISIN FR* (CAC40)",     "Statut": "✅ OK"},
        {"Indicateur": "Patterns CumCum",       "Valeur": str(len(fraud.cumcum_patterns)), "Référentiel": "Art. 119bis CGI",      "Statut": "🔴 ALERTE" if fraud.cumcum_patterns else "✅ OK"},
        {"Indicateur": "Risque fiscal total",   "Valeur": f"{fraud.total_tax_risk_eur:,.0f}€", "Référentiel": "Retenue src évitée", "Statut": "🔴 ALERTE" if fraud.total_tax_risk_eur > 0 else "✅ OK"},
        {"Indicateur": "Patterns DAC6",         "Valeur": str(fraud.dac6_patterns_count),  "Référentiel": "Directive 2018/822/UE","Statut": "🔴 REQUIS" if fraud.dac6_patterns_count > 0 else "✅ OK"},
        {"Indicateur": "Rogue Trading (IF)",    "Valeur": str(len(fraud.rogue_trading_alerts)), "Référentiel": "MAR Art. 12",    "Statut": "⚠️ WARN" if fraud.rogue_trading_alerts else "✅ OK"},
        {"Indicateur": "Modèles en drift",      "Valeur": str(len(drift.retrain_needed)),  "Référentiel": "PSI / MAPE / KS",     "Statut": "⚠️ WARN" if drift.retrain_needed else "✅ OK"},
    ]
    render_kpi_table(fraud_kpi_rows)


# ─────────────────────────────────────────────
# Intégrité — Source Status Monitor
# ─────────────────────────────────────────────

def render_source_status(integrity: object):
    """Indicateurs de statut par source + alerte Sync Gap."""
    st.markdown('<div class="section-title">🔌 Intégrité des Données — Statut des Sources</div>',
                unsafe_allow_html=True)

    cols = st.columns(len(integrity.sources))
    status_cfg = {
        "SYNCED": ("#64ffda", "rgba(100,255,218,0.06)", "✅ SYNCED"),
        "STALE":  ("#ffa500", "rgba(255,165,0,0.08)",   "⚠️ STALE"),
        "ERROR":  ("#ff4444", "rgba(255,68,68,0.08)",   "🔴 ERROR"),
    }
    for col, src in zip(cols, integrity.sources):
        col_hex, bg, label = status_cfg.get(src.status, ("#8892b0", "#1e2130", src.status))
        lag_str = f"{src.lag_minutes}min" if src.lag_minutes < 60 else f"{src.lag_minutes//60}h{src.lag_minutes%60:02d}"
        with col:
            st.markdown(f"""
            <div style="background:{bg}; border:1px solid {col_hex}55;
                        border-radius:10px; padding:14px 16px; text-align:center;">
                <div style="font-size:18px; margin-bottom:4px;">{src.icon}</div>
                <div style="font-size:12px; font-weight:700; color:#e6f1ff;">{src.display_name}</div>
                <div style="font-size:11px; font-weight:700; color:{col_hex}; margin:4px 0;">{label}</div>
                <div style="font-size:10px; color:#8892b0;">Lag : {lag_str}</div>
                <div style="font-size:10px; color:#4a5568;">{src.records_count} enregistrements</div>
            </div>
            """, unsafe_allow_html=True)

    if integrity.has_sync_gap:
        sev_col = "#ff4444" if integrity.gap_severity == "critical" else "#ffa500"
        st.markdown(f"""
        <div style="background:rgba(255,165,0,0.06); border:1px solid {sev_col};
                    border-radius:8px; padding:12px 18px; margin-top:12px;
                    display:flex; align-items:center; gap:12px;">
            <span style="font-size:20px;">⚡</span>
            <div>
                <div style="font-size:12px; font-weight:700; color:{sev_col};">SYNC GAP DETECTED</div>
                <div style="font-size:11px; color:#8892b0; margin-top:2px;">{integrity.gap_description}</div>
            </div>
            <div style="margin-left:auto; text-align:right;">
                <div style="font-size:10px; color:#4a5568;">Match rate actuel</div>
                <div style="font-size:16px; font-weight:800; color:{sev_col};">{integrity.match_rate_before:.1f}%</div>
                <div style="font-size:10px; color:#64ffda;">→ {integrity.match_rate_after:.1f}% après sync</div>
            </div>
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Intégrité — Proactive Sync Agent
# ─────────────────────────────────────────────

def render_proactive_sync(integrity: object):
    """Panneau de synchronisation proactive avec boutons d'action."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from audit.sync_log import log_sync, log_escalation, log_rejection

    auto_actions = [a for a in integrity.proposed_actions if a.auto_resolve]
    esc_actions  = [a for a in integrity.proposed_actions if not a.auto_resolve]

    st.markdown('<div class="section-title">🤖 Agent de Synchronisation Proactive</div>',
                unsafe_allow_html=True)

    if not integrity.proposed_actions:
        st.markdown("""
        <div style="background:rgba(100,255,218,0.04); border:1px solid rgba(100,255,218,.2);
                    border-radius:8px; padding:12px; font-size:12px; color:#64ffda;">
            ✅ Aucune action de synchronisation requise — toutes les sources sont cohérentes.
        </div>
        """, unsafe_allow_html=True)
        return

    # Auto-resolvable actions
    if auto_actions:
        st.markdown(
            f'<div style="font-size:11px; color:#64ffda; font-weight:700; margin-bottom:8px;">'
            f'⚡ {len(auto_actions)} action(s) auto-résolvable(s) — '
            f'gain estimé +{sum(a.impact_on_rate for a in auto_actions):.1f}% match rate</div>',
            unsafe_allow_html=True,
        )
        for a in auto_actions:
            src_icon = {"affinity_crm": "🔵", "notion": "⬛", "back_office": "🏦"}.get(a.source_from, "📦")
            dst_icon = {"affinity_crm": "🔵", "notion": "⬛", "back_office": "🏦"}.get(a.source_to, "📦")
            st.markdown(f"""
            <div style="background:rgba(100,255,218,0.04); border:1px solid #64ffda33;
                        border-radius:8px; padding:12px 16px; margin-bottom:8px;">
                <div style="font-size:12px; font-weight:700; color:#64ffda;">
                    {src_icon} {a.source_from.replace('_',' ').title()}
                    &nbsp;→&nbsp;
                    {dst_icon} {a.source_to.replace('_',' ').title()}
                    &nbsp;·&nbsp;
                    <span style="color:#8892b0; font-weight:400;">{a.trade_id}</span>
                </div>
                <div style="font-size:11px; color:#8892b0; margin:5px 0 8px 0; line-height:1.4;">
                    {a.description}
                </div>
            </div>
            """, unsafe_allow_html=True)

            kb1, kb2, kb3 = st.columns([2, 2, 3])
            with kb1:
                if st.button(f"⚡ Synchroniser", key=f"sync_{a.trade_id}",
                             type="primary", use_container_width=True):
                    log_sync(a.trade_id, a.source_from, a.source_to, a.description,
                             impact_pct=a.impact_on_rate)
                    st.success(f"✅ Synchronisation exécutée — {a.trade_id} → Broadridge mis à jour")
                    st.session_state.setdefault("sync_log_refresh", 0)
                    st.session_state["sync_log_refresh"] += 1
            with kb2:
                if st.button(f"📤 Escalader", key=f"esc_{a.trade_id}", use_container_width=True):
                    log_escalation(a.trade_id, a.description)
                    st.warning(f"📤 Escalade enregistrée — {a.trade_id} → Superviseur Middle-Office")
            with kb3:
                st.markdown(
                    f'<div style="font-size:10px; color:#4a5568; padding-top:8px;">'
                    f'Impact estimé : <b style="color:#64ffda">+{a.impact_on_rate:.2f}%</b> match rate</div>',
                    unsafe_allow_html=True,
                )

    # Escalation-only actions
    if esc_actions:
        st.markdown(
            f'<div style="font-size:11px; color:#ffa500; font-weight:700; margin:10px 0 6px;">'
            f'⚠️ {len(esc_actions)} action(s) nécessitant une intervention humaine</div>',
            unsafe_allow_html=True,
        )
        for a in esc_actions:
            st.markdown(f"""
            <div style="background:rgba(255,165,0,0.05); border:1px solid #ffa50044;
                        border-radius:8px; padding:10px 14px; margin-bottom:6px;">
                <div style="font-size:11px; font-weight:700; color:#ffa500;">{a.trade_id} · ESCALADE</div>
                <div style="font-size:11px; color:#8892b0; margin-top:3px;">{a.description}</div>
            </div>
            """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# Intégrité — Cas Sensibles (cross-module)
# ─────────────────────────────────────────────

def render_cas_sensibles(recon_data: dict, run_date_: date):
    """Section 'Cas Sensibles' : trades critiques + startups risquant de rater leurs deadlines."""
    recon = recon_data["recon"]

    st.markdown('<div class="section-title">⚡ Cas Sensibles</div>', unsafe_allow_html=True)

    col_trades, col_startups = st.columns(2, gap="large")

    # ── Trades critiques proches du cut-off 18h ──────────────
    with col_trades:
        st.markdown(
            '<div style="font-size:11px; font-weight:700; color:#ff4444; '
            'text-transform:uppercase; letter-spacing:1px; margin-bottom:8px;">'
            '🏦 Trades critiques · Cut-off 18h00</div>',
            unsafe_allow_html=True,
        )
        now       = datetime.now()
        cutoff_18 = now.replace(hour=18, minute=0, second=0, microsecond=0)
        if now >= cutoff_18:
            cutoff_18 += timedelta(days=1)
        delta_s   = int((cutoff_18 - now).total_seconds())
        h, rem    = divmod(delta_s, 3600)
        m_left    = rem // 60
        urgency   = "critical" if delta_s < 7200 else "warning" if delta_s < 14400 else "ok"
        urg_col   = "#ff4444" if urgency == "critical" else "#ffa500" if urgency == "warning" else "#64ffda"

        critical_mm = [m for m in recon.mismatches if str(m.severity) in ("CRITICAL", "Severity.CRITICAL")]
        if critical_mm:
            st.markdown(f"""
            <div style="background:rgba(255,68,68,0.06); border:1px solid {urg_col}55;
                        border-radius:8px; padding:8px 12px; margin-bottom:8px; font-size:11px; color:{urg_col}; font-weight:700;">
                ⏰ Cut-off dans {h}h{m_left:02d}min — {len(critical_mm)} trade(s) non réglé(s)
            </div>
            """, unsafe_allow_html=True)
            for m in critical_mm:
                st.markdown(f"""
                <div style="background:#0d1117; border:1px solid #2d1f1f; border-left:3px solid #ff4444;
                            border-radius:6px; padding:8px 12px; margin-bottom:5px;">
                    <div style="font-size:11px; font-weight:700; color:#ff4444;">
                        🔴 {m.trade_id} · {m.instrument}
                    </div>
                    <div style="font-size:10px; color:#8892b0; margin-top:2px;">{m.description[:120]}...</div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.markdown("""
            <div style="font-size:12px; color:#64ffda; padding:10px 0;">
                ✅ Aucun trade critique proche du cut-off.
            </div>
            """, unsafe_allow_html=True)

    # ── Startups risquant de rater leurs deadlines ─────────────
    with col_startups:
        st.markdown(
            '<div style="font-size:11px; font-weight:700; color:#ffa500; '
            'text-transform:uppercase; letter-spacing:1px; margin-bottom:8px;">'
            '📉 Startups · Risque deadline contractuelle</div>',
            unsafe_allow_html=True,
        )
        try:
            portfolio = load_portfolio_data(run_date_)
            now_month = f"{datetime.now().year}-{datetime.now().month:02d}"
            at_risk   = []
            for s in portfolio.startups:
                target_info = _CONTRACTUAL_TARGETS.get(s.name, {})
                targets     = target_info.get("targets", {})
                milestone   = target_info.get("milestone", "—")
                tgt_mrr     = targets.get(now_month)
                if tgt_mrr is None:
                    continue
                actual_mrr  = (s.arr_eur or s.revenue_eur) / 12
                gap_pct     = (actual_mrr - tgt_mrr) / tgt_mrr * 100
                if gap_pct < 0:
                    at_risk.append((s, actual_mrr, tgt_mrr, gap_pct, milestone))

            if at_risk:
                for s, actual, target, gap, ms in sorted(at_risk, key=lambda x: x[3]):
                    sev_col = "#ff4444" if gap < -10 else "#ffa500"
                    st.markdown(f"""
                    <div style="background:#0d1117; border:1px solid #2d1f0d; border-left:3px solid {sev_col};
                                border-radius:6px; padding:8px 12px; margin-bottom:5px;">
                        <div style="font-size:11px; font-weight:700; color:{sev_col};">
                            {'🔴' if gap < -10 else '🟠'} {s.name} — {gap:+.1f}% vs objectif
                        </div>
                        <div style="font-size:10px; color:#8892b0; margin-top:2px;">
                            MRR réel {actual/1e3:.0f}k€ vs target {target/1e3:.0f}k€ · {ms}
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div style="font-size:12px; color:#64ffda; padding:10px 0;">
                    ✅ Toutes les startups sont dans les clous de leurs objectifs contractuels.
                </div>
                """, unsafe_allow_html=True)
        except Exception:
            st.markdown(
                '<div style="font-size:11px; color:#4a5568;">Données portfolio non disponibles.</div>',
                unsafe_allow_html=True,
            )


# ─────────────────────────────────────────────
# Intégrité — Audit Trail de Nettoyage
# ─────────────────────────────────────────────

def render_audit_trail():
    """Journal des actions de synchronisation exécutées."""
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from audit.sync_log import load_log

    _ = st.session_state.get("sync_log_refresh", 0)   # force refresh on action

    log = load_log()

    with st.expander(f"📋 Audit Trail de Nettoyage ({len(log)} entrée(s))", expanded=bool(log)):
        if not log:
            st.markdown(
                '<div style="font-size:12px; color:#4a5568; padding:8px 0;">'
                'Aucune action de nettoyage enregistrée sur cette session.</div>',
                unsafe_allow_html=True,
            )
            return

        rows = []
        for e in reversed(log[-20:]):    # 20 dernières entrées
            src_lbl = {"affinity_crm": "Affinity CRM", "notion": "Notion",
                       "back_office": "Back-Office", "unknown": "Inconnu",
                       "proposed": "Proposé", "supervisor": "Superviseur"}.get(
                e.get("source_from", ""), e.get("source_from", ""))
            dst_lbl = {"affinity_crm": "Affinity CRM", "notion": "Notion",
                       "back_office": "Back-Office", "supervisor": "Superviseur",
                       "rejected": "Rejeté"}.get(
                e.get("source_to", ""), e.get("source_to", ""))
            status  = e.get("status", "EXECUTED")
            s_col   = ("#64ffda" if status == "EXECUTED"
                       else "#ffa500" if status == "ESCALATED"
                       else "#ff4444")
            rows.append({
                "Horodatage":  e.get("timestamp", "")[:19].replace("T", " "),
                "Trade ID":    e.get("trade_id", ""),
                "Type":        e.get("action_type", ""),
                "Source":      src_lbl,
                "Destination": dst_lbl,
                "Statut":      status,
                "Impact":      f"+{e.get('impact_pct', 0):.2f}%" if e.get("impact_pct") else "—",
                "Utilisateur": e.get("user", "agent"),
            })

        df_log = pd.DataFrame(rows)

        def style_log(val):
            if "EXECUTED"  in str(val): return "color:#64ffda; font-weight:700"
            if "ESCALATED" in str(val): return "color:#ffa500; font-weight:700"
            if "REJECTED"  in str(val): return "color:#ff4444; font-weight:700"
            return ""

        styled_log = df_log.style.map(style_log, subset=["Statut"])
        st.dataframe(styled_log, use_container_width=True,hide_index=True, height=200)


# ─────────────────────────────────────────────
# Recon Tab — Rendu principal (enrichi)
# ─────────────────────────────────────────────

def render_recon_tab(recon_data: dict, run_date_: date = None):
    recon = recon_data["recon"]
    fo    = recon_data["fo"]
    bo    = recon_data["bo"]

    if run_date_ is None:
        run_date_ = date.today()

    # ── KPIs Réconciliation ───────────────────────────────────
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Tickets FO", str(fo.total_trades), "Front-Office scannés", neutral=True)
    with c2:
        render_kpi_card("Settlements BO", str(bo.total_settlements), "Back-Office audités", neutral=True)
    with c3:
        render_kpi_card("Matched", str(recon.matched), f"{recon.match_rate_pct}% match rate",
                        positive=(recon.match_rate_pct >= 95))
    with c4:
        render_kpi_card("Mismatches", str(len(recon.mismatches)),
                        f"{recon.critical_count} Critical · {recon.high_count} High",
                        positive=(recon.critical_count == 0))

    # ── Tableau KPI Réconciliation ────────────────────────────
    mm_total = len(recon.mismatches)
    recon_kpi_rows = [
        {"Indicateur": "Tickets Front-Office (Murex)",     "Valeur": str(fo.total_trades),             "Détail": "Scannés par FrontScanner",                           "Statut": "✅ OK"},
        {"Indicateur": "Settlements Back-Office (Broadridge)", "Valeur": str(bo.total_settlements),    "Détail": "Audités par BackAuditor",                            "Statut": "✅ OK"},
        {"Indicateur": "Trades matchés",                   "Valeur": str(recon.matched),               "Détail": f"{recon.match_rate_pct}% match rate",                "Statut": "✅ OK" if recon.match_rate_pct >= 95 else "⚠️ WARN"},
        {"Indicateur": "Mismatches détectés",              "Valeur": str(mm_total),                    "Détail": f"{recon.critical_count} Critical · {recon.high_count} High", "Statut": "🔴 CRITIQUE" if recon.critical_count > 0 else ("⚠️ WARN" if mm_total > 0 else "✅ OK")},
        {"Indicateur": "Absents Back-Office (MISSING_BO)", "Valeur": str(sum(1 for m in recon.mismatches if str(m.mismatch_type) in ("MISSING_BO","MismatchType.MISSING_BO"))), "Détail": "Tickets FO sans settlement BO", "Statut": "⚠️ WARN" if any(str(m.mismatch_type) in ("MISSING_BO","MismatchType.MISSING_BO") for m in recon.mismatches) else "✅ OK"},
        {"Indicateur": "Settlements orphelins (MISSING_FO)","Valeur": str(sum(1 for m in recon.mismatches if str(m.mismatch_type) in ("MISSING_FO","MismatchType.MISSING_FO"))), "Détail": "BO sans ticket FO correspondant", "Statut": "⚠️ WARN" if any(str(m.mismatch_type) in ("MISSING_FO","MismatchType.MISSING_FO") for m in recon.mismatches) else "✅ OK"},
    ]
    render_kpi_table(recon_kpi_rows)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Gauge + Breakdown + Mismatch table ───────────────────
    col_gauge, col_breakdown = st.columns([2, 3], gap="large")

    with col_gauge:
        st.markdown('<div class="section-title">Taux de correspondance</div>', unsafe_allow_html=True)
        fig = render_mismatch_gauge(recon.match_rate_pct)
        st.plotly_chart(fig, use_container_width=True,config={"displayModeBar": False})

        type_counts: dict = {}
        for m in recon.mismatches:
            type_counts[m.mismatch_type] = type_counts.get(m.mismatch_type, 0) + 1
        if type_counts:
            st.markdown('<div class="section-title" style="margin-top:8px;">Répartition des écarts</div>',
                        unsafe_allow_html=True)
            label_map = {"PRICE": "Ecart Prix", "QUANTITY": "Ecart Quantité",
                         "MISSING_BO": "Absent BO", "MISSING_FO": "Orphelin BO"}
            for t, cnt in sorted(type_counts.items(), key=lambda x: -x[1]):
                st.markdown(f"""
                <div style="display:flex; justify-content:space-between; padding:6px 0;
                            border-bottom:1px solid #21262d; font-size:13px;">
                    <span style="color:#a8b2d8;">{label_map.get(t, t)}</span>
                    <span style="color:#e6f1ff; font-weight:700;">{cnt}</span>
                </div>""", unsafe_allow_html=True)

    with col_breakdown:
        st.markdown('<div class="section-title">Détail des mismatches</div>', unsafe_allow_html=True)
        if recon.mismatches:
            df_mm = render_mismatch_table(recon.mismatches)

            def style_sev(val):
                if "CRITICAL" in str(val): return "color:#ff4444; font-weight:700"
                if "HIGH"     in str(val): return "color:#ffa500; font-weight:700"
                if "MEDIUM"   in str(val): return "color:#ffd700"
                return ""

            styled = df_mm.style.map(style_sev, subset=["Sév."])
            st.dataframe(styled, use_container_width=True,hide_index=True, height=320)
        else:
            st.success("✅ Aucun mismatch détecté — réconciliation complète.")

    if recon.critical_count > 0:
        st.markdown("---")
        st.markdown(f"""
        <div style="background:rgba(255,68,68,0.08); border:1px solid #ff4444;
                    border-radius:10px; padding:16px 20px;">
            <div style="font-size:14px; font-weight:700; color:#ff4444; margin-bottom:6px;">
                🚨 {recon.critical_count} mismatch(es) CRITICAL — Intervention humaine requise
            </div>
            <div style="font-size:12px; color:#a8b2d8;">
                Des écarts critiques ont été détectés entre le Front-Office et le Back-Office.
                Un superviseur Middle-Office doit valider avant le cut-off de règlement.
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ══════════════════════════════════════════
    # SYSTÈME IMMUNITAIRE — Data Integrity
    # ══════════════════════════════════════════
    st.markdown("---")

    # Run DataIntegrityAgent (not cached — toujours frais)
    import sys, os
    sys.path.insert(0, os.path.dirname(__file__))
    from agents.data_integrity.agent import DataIntegrityAgent

    with st.spinner("Vérification intégrité multi-sources..."):
        integrity = DataIntegrityAgent().run(recon, fo)

    # ── 1. Source Status Monitor ──────────────
    render_source_status(integrity)
    st.markdown("<br>", unsafe_allow_html=True)

    # ── 2. Proactive Sync Agent ───────────────
    render_proactive_sync(integrity)
    st.markdown("<br>", unsafe_allow_html=True)

    # ── 3. Cas Sensibles ──────────────────────
    st.markdown("---")
    render_cas_sensibles(recon_data, run_date_)

    # ── 4. Audit Trail ────────────────────────
    st.markdown("---")
    render_audit_trail()


# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────

def main():
    st.markdown(CORPORATE_CSS, unsafe_allow_html=True)

    # ── Sidebar ────────────────────────────────────────────
    with st.sidebar:
        st.markdown("""
        <div style="text-align:center; padding: 24px 0 32px 0;">
            <div style="font-size:30px; font-weight:900; color:#64ffda; letter-spacing:4px;">CIB FLOW</div>
            <div style="font-size:10px; color:#4a5568; letter-spacing:3px; margin-top:6px;">MULTI-AGENT CONTROL ROOM</div>
            <div style="margin-top:14px; width:60px; height:2px; background:linear-gradient(90deg,#64ffda,#4a90e2); margin-left:auto; margin-right:auto;"></div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown('<p style="color:#8892b0; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:1.5px;">Date d\'analyse</p>', unsafe_allow_html=True)
        run_date = st.date_input("date", value=date.today(), label_visibility="collapsed")

        st.markdown('<p style="color:#8892b0; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:1.5px; margin-top:16px;">Série temporelle</p>', unsafe_allow_html=True)
        series_name = st.selectbox("serie", ["PnL", "VaR_1d", "Volatility"], label_visibility="collapsed")

        st.markdown('<p style="color:#8892b0; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:1.5px; margin-top:16px;">Filtres alertes</p>', unsafe_allow_html=True)
        alert_filters = st.multiselect(
            "filtres", options=["Critique", "Warning", "Info"],
            default=["Critique", "Warning", "Info"],
            label_visibility="collapsed",
        )

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔄  Refresh données", use_container_width=True,type="primary"):
            st.cache_data.clear()
            st.rerun()

        st.markdown(f"""
        <div style="margin-top:32px; padding-top:16px; border-top:1px solid #21262d; text-align:center;">
            <div style="font-size:10px; color:#3d4f6e;">MAJ : {datetime.now().strftime('%H:%M:%S')}</div>
            <div style="font-size:10px; color:#3d4f6e; margin-top:2px;">v2.0 · CIB FLOW</div>
        </div>
        """, unsafe_allow_html=True)

    # ── Load data ──────────────────────────────────────────
    kpis        = load_kpis(run_date)
    forecast_df = load_forecast_data(series_name)
    alerts_df   = load_alerts(tuple(alert_filters))
    reports_df  = load_reports(run_date)

    # ── Header ─────────────────────────────────────────────
    col_title, col_badge = st.columns([5, 1])
    with col_title:
        st.markdown(f"""
        <div style="margin-bottom:16px;">
            <h2 style="margin:0; color:#e6f1ff; font-size:20px; font-weight:700;">
                Tableau de bord · <span style="color:#64ffda;">{run_date.strftime('%d %B %Y')}</span>
            </h2>
            <span style="color:#4a5568; font-size:12px;">Surveillance temps réel — 10 agents actifs · CA-CIB Middle-Office</span>
        </div>
        """, unsafe_allow_html=True)
    with col_badge:
        st.markdown('<div style="margin-top:8px;"><span class="live-badge">● LIVE</span></div>', unsafe_allow_html=True)

    # ── Onglets principaux ─────────────────────────────────
    tab_risk, tab_recon, tab_portfolio, tab_fraud = st.tabs([
        "📊  Risk & Forecast",
        "🔄  Réconciliation Middle-Office",
        "🚀  Venture & Risk Monitor",
        "🔍  Fraude & Compliance",
    ])

    # ══ ONGLET 1 — RISK & FORECAST ════════════════════════
    with tab_risk:
        # KPI Cards
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            render_kpi_card("Agents Actifs", f"{kpis['agents_actifs']}/7", "Tous opérationnels", positive=True)
        with c2:
            render_kpi_card("Rapports (24h)", str(kpis["rapports_24h"]), kpis["delta_rapports"], positive=True)
        with c3:
            n = kpis["alertes_critiques"]
            render_kpi_card("Alertes Critiques", str(n), kpis["delta_alertes"], positive=(n == 0))
        with c4:
            render_kpi_card("Score Forecast", f"{kpis['score_forecast']}%", kpis["delta_score"], positive=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # Chart + Alerts
        col_chart, col_alerts = st.columns([3, 2], gap="large")
        with col_chart:
            st.markdown('<div class="section-title">Forecast & Historique</div>', unsafe_allow_html=True)
            fig = render_forecast_chart(forecast_df, series_name)
            st.plotly_chart(fig, use_container_width=True,config={"displayModeBar": False})

        with col_alerts:
            st.markdown('<div class="section-title">Flux d\'alertes système</div>', unsafe_allow_html=True)
            if alerts_df.empty:
                st.markdown('<div style="color:#4a5568; font-size:13px; padding:20px 0;">Aucune alerte.</div>', unsafe_allow_html=True)
            else:
                for _, row in alerts_df.iterrows():
                    render_alert_item(row)

        # Reports table
        st.markdown("---")
        st.markdown('<div class="section-title">Derniers rapports générés</div>', unsafe_allow_html=True)
        render_reports_table(reports_df)

        # ── Tableau KPI Système ───────────────────────────────
        st.markdown("---")
        st.markdown('<div class="section-title">📋 Tableau de Synthèse — KPI Système</div>',
                    unsafe_allow_html=True)
        n_crit = kpis["alertes_critiques"]
        fc_score = kpis["score_forecast"]
        system_kpi_rows = [
            {"Module": "🤖 Orchestrateur",  "Indicateur": "Agents actifs",             "Valeur": f"{kpis['agents_actifs']}/7",       "Évolution": "Stable",               "Statut": "✅ OK"},
            {"Module": "📄 Reporting",       "Indicateur": "Rapports générés (24h)",    "Valeur": str(kpis["rapports_24h"]),          "Évolution": kpis["delta_rapports"],  "Statut": "✅ OK"},
            {"Module": "📊 Forecasting",     "Indicateur": "Score Forecast (MAPE)",     "Valeur": f"{fc_score}%",                     "Évolution": kpis["delta_score"],     "Statut": "✅ OK" if fc_score >= 80 else "⚠️ WARN"},
            {"Module": "🚨 Alerting",        "Indicateur": "Alertes critiques actives", "Valeur": str(n_crit),                        "Évolution": kpis["delta_alertes"],   "Statut": "✅ OK" if n_crit == 0 else "🔴 CRITIQUE"},
            {"Module": "🧹 Data Quality",    "Indicateur": "DQ Score dernière exéc.",   "Valeur": "100.0%",                           "Évolution": "Stable",               "Statut": "✅ OK"},
            {"Module": "📝 Dernière exéc.",  "Indicateur": "Run ID",                    "Valeur": "RISK_DAILY_6100acc6",              "Évolution": "01:43:47",             "Statut": "✅ Validé"},
        ]
        render_kpi_table(system_kpi_rows)

    # ══ ONGLET 3 — PORTEFEUILLE NON-COTÉ ═════════════════
    with tab_portfolio:
        st.markdown("""
        <div style="background:linear-gradient(135deg,#1a1f35,#1a1a2e); border:1px solid #2d3561;
                    border-radius:10px; padding:14px 20px; margin-bottom:20px;">
            <div style="font-size:13px; font-weight:700; color:#64b5f6; margin-bottom:4px;">
                🏦 Gestion de Portefeuille Non-Coté — CA-CIB Private Equity
            </div>
            <div style="font-size:12px; color:#8892b0;">
                Suivi des KPIs startups, détection d'anomalies (Isolation Forest),
                projections CA et génération de rapports SteerCo via Groq LLM.
            </div>
        </div>
        """, unsafe_allow_html=True)

        with st.spinner("Analyse du portefeuille en cours..."):
            portfolio_data = load_portfolio_data(run_date)

        render_venture_monitor_tab(portfolio_data)

    # ══ ONGLET 2 — RÉCONCILIATION ════════════════════════
    with tab_recon:
        st.markdown("""
        <div style="background:linear-gradient(135deg,#1a1f35,#1e2a1e); border:1px solid #2d4a3e;
                    border-radius:10px; padding:14px 20px; margin-bottom:20px;">
            <div style="font-size:13px; font-weight:700; color:#64ffda; margin-bottom:4px;">
                🏦 Réconciliateur Middle-Office — CA-CIB
            </div>
            <div style="font-size:12px; color:#8892b0;">
                Comparaison automatique des tickets Front-Office (Murex) vs enregistrements Back-Office (Broadridge).
                Les mismatches CRITICAL doivent être résolus avant le cut-off de règlement T+2.
            </div>
        </div>
        """, unsafe_allow_html=True)

        with st.spinner("Exécution du pipeline de réconciliation..."):
            recon_data = load_recon_data(run_date)

        render_recon_tab(recon_data, run_date_=run_date)

    # ══ ONGLET 4 — FRAUDE & COMPLIANCE ═══════════════════
    with tab_fraud:
        st.markdown("""
        <div style="background:linear-gradient(135deg,#1a1215,#1e1520); border:1px solid #4a1a2e;
                    border-radius:10px; padding:14px 20px; margin-bottom:20px;">
            <div style="font-size:13px; font-weight:700; color:#ff6b9d; margin-bottom:4px;">
                🔍 Surveillance Fraude & Compliance — CA-CIB Risk & Compliance
            </div>
            <div style="font-size:12px; color:#8892b0;">
                Détection CumCum (art. 119bis CGI · DAC6 Hallmark E3) ·
                Rogue Trading (Isolation Forest · MAR Art. 12) ·
                Model Drift Monitor (PSI · MAPE · KS-test)
            </div>
        </div>
        """, unsafe_allow_html=True)

        with st.spinner("Analyse fraude en cours — CumCum · Rogue Trading · Model Drift..."):
            fraud_data = load_fraud_data(run_date)

        render_fraud_tab(fraud_data)


if __name__ == "__main__":
    main()
