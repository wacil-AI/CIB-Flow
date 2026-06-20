"""
agents/anomaly/agent.py
=======================
Anomaly & Drift Detection Agent.
- Isolation Forest (multivarié / univarié)
- Change-point detection (ruptures)
- STL + Z-score pour séries temporelles
- PSI / KS pour drift de features
"""

from __future__ import annotations
import logging
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

from contracts.schemas import (
    AgentStatus,
    AnomalyItem,
    AnomalyOutput,
    RunContext,
    Severity,
    compute_hash,
)

logger = logging.getLogger(__name__)

MODEL_VERSION = "anomaly-v1.0"


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def _severity_from_zscore(z: float) -> Severity:
    az = abs(z)
    if az > 6:    return Severity.CRITICAL
    if az > 4:    return Severity.HIGH
    if az > 3:    return Severity.MEDIUM
    return Severity.LOW


def _series_hash(df: pd.DataFrame) -> str:
    return compute_hash(df.values.tolist())


# ─────────────────────────────────────────────
# 1. Z-score + STL detector
# ─────────────────────────────────────────────

def detect_zscore(
    series: pd.Series,
    series_name: str,
    date_index: pd.Series,
    window: int = 30,
    threshold_z: float = 3.0,
) -> list[AnomalyItem]:
    """
    Rolling mean/std Z-score sur fenêtre glissante.
    Détecte les outliers ponctuels.
    """
    anomalies = []
    rolling_mean = series.rolling(window, min_periods=5).mean()
    rolling_std  = series.rolling(window, min_periods=5).std()
    z_scores     = (series - rolling_mean) / (rolling_std + 1e-9)

    outliers = z_scores[z_scores.abs() > threshold_z]

    for idx in outliers.index:
        z     = z_scores[idx]
        val   = series[idx]
        mu    = rolling_mean[idx]
        sigma = rolling_std[idx]
        d     = date_index[idx] if hasattr(date_index[idx], "date") else date_index[idx]

        anomalies.append(AnomalyItem(
            series         = series_name,
            anomaly_date   = d if isinstance(d, date) else pd.Timestamp(d).date(),
            observed_value = float(val),
            expected_range = (float(mu - 2*sigma), float(mu + 2*sigma)),
            severity       = _severity_from_zscore(z),
            detector       = "zscore_rolling",
            reason         = f"Z-score={z:.2f} (threshold={threshold_z})",
            recommendation = "Review source data and confirm no erroneous entries.",
        ))
    return anomalies


# ─────────────────────────────────────────────
# 2. Change-point detector (ruptures)
# ─────────────────────────────────────────────

def detect_changepoints(
    series: pd.Series,
    series_name: str,
    date_index: pd.Series,
    penalty: float = 10.0,
    min_size: int  = 5,
) -> list[AnomalyItem]:
    """
    Détecte les ruptures structurelles (breaks) via l'algo PELT.
    Requiert : pip install ruptures
    """
    try:
        import ruptures as rpt
    except ImportError:
        logger.warning("[Anomaly] 'ruptures' not installed. Skipping changepoint detection.")
        return []

    values = series.dropna().values
    if len(values) < min_size * 2:
        return []

    model   = rpt.Pelt(model="rbf", min_size=min_size).fit(values)
    bkps    = model.predict(pen=penalty)

    anomalies = []
    for bkp in bkps[:-1]:                  # dernier = len(signal)
        idx = min(bkp, len(date_index) - 1)
        d   = date_index.iloc[idx]

        # Calcul du saut
        pre_mean  = values[max(0, bkp-10):bkp].mean()
        post_mean = values[bkp:min(len(values), bkp+10)].mean()
        jump_pct  = abs(post_mean - pre_mean) / (abs(pre_mean) + 1e-9)

        sev = Severity.CRITICAL if jump_pct > 0.5 else (
              Severity.HIGH     if jump_pct > 0.2 else Severity.MEDIUM)

        anomalies.append(AnomalyItem(
            series         = series_name,
            anomaly_date   = pd.Timestamp(d).date(),
            observed_value = float(post_mean),
            expected_range = (float(pre_mean * 0.8), float(pre_mean * 1.2)),
            severity       = sev,
            detector       = "ruptures_pelt",
            reason         = f"Structural break detected. Jump={jump_pct:.1%} (pre={pre_mean:.4f}, post={post_mean:.4f})",
            recommendation = "Investigate regime change: market event, data source change, or model input error.",
        ))
    return anomalies


# ─────────────────────────────────────────────
# 3. Isolation Forest (multivarié)
# ─────────────────────────────────────────────

def detect_isolation_forest(
    df: pd.DataFrame,
    feature_cols: list[str],
    series_name: str,
    date_col: str,
    contamination: float = 0.05,
    n_estimators: int    = 200,
) -> list[AnomalyItem]:
    """
    Isolation Forest sur features multivariées.
    Retourne les anomalies avec score de décision.
    """
    from sklearn.ensemble import IsolationForest

    X    = df[feature_cols].dropna()
    if len(X) < 20:
        logger.warning(f"[Anomaly] Not enough data for Isolation Forest on {series_name}")
        return []

    clf   = IsolationForest(n_estimators=n_estimators, contamination=contamination, random_state=42)
    preds = clf.fit_predict(X)
    scores= clf.decision_function(X)

    anomalous_idx = X.index[preds == -1]
    anomalies = []

    for idx in anomalous_idx:
        score  = scores[X.index.get_loc(idx)]
        d      = df.loc[idx, date_col] if date_col in df.columns else date.today()
        val    = df.loc[idx, feature_cols[0]] if feature_cols else 0.0

        # Score plus négatif = plus anormal
        sev = Severity.CRITICAL if score < -0.3 else (
              Severity.HIGH     if score < -0.15 else Severity.MEDIUM)

        anomalies.append(AnomalyItem(
            series         = series_name,
            anomaly_date   = pd.Timestamp(d).date() if not isinstance(d, date) else d,
            observed_value = float(val),
            expected_range = (float(X[feature_cols[0]].quantile(0.05)),
                              float(X[feature_cols[0]].quantile(0.95))),
            severity       = sev,
            detector       = "isolation_forest",
            reason         = f"Anomaly score={score:.4f} (contamination={contamination})",
            recommendation = "Multivariate outlier detected. Review all features together.",
        ))
    return anomalies


