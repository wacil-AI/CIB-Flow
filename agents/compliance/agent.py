"""
agents/compliance/agent.py
===========================
Compliance / Guardrails Agent.
- Vérifie : pas de données sensibles, seuils, qualité DQ, anomalies critiques
- Décide : publish directement ou demander approbation humaine
- Crée un ticket Jira/ServiceNow si approbation requise
- Ajoute le bandeau de statut (DRAFT/APPROVED/NEEDS_VALIDATION)
"""

from __future__ import annotations
import logging
import os
from typing import Optional

import requests

from contracts.schemas import (
    AgentStatus,
    AnomalyOutput,
    ComplianceCheck,
    ComplianceOutput,
    DQOutput,
    ForecastOutput,
    ReportOutput,
    ReportStatus,
    RunContext,
    Severity,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Jira / ServiceNow connector (simple REST)
# ─────────────────────────────────────────────

class JiraConnector:
    def __init__(self, base_url: str, api_token: str, user_email: str, project_key: str):
        self.base_url    = base_url.rstrip("/")
        self.auth        = (user_email, api_token)
        self.project_key = project_key

    def create_ticket(self, summary: str, description: str, priority: str = "High") -> Optional[str]:
        """Returns ticket ID (ex: RISK-1234) or None on failure."""
        payload = {
            "fields": {
                "project":     {"key": self.project_key},
                "summary":     summary,
                "description": description,
                "issuetype":   {"name": "Task"},
                "priority":    {"name": priority},
            }
        }
        try:
            resp = requests.post(
                f"{self.base_url}/rest/api/3/issue",
                json=payload,
                auth=self.auth,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            resp.raise_for_status()
            ticket_id = resp.json()["key"]
            logger.info(f"[Compliance] Jira ticket created: {ticket_id}")
            return ticket_id
        except Exception as e:
            logger.error(f"[Compliance] Failed to create Jira ticket: {e}")
            return None


# ─────────────────────────────────────────────
# Individual compliance checks
# ─────────────────────────────────────────────

def check_dq_quality_score(dq: Optional[DQOutput], min_score: float = 0.85) -> ComplianceCheck:
    if dq is None:
        return ComplianceCheck(check_name="dq_quality_score", passed=False,
                               detail="DQ output missing.")
    passed = dq.quality_score >= min_score
    return ComplianceCheck(
        check_name = "dq_quality_score",
        passed     = passed,
        detail     = f"Score={dq.quality_score:.2%} (min={min_score:.0%}). "
                     + ("OK" if passed else "BELOW THRESHOLD — report cannot be published automatically."),
    )


def check_no_critical_dq_issues(dq: Optional[DQOutput]) -> ComplianceCheck:
    if dq is None:
        return ComplianceCheck(check_name="no_critical_dq_issues", passed=True)
    critical = [i for i in dq.issues if i.severity == Severity.CRITICAL]
    return ComplianceCheck(
        check_name = "no_critical_dq_issues",
        passed     = len(critical) == 0,
        detail     = f"{len(critical)} CRITICAL DQ issues found."
                     if critical else "No critical DQ issues.",
    )


def check_no_critical_anomalies(anomaly: Optional[AnomalyOutput]) -> ComplianceCheck:
    if anomaly is None:
        return ComplianceCheck(check_name="no_critical_anomalies", passed=True)
    return ComplianceCheck(
        check_name = "no_critical_anomalies",
        passed     = not anomaly.has_critical,
        detail     = f"{sum(1 for a in anomaly.anomalies if a.severity == Severity.CRITICAL)} "
                     f"CRITICAL anomalies detected."
                     if anomaly.has_critical else "No critical anomalies.",
    )


def check_forecast_coverage(
    forecast: Optional[ForecastOutput], min_coverage: float = 0.70
) -> ComplianceCheck:
    if forecast is None or not forecast.metrics:
        return ComplianceCheck(check_name="forecast_coverage", passed=True,
                               detail="No forecast metrics to validate.")
    low_coverage = [m for m in forecast.metrics if m.coverage_90 < min_coverage]
    passed       = len(low_coverage) == 0
    return ComplianceCheck(
        check_name = "forecast_coverage",
        passed     = passed,
        detail     = f"{len(low_coverage)} series below {min_coverage:.0%} coverage: "
                     + ", ".join(f"{m.series}={m.coverage_90:.1%}" for m in low_coverage)
                     if not passed else f"All series above {min_coverage:.0%} coverage.",
    )


def check_report_not_empty(report: Optional[ReportOutput]) -> ComplianceCheck:
    if report is None:
        return ComplianceCheck(check_name="report_not_empty", passed=False,
                               detail="Report output missing.")
    has_content = all(len(s.content) > 20 for s in report.sections)
    return ComplianceCheck(
        check_name = "report_not_empty",
        passed     = has_content,
        detail     = "All sections have content." if has_content
                     else "Some sections appear empty or failed to generate.",
    )


def check_no_pii_in_report(report: Optional[ReportOutput]) -> ComplianceCheck:
    """Simple PII heuristic — production: use a proper DLP tool."""
    if report is None:
        return ComplianceCheck(check_name="no_pii_in_report", passed=True)

    PII_PATTERNS = ["@", "IBAN", "SSN", "passport", "carte d'identité", "NIF"]
    full_text    = " ".join(s.content for s in report.sections)
    found        = [p for p in PII_PATTERNS if p.lower() in full_text.lower()]

    return ComplianceCheck(
        check_name = "no_pii_in_report",
        passed     = len(found) == 0,
        detail     = f"Potential PII patterns found: {found}" if found
                     else "No PII patterns detected.",
    )


# ─────────────────────────────────────────────
# Compliance Agent
# ─────────────────────────────────────────────

class ComplianceAgent:
    """
    Usage:
        agent = ComplianceAgent(
            jira=JiraConnector(...),   # optional
            min_dq_score=0.85,
            min_forecast_coverage=0.70
        )
        output = agent.run(ctx, dq, anomaly, forecast, report)
    """

    def __init__(
        self,
        jira:                  Optional[JiraConnector] = None,
        min_dq_score:          float = 0.85,
        min_forecast_coverage: float = 0.70,
    ):
        self.jira                  = jira
        self.min_dq_score          = min_dq_score
        self.min_forecast_coverage = min_forecast_coverage

    def run(
        self,
        ctx:      RunContext,
        dq:       Optional[DQOutput]       = None,
        anomaly:  Optional[AnomalyOutput]  = None,
        forecast: Optional[ForecastOutput] = None,
        report:   Optional[ReportOutput]   = None,
    ) -> ComplianceOutput:

        checks = [
            check_dq_quality_score(dq, self.min_dq_score),
            check_no_critical_dq_issues(dq),
            check_no_critical_anomalies(anomaly),
            check_forecast_coverage(forecast, self.min_forecast_coverage),
            check_report_not_empty(report),
            check_no_pii_in_report(report),
        ]

        failed_checks    = [c for c in checks if not c.passed]
        requires_human   = len(failed_checks) > 0
        ticket_id: Optional[str] = None

        for c in checks:
            icon = "✓" if c.passed else "✗"
            logger.info(f"[Compliance] {icon} {c.check_name}: {c.detail}")

        if requires_human and self.jira:
            issues_summary = "\n".join(
                f"- [{c.check_name}] {c.detail}" for c in failed_checks
            )
            ticket_id = self.jira.create_ticket(
                summary     = f"[CIB FLOW] Approval required — Run {ctx.run_id}",
                description = (
                    f"Run: {ctx.run_id}\nDate: {ctx.run_date}\nPerimeter: {ctx.perimeter}\n\n"
                    f"Failed compliance checks:\n{issues_summary}\n\n"
                    f"Please review and approve/reject the report before publication."
                ),
                priority    = "High" if any(
                    "CRITICAL" in (c.detail or "") for c in failed_checks
                ) else "Medium",
            )

        report_status = ReportStatus.NEEDS_VALIDATION if requires_human else ReportStatus.APPROVED
        status        = AgentStatus.NEEDS_APPROVAL if requires_human else AgentStatus.OK

        logger.info(
            f"[Compliance] Run={ctx.run_id} | "
            f"Checks={len(checks)} | Failed={len(failed_checks)} | "
            f"RequiresApproval={requires_human} | Ticket={ticket_id}"
        )

        return ComplianceOutput(
            run_id                 = ctx.run_id,
            status                 = status,
            checks                 = checks,
            requires_human_approval= requires_human,
            approval_ticket        = ticket_id,
            report_status          = report_status,
        )
