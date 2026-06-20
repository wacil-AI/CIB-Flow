"""
agents/data_quality/agent.py
============================
Data Quality & Reconciliation Agent.
- Tests : complétude, cohérence, règles métier, schémas, freshness
- Reconciliation : compare source A vs B
- Produit un quality_score + issues list
"""

from __future__ import annotations
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Optional

import pandas as pd

from contracts.schemas import (
    AgentStatus,
    DQIssue,
    DQOutput,
    RunContext,
    Severity,
    compute_hash,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Check DSL
# ─────────────────────────────────────────────

@dataclass
class DQCheck:
    name:     str
    severity: Severity
    fn:       Callable[[pd.DataFrame], list[DQIssue]]
    table:    str = ""


def check_no_nulls(table: str, columns: list[str], severity: Severity = Severity.HIGH) -> DQCheck:
    def fn(df: pd.DataFrame) -> list[DQIssue]:
        issues = []
        for col in columns:
            if col not in df.columns:
                issues.append(DQIssue(table=table, column=col, check_name="no_nulls",
                                      severity=Severity.CRITICAL,
                                      detail=f"Column '{col}' not found in dataframe."))
                continue
            null_count = df[col].isna().sum()
            if null_count > 0:
                issues.append(DQIssue(
                    table=table, column=col, check_name="no_nulls",
                    severity=severity, affected_rows=int(null_count),
                    detail=f"{null_count} null values ({null_count/len(df):.1%} of rows)."
                ))
        return issues
    return DQCheck(name=f"no_nulls[{','.join(columns)}]", severity=severity, fn=fn, table=table)


def check_no_duplicates(table: str, subset: list[str], severity: Severity = Severity.HIGH) -> DQCheck:
    def fn(df: pd.DataFrame) -> list[DQIssue]:
        dup_count = df.duplicated(subset=subset).sum()
        if dup_count > 0:
            return [DQIssue(
                table=table, column=str(subset), check_name="no_duplicates",
                severity=severity, affected_rows=int(dup_count),
                detail=f"{dup_count} duplicate rows on {subset}."
            )]
        return []
    return DQCheck(name=f"no_duplicates[{subset}]", severity=severity, fn=fn, table=table)


def check_value_range(
    table: str, column: str, min_val: float, max_val: float,
    severity: Severity = Severity.MEDIUM
) -> DQCheck:
    def fn(df: pd.DataFrame) -> list[DQIssue]:
        if column not in df.columns:
            return []
        out_of_range = df[(df[column] < min_val) | (df[column] > max_val)]
        if not out_of_range.empty:
            return [DQIssue(
                table=table, column=column, check_name="value_range",
                severity=severity, affected_rows=len(out_of_range),
                detail=f"{len(out_of_range)} rows outside [{min_val}, {max_val}]. "
                       f"Min={df[column].min():.4f}, Max={df[column].max():.4f}"
            )]
        return []
    return DQCheck(name=f"value_range[{column}]", severity=severity, fn=fn, table=table)


def check_freshness(
    table: str, date_column: str, max_lag_days: int = 1,
    severity: Severity = Severity.HIGH
) -> DQCheck:
    def fn(df: pd.DataFrame) -> list[DQIssue]:
        if date_column not in df.columns:
            return []
        latest = pd.to_datetime(df[date_column]).max()
        lag    = (pd.Timestamp.utcnow().tz_localize(None) - latest).days
        if lag > max_lag_days:
            return [DQIssue(
                table=table, column=date_column, check_name="freshness",
                severity=severity,
                detail=f"Latest record: {latest.date()} — lag of {lag} days > max {max_lag_days}."
            )]
        return []
    return DQCheck(name=f"freshness[{date_column}]", severity=severity, fn=fn, table=table)


def check_referential_integrity(
    table: str, column: str, ref_values: set, severity: Severity = Severity.HIGH
) -> DQCheck:
    def fn(df: pd.DataFrame) -> list[DQIssue]:
        if column not in df.columns:
            return []
        unknown = set(df[column].dropna().unique()) - ref_values
        if unknown:
            return [DQIssue(
                table=table, column=column, check_name="referential_integrity",
                severity=severity,
                detail=f"Unknown values: {list(unknown)[:10]}."
            )]
        return []
    return DQCheck(name=f"ref_integrity[{column}]", severity=severity, fn=fn, table=table)


# ─────────────────────────────────────────────
# Reconciliation (source A vs source B)
# ─────────────────────────────────────────────

def reconcile(
    table: str,
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    key_cols: list[str],
    value_cols: list[str],
    tolerance: float = 0.0001,
) -> list[DQIssue]:
    """Compare deux sources sur des colonnes de valeurs, tolèrance relative."""
    issues = []
    merged = df_a.merge(df_b, on=key_cols, suffixes=("_a", "_b"), how="outer", indicator=True)

    only_a = merged[merged["_merge"] == "left_only"]
    only_b = merged[merged["_merge"] == "right_only"]

    if not only_a.empty:
        issues.append(DQIssue(
            table=table, check_name="reconciliation_missing_b",
            severity=Severity.HIGH, affected_rows=len(only_a),
            detail=f"{len(only_a)} records in source A but not in source B."
        ))
    if not only_b.empty:
        issues.append(DQIssue(
            table=table, check_name="reconciliation_missing_a",
            severity=Severity.HIGH, affected_rows=len(only_b),
            detail=f"{len(only_b)} records in source B but not in source A."
        ))

    both = merged[merged["_merge"] == "both"]
    for col in value_cols:
        col_a, col_b = f"{col}_a", f"{col}_b"
        if col_a not in both.columns or col_b not in both.columns:
            continue
        diffs = both[((both[col_a] - both[col_b]).abs() / (both[col_a].abs() + 1e-9)) > tolerance]
        if not diffs.empty:
            issues.append(DQIssue(
                table=table, column=col, check_name="reconciliation_value_mismatch",
                severity=Severity.HIGH, affected_rows=len(diffs),
                detail=f"{len(diffs)} rows with relative diff > {tolerance:.2%} on '{col}'."
            ))
    return issues


# ─────────────────────────────────────────────
# DQ Agent
# ─────────────────────────────────────────────

class DataQualityAgent:
    """
    Usage:
        agent = DataQualityAgent()
        agent.add_checks("pnl", df_pnl, [
            check_no_nulls("pnl", ["date","pnl_value"]),
            check_freshness("pnl", "date"),
        ])
        agent.add_reconciliation("pnl_recon", df_dw, df_risk,
                                  key_cols=["date","book"], value_cols=["pnl_value"])
        output = agent.run(ctx)
    """

    def __init__(self, min_quality_score: float = 0.8):
        self.min_quality_score = min_quality_score
        self._table_checks: dict[str, tuple[pd.DataFrame, list[DQCheck]]] = {}
        self._reconciliations: list[tuple] = []

    def add_checks(self, table_name: str, df: pd.DataFrame, checks: list[DQCheck]) -> None:
        self._table_checks[table_name] = (df, checks)

    def add_reconciliation(
        self, name: str,
        df_a: pd.DataFrame, df_b: pd.DataFrame,
        key_cols: list[str], value_cols: list[str],
        tolerance: float = 0.0001,
    ) -> None:
        self._reconciliations.append((name, df_a, df_b, key_cols, value_cols, tolerance))

    def run(self, ctx: RunContext) -> DQOutput:
        all_issues:    list[DQIssue] = []
        tables_checked = 0
        rows_checked   = 0
        all_hashes:    list[str]    = []

        # Run checks
        for table_name, (df, checks) in self._table_checks.items():
            tables_checked += 1
            rows_checked   += len(df)
            all_hashes.append(compute_hash(df.to_dict(orient="list")))

            for check in checks:
                try:
                    issues = check.fn(df)
                    for iss in issues:
                        iss.table = table_name
                    all_issues.extend(issues)
                    status_icon = "✓" if not issues else "✗"
                    logger.info(f"[DQ] {status_icon} {table_name}.{check.name} → {len(issues)} issue(s)")
                except Exception as e:
                    logger.error(f"[DQ] Check failed {table_name}.{check.name}: {e}")
                    all_issues.append(DQIssue(
                        table=table_name, check_name=check.name,
                        severity=Severity.HIGH,
                        detail=f"Check crashed: {str(e)}"
                    ))

        # Run reconciliations
        for (name, df_a, df_b, key_cols, value_cols, tolerance) in self._reconciliations:
            try:
                recon_issues = reconcile(name, df_a, df_b, key_cols, value_cols, tolerance)
                all_issues.extend(recon_issues)
                logger.info(f"[DQ] Reconciliation '{name}' → {len(recon_issues)} issue(s)")
            except Exception as e:
                logger.error(f"[DQ] Reconciliation '{name}' crashed: {e}")

        # Compute quality score : pondéré par sévérité
        severity_weights = {
            Severity.CRITICAL: 1.0,
            Severity.HIGH:     0.5,
            Severity.MEDIUM:   0.1,
            Severity.LOW:      0.02,
        }
        total_penalty = sum(severity_weights.get(i.severity, 0) for i in all_issues)
        quality_score = max(0.0, 1.0 - min(total_penalty / 10, 1.0))

        has_critical = any(i.severity == Severity.CRITICAL for i in all_issues)
        has_error    = quality_score < self.min_quality_score or has_critical
        status       = AgentStatus.ERROR if has_error else (
                       AgentStatus.WARN  if all_issues else AgentStatus.OK)

        combined_hash = compute_hash(all_hashes)

        logger.info(
            f"[DQ] Run={ctx.run_id} | Score={quality_score:.2%} | "
            f"Issues={len(all_issues)} | Status={status}"
        )

        return DQOutput(
            run_id         = ctx.run_id,
            status         = status,
            quality_score  = round(quality_score, 4),
            issues         = all_issues,
            tables_checked = tables_checked,
            rows_checked   = rows_checked,
            data_hash      = combined_hash,
        )
