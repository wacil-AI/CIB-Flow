"""
audit/drift_monitor.py
=======================
ModelDriftMonitor — Surveillance du drift des modèles de prévision.

Métriques surveillées :
    MAPE Drift   : dégradation de l'erreur de prévision vs baseline (re-train si >30%)
    PSI          : Population Stability Index — dérive de distribution des features
    Coverage     : % des réalisations dans l'intervalle de confiance [p10, p90]
    KS-test      : Kolmogorov-Smirnov — test de similarité de distribution

Seuils d'alerte :
    MAPE drift > 15%  → WARNING  (surveillance renforcée)
    MAPE drift > 30%  → CRITICAL (re-entraînement immédiat)
    PSI > 0.10        → WARNING
    PSI > 0.20        → CRITICAL (dérive de distribution majeure)
    Coverage < 80%    → WARNING
    Coverage < 60%    → CRITICAL

En production :
    Remplacer les métriques mock par les vraies sorties de ForecastingAgent.
    Stocker drift_log.json dans PostgreSQL (table audit.model_drift).
"""

from __future__ import annotations
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
from scipy.stats import ks_2samp

from contracts.schemas import DriftMetric, DriftReport

logger      = logging.getLogger(__name__)
DRIFT_LOG   = Path("audit/drift_log.json")

_MAPE_WARN     = 0.15
_MAPE_CRIT     = 0.30
_PSI_WARN      = 0.10
_PSI_CRIT      = 0.20
_COV_WARN      = 0.80
_COV_CRIT      = 0.60
_KS_ALPHA      = 0.05    # seuil p-value KS-test


def _compute_psi(expected: np.ndarray, actual: np.ndarray, n_bins: int = 10) -> float:
    """
    Population Stability Index.
    PSI = Σ (actual_i% − expected_i%) × ln(actual_i% / expected_i%)
    < 0.10 : stable | 0.10–0.20 : légère dérive | > 0.20 : dérive majeure.
    """
    bins           = np.percentile(expected, np.linspace(0, 100, n_bins + 1))
    bins[0], bins[-1] = -np.inf, np.inf
    exp_pct        = np.histogram(expected, bins=bins)[0] / len(expected) + 1e-8
    act_pct        = np.histogram(actual,   bins=bins)[0] / len(actual)   + 1e-8
    return float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))


class ModelDriftMonitor:
    """
    Surveille le drift des modèles de prévision (MAPE, PSI, Coverage, KS).

    Usage :
        monitor = ModelDriftMonitor()
        report  = monitor.run("PnL")
    """

    def run(
        self,
        run_id: str = "",
        series_list: Optional[list[str]] = None,
    ) -> DriftReport:
        series_list = series_list or ["PnL", "VaR_1d", "Volatility"]
        all_metrics: list[DriftMetric] = []

        for series in series_list:
            metrics = self._check_series(series)
            all_metrics.extend(metrics)

        retrain = [
            m.series for m in all_metrics
            if m.severity == "critical" and m.metric_name in ("mape_drift", "psi")
        ]
        has_critical = any(m.severity == "critical" for m in all_metrics)

        self._append_log(all_metrics)

        logger.info(
            f"[DriftMonitor] {len(series_list)} séries | "
            f"Métriques={len(all_metrics)} | Critical={has_critical} | "
            f"Re-train requis: {retrain}"
        )

        return DriftReport(
            run_id         = run_id or f"drift_{datetime.utcnow().strftime('%Y%m%d_%H%M')}",
            metrics        = all_metrics,
            has_critical   = has_critical,
            models_checked = len(series_list),
            retrain_needed = list(set(retrain)),
        )

    # ──────────────────────────────────────────
    # Vérification d'une série
    # ──────────────────────────────────────────

    def _check_series(self, series: str) -> list[DriftMetric]:
        """Génère des métriques de drift pour une série (mock en dev)."""
        rng = np.random.default_rng(seed=hash(series) % 9999)

        # Mock baseline et données courantes
        baseline_vals = rng.normal(loc=0, scale=1, size=252)    # 1 an historique
        current_vals  = rng.normal(loc=0.15, scale=1.2, size=60) # 3 mois courants

        baseline_mape  = round(float(rng.uniform(0.03, 0.12)), 4)
        current_mape   = round(float(rng.uniform(0.05, 0.22)), 4)
        coverage_90    = round(float(rng.uniform(0.65, 0.95)), 3)
        psi_val        = round(_compute_psi(baseline_vals, current_vals), 4)
        ks_pval        = round(float(ks_2samp(baseline_vals, current_vals).pvalue), 4)

        mape_drift_pct = (current_mape - baseline_mape) / baseline_mape

        metrics = [
            DriftMetric(
                series         = series,
                metric_name    = "mape_drift",
                baseline_value = baseline_mape,
                current_value  = current_mape,
                drift_pct      = round(mape_drift_pct, 4),
                severity       = (
                    "critical" if mape_drift_pct > _MAPE_CRIT else
                    "warning"  if mape_drift_pct > _MAPE_WARN else "ok"
                ),
                threshold      = _MAPE_CRIT,
            ),
            DriftMetric(
                series         = series,
                metric_name    = "psi",
                baseline_value = 0.0,
                current_value  = psi_val,
                drift_pct      = psi_val,
                severity       = (
                    "critical" if psi_val > _PSI_CRIT else
                    "warning"  if psi_val > _PSI_WARN else "ok"
                ),
                threshold      = _PSI_CRIT,
            ),
            DriftMetric(
                series         = series,
                metric_name    = "coverage_90",
                baseline_value = 0.90,
                current_value  = coverage_90,
                drift_pct      = round(coverage_90 - 0.90, 4),
                severity       = (
                    "critical" if coverage_90 < _COV_CRIT else
                    "warning"  if coverage_90 < _COV_WARN else "ok"
                ),
                threshold      = _COV_CRIT,
            ),
            DriftMetric(
                series         = series,
                metric_name    = "ks_pvalue",
                baseline_value = _KS_ALPHA,
                current_value  = ks_pval,
                drift_pct      = round(_KS_ALPHA - ks_pval, 4),
                severity       = (
                    "critical" if ks_pval < _KS_ALPHA / 2 else
                    "warning"  if ks_pval < _KS_ALPHA else "ok"
                ),
                threshold      = _KS_ALPHA,
            ),
        ]
        return metrics

    # ──────────────────────────────────────────
    # Persistence
    # ──────────────────────────────────────────

    def _append_log(self, metrics: list[DriftMetric]) -> None:
        DRIFT_LOG.parent.mkdir(parents=True, exist_ok=True)
        existing = []
        if DRIFT_LOG.exists():
            try:
                existing = json.loads(DRIFT_LOG.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                existing = []
        existing.extend([m.model_dump(mode="json") for m in metrics])
        # Garder les 1000 dernières entrées (rolling window)
        existing = existing[-1000:]
        DRIFT_LOG.write_text(
            json.dumps(existing, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

    def get_history(self, series: str, n_last: int = 30) -> list[dict]:
        if not DRIFT_LOG.exists():
            return []
        try:
            all_entries = json.loads(DRIFT_LOG.read_text(encoding="utf-8"))
            return [e for e in all_entries if e.get("series") == series][-n_last:]
        except (json.JSONDecodeError, OSError):
            return []
