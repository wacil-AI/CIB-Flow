"""
agents/forecasting/agent.py
============================
Forecasting Agent.
- Baselines : ETS, ARIMA, Prophet-style (AutoETS/AutoARIMA via statsforecast)
- GARCH pour volatilité
- Rolling backtest + métriques MAE/RMSE/MAPE/coverage
- Sortie : prévisions + intervalles + métriques
"""

from __future__ import annotations
import logging
from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from contracts.schemas import (
    AgentStatus,
    ForecastMetrics,
    ForecastOutput,
    ForecastPoint,
    RunContext,
    compute_hash,
)

logger = logging.getLogger(__name__)
MODEL_VERSION = "forecast-v1.0"


# ─────────────────────────────────────────────
# Metrics
# ─────────────────────────────────────────────

def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                    y_lo: np.ndarray, y_hi: np.ndarray,
                    series_name: str) -> ForecastMetrics:
    mae      = float(np.mean(np.abs(y_true - y_pred)))
    rmse     = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    mape_arr = np.abs((y_true - y_pred) / (np.abs(y_true) + 1e-9)) * 100
    mape     = float(np.mean(mape_arr))
    coverage = float(np.mean((y_true >= y_lo) & (y_true <= y_hi)))
    return ForecastMetrics(series=series_name, mae=mae, rmse=rmse,
                           mape=mape, coverage_90=coverage)


# ─────────────────────────────────────────────
# Rolling backtest helper
# ─────────────────────────────────────────────