# ─────────────────────────────────────────────
# 4. PSI / KS Drift Detection
# ─────────────────────────────────────────────

def compute_psi(expected: np.ndarray, actual: np.ndarray, n_bins: int = 10) -> float:
    """Population Stability Index."""
    bins     = np.percentile(expected, np.linspace(0, 100, n_bins + 1))
    bins[0]  = -np.inf
    bins[-1] = np.inf

    expected_pcts = np.histogram(expected, bins=bins)[0] / len(expected)
    actual_pcts   = np.histogram(actual,   bins=bins)[0] / len(actual)

    # Eviter log(0)
    expected_pcts = np.where(expected_pcts == 0, 1e-4, expected_pcts)
    actual_pcts   = np.where(actual_pcts   == 0, 1e-4, actual_pcts)

    psi = np.sum((actual_pcts - expected_pcts) * np.log(actual_pcts / expected_pcts))
    return float(psi)


# ─────────────────────────────────────────────
# Anomaly Agent
# ─────────────────────────────────────────────

class AnomalyAgent:
    """
    Usage:
        agent = AnomalyAgent()
        agent.add_timeseries("PnL", df["pnl_value"], df["date"],
                             detectors=["zscore", "changepoint"])
        agent.add_multivariate("RiskFactors", df, ["factor1","factor2","factor3"],
                               date_col="date")
        output = agent.run(ctx)
    """

    def __init__(self):
        self._ts_tasks: list[dict]   = []
        self._mv_tasks: list[dict]   = []

    def add_timeseries(
        self,
        series_name: str,
        values: pd.Series,
        dates: pd.Series,
        detectors: list[str] = ["zscore", "changepoint"],
        zscore_threshold: float = 3.0,
        zscore_window:    int   = 30,
    ) -> None:
        self._ts_tasks.append(dict(
            series_name      = series_name,
            values           = values.reset_index(drop=True),
            dates            = dates.reset_index(drop=True),
            detectors        = detectors,
            zscore_threshold = zscore_threshold,
            zscore_window    = zscore_window,
        ))

    def add_multivariate(
        self,
        series_name: str,
        df: pd.DataFrame,
        feature_cols: list[str],
        date_col: str,
        contamination: float = 0.05,
    ) -> None:
        self._mv_tasks.append(dict(
            series_name   = series_name,
            df            = df,
            feature_cols  = feature_cols,
            date_col      = date_col,
            contamination = contamination,
        ))

    def run(self, ctx: RunContext) -> AnomalyOutput:
        all_anomalies: list[AnomalyItem] = []
        hashes: list[str] = []

        # Time series detectors
        for task in self._ts_tasks:
            name   = task["series_name"]
            values = task["values"]
            dates  = task["dates"]
            hashes.append(_series_hash(pd.DataFrame({"v": values, "d": dates})))

            if "zscore" in task["detectors"]:
                items = detect_zscore(values, name, dates,
                                      window=task["zscore_window"],
                                      threshold_z=task["zscore_threshold"])
                logger.info(f"[Anomaly] {name} z-score → {len(items)} anomalie(s)")
                all_anomalies.extend(items)

            if "changepoint" in task["detectors"]:
                items = detect_changepoints(values, name, dates)
                logger.info(f"[Anomaly] {name} changepoint → {len(items)} break(s)")
                all_anomalies.extend(items)

        # Multivariate detectors
        for task in self._mv_tasks:
            name = task["series_name"]
            hashes.append(compute_hash(task["df"].to_dict(orient="list")))
            items = detect_isolation_forest(
                task["df"], task["feature_cols"],
                name, task["date_col"],
                contamination=task["contamination"]
            )
            logger.info(f"[Anomaly] {name} isolation_forest → {len(items)} anomalie(s)")
            all_anomalies.extend(items)

        combined_hash = compute_hash(hashes)
        has_critical  = any(a.severity == Severity.CRITICAL for a in all_anomalies)
        has_high      = any(a.severity == Severity.HIGH      for a in all_anomalies)
        status        = (AgentStatus.NEEDS_APPROVAL if has_critical else
                         AgentStatus.WARN           if has_high     else
                         AgentStatus.OK)

        logger.info(
            f"[Anomaly] Run={ctx.run_id} | Total={len(all_anomalies)} | "
            f"Critical={has_critical} | Status={status}"
        )

        return AnomalyOutput(
            run_id           = ctx.run_id,
            status           = status,
            anomalies        = all_anomalies,
            has_critical     = has_critical,
            series_analyzed  = len(self._ts_tasks) + len(self._mv_tasks),
            data_hash        = combined_hash,
            model_version    = MODEL_VERSION,
        )