def rolling_backtest(
    values: np.ndarray,
    horizon: int,
    n_splits: int,
    forecast_fn,              # callable(train_values) -> (p50, p10, p90) arrays of len=horizon
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Returns arrays of (y_true, y_p50, y_p10, y_p90) for all OOS predictions.
    """
    min_train = max(horizon * 3, 20)
    n         = len(values)
    step      = max(horizon, (n - min_train) // n_splits)

    all_true, all_p50, all_p10, all_p90 = [], [], [], []

    for i in range(n_splits):
        end_train = min_train + i * step
        if end_train + horizon > n:
            break
        train   = values[:end_train]
        actuals = values[end_train:end_train + horizon]
        try:
            p50, p10, p90 = forecast_fn(train)
            all_true.extend(actuals[:len(p50)])
            all_p50.extend(p50[:len(actuals)])
            all_p10.extend(p10[:len(actuals)])
            all_p90.extend(p90[:len(actuals)])
        except Exception as e:
            logger.warning(f"Backtest split {i} failed: {e}")

    return (np.array(all_true), np.array(all_p50),
            np.array(all_p10),  np.array(all_p90))


# ─────────────────────────────────────────────
# Forecasting models
# ─────────────────────────────────────────────

def forecast_statsforecast(
    values: np.ndarray,
    horizon: int,
    freq: str = "D",
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    AutoETS + AutoARIMA via statsforecast.
    Returns (p50, p10, p90).
    Requiert : pip install statsforecast
    """
    try:
        from statsforecast import StatsForecast
        from statsforecast.models import AutoETS, AutoARIMA
    except ImportError:
        logger.warning("[Forecast] statsforecast not installed — falling back to naive.")
        return forecast_naive(values, horizon)

    df = pd.DataFrame({
        "unique_id": ["series"],
        "ds": pd.date_range(end=date.today(), periods=len(values), freq=freq),
        "y": values,
    })

    models = [AutoETS(season_length=5 if freq=="B" else 7),
              AutoARIMA(season_length=5 if freq=="B" else 7)]

    sf  = StatsForecast(models=models, freq=freq, fallback_model=AutoETS())
    fcst= sf.forecast(df=df, h=horizon, level=[80])

    # Moyenne des deux modèles
    p50 = fcst[["AutoETS-mean", "AutoARIMA-mean"]].mean(axis=1).values
    p10 = fcst[["AutoETS-lo-80"]].values.flatten()
    p90 = fcst[["AutoETS-hi-80"]].values.flatten()

    return p50, p10, p90


def forecast_naive(
    values: np.ndarray,
    horizon: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Naive seasonal baseline (fallback). Utilise la dernière valeur + drift."""
    last      = values[-1]
    drift     = np.mean(np.diff(values[-10:])) if len(values) > 10 else 0
    std       = np.std(values[-30:]) if len(values) > 30 else np.std(values)

    p50 = np.array([last + drift * i for i in range(1, horizon + 1)])
    p10 = p50 - 1.645 * std
    p90 = p50 + 1.645 * std
    return p50, p10, p90


def forecast_garch(
    values: np.ndarray,
    horizon: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    GARCH(1,1) pour volatilité (returns).
    Requiert : pip install arch
    """
    try:
        from arch import arch_model
    except ImportError:
        logger.warning("[Forecast] arch not installed — skipping GARCH.")
        return forecast_naive(values, horizon)

    returns = np.diff(np.log(np.abs(values) + 1e-9)) * 100
    am      = arch_model(returns, vol="Garch", p=1, q=1, dist="normal")
    res     = am.fit(disp="off")
    forecasts = res.forecast(horizon=horizon, reindex=False)

    sigma_h   = np.sqrt(forecasts.variance.values[-1])  # shape (horizon,)
    mean_h    = np.array([returns[-1]] + [0.0] * (horizon - 1))  # mean ~ 0 après 1 step

    p50 = mean_h
    p10 = mean_h - 1.645 * sigma_h
    p90 = mean_h + 1.645 * sigma_h
    return p50, p10, p90


# ─────────────────────────────────────────────
# Forecasting Agent
# ─────────────────────────────────────────────

class ForecastingAgent:
    """
    Usage:
        agent = ForecastingAgent(horizon_days=5)
        agent.add_series("PnL", df["pnl_value"], df["date"],
                         model="autoets", backtest_splits=10)
        agent.add_series("Volatility", df["vol"], df["date"],
                         model="garch", backtest_splits=5)
        output = agent.run(ctx)
    """

    def __init__(self, horizon_days: int = 5, freq: str = "B"):
        self.horizon_days = horizon_days
        self.freq         = freq
        self._tasks: list[dict] = []

    def add_series(
        self,
        series_name:      str,
        values:           pd.Series,
        dates:            pd.Series,
        model:            str   = "autoets",   # "autoets" | "garch" | "naive"
        backtest_splits:  int   = 10,
    ) -> None:
        self._tasks.append(dict(
            series_name     = series_name,
            values          = values.dropna().reset_index(drop=True),
            dates           = dates.reset_index(drop=True),
            model           = model,
            backtest_splits = backtest_splits,
        ))

    def _get_forecast_fn(self, model: str):
        h = self.horizon_days
        if model == "garch":
            return lambda v: forecast_garch(v, h)
        if model == "autoets":
            return lambda v: forecast_statsforecast(v, h, self.freq)
        return lambda v: forecast_naive(v, h)

    def run(self, ctx: RunContext) -> ForecastOutput:
        all_forecasts: dict[str, list[ForecastPoint]] = {}
        all_metrics:   list[ForecastMetrics]           = []
        hashes:        list[str]                       = []

        for task in self._tasks:
            name   = task["series_name"]
            values = task["values"].values.astype(float)
            dates  = task["dates"]
            hashes.append(compute_hash(values.tolist()))

            forecast_fn = self._get_forecast_fn(task["model"])

            # ── Rolling backtest ──────────────────────────
            y_true, y_p50, y_p10, y_p90 = rolling_backtest(
                values, self.horizon_days, task["backtest_splits"], forecast_fn
            )
            if len(y_true) > 0:
                metrics = compute_metrics(y_true, y_p50, y_p10, y_p90, name)
                all_metrics.append(metrics)
                logger.info(
                    f"[Forecast] {name} backtest | MAE={metrics.mae:.4f} "
                    f"MAPE={metrics.mape:.2f}% Coverage={metrics.coverage_90:.1%}"
                )

            # ── Future forecast ───────────────────────────
            try:
                p50, p10, p90 = forecast_fn(values)
                last_date     = pd.Timestamp(dates.iloc[-1])
                freq_offset   = pd.tseries.frequencies.to_offset(self.freq)

                points = []
                current_date = last_date
                for i in range(self.horizon_days):
                    current_date = current_date + freq_offset
                    points.append(ForecastPoint(
                        ds  = current_date.date(),
                        p10 = round(float(p10[i]), 6),
                        p50 = round(float(p50[i]), 6),
                        p90 = round(float(p90[i]), 6),
                    ))
                all_forecasts[name] = points
                logger.info(f"[Forecast] {name} → {self.horizon_days} periods forecast done.")
            except Exception as e:
                logger.error(f"[Forecast] {name} forecast failed: {e}")
                all_forecasts[name] = []

        combined_hash = compute_hash(hashes)
        status        = AgentStatus.OK if all_forecasts else AgentStatus.WARN

        return ForecastOutput(
            run_id        = ctx.run_id,
            status        = status,
            forecasts     = all_forecasts,
            metrics       = all_metrics,
            horizon_days  = self.horizon_days,
            model_version = MODEL_VERSION,
            data_hash     = combined_hash,
        )
