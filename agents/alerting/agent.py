"""
agents/alerting/agent.py
=========================
Alerting Agent.
- Règles : seuils + anomalies + criticité
- Anti-spam : fenêtrage 24h par série/sévérité
- Canaux : Teams (webhook), email (SMTP), Jira
- Sortie : AlertingOutput strict
"""

from __future__ import annotations
import hashlib
import json
import logging
import os
import smtplib
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import requests

from contracts.schemas import (
    AgentStatus,
    Alert,
    AlertingOutput,
    AnomalyOutput,
    ComplianceOutput,
    DQOutput,
    RunContext,
    Severity,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Anti-spam store (in-memory + Postgres-backed)
# ─────────────────────────────────────────────

class AlertDeduplicator:
    """
    Keeps a memory of sent alerts with TTL.
    Production: persist in Redis or Postgres.
    """

    def __init__(self, cooldown_hours: int = 24):
        self.cooldown     = timedelta(hours=cooldown_hours)
        self._sent: dict[str, datetime] = {}

    def _key(self, alert: Alert) -> str:
        return hashlib.md5(f"{alert.severity}|{alert.title}".encode()).hexdigest()

    def should_send(self, alert: Alert) -> tuple[bool, Optional[str]]:
        key       = self._key(alert)
        last_sent = self._sent.get(key)
        if last_sent and (datetime.utcnow() - last_sent) < self.cooldown:
            remaining = self.cooldown - (datetime.utcnow() - last_sent)
            return False, f"Suppressed — cooldown {remaining.seconds//3600}h remaining"
        return True, None

    def mark_sent(self, alert: Alert) -> None:
        self._sent[self._key(alert)] = datetime.utcnow()


# ─────────────────────────────────────────────
# Channel: Teams Webhook
# ─────────────────────────────────────────────

class TeamsNotifier:
    SEVERITY_COLORS = {
        Severity.CRITICAL: "FF0000",
        Severity.HIGH:     "FF6600",
        Severity.MEDIUM:   "FFA500",
        Severity.LOW:      "008000",
    }

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    def send(self, alert: Alert) -> bool:
        color = self.SEVERITY_COLORS.get(alert.severity, "808080")
        payload = {
            "@type":       "MessageCard",
            "@context":    "http://schema.org/extensions",
            "themeColor":  color,
            "summary":     alert.title,
            "sections": [{
                "activityTitle":    f"🚨 [{alert.severity}] {alert.title}",
                "activitySubtitle": f"Run: `{alert.run_id}`",
                "text":             alert.body,
                "facts": [
                    {"name": "Severity",  "value": alert.severity},
                    {"name": "Alert ID",  "value": alert.alert_id},
                    {"name": "Timestamp", "value": datetime.utcnow().isoformat()},
                ],
            }],
        }
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info(f"[Alert] Teams sent: {alert.alert_id}")
            return True
        except Exception as e:
            logger.error(f"[Alert] Teams failed: {e}")
            return False


# ─────────────────────────────────────────────
# Channel: Email (SMTP)
# ─────────────────────────────────────────────

class EmailNotifier:
    def __init__(self, smtp_host: str, smtp_port: int, sender: str,
                 password: str, recipients: list[str]):
        self.smtp_host  = smtp_host
        self.smtp_port  = smtp_port
        self.sender     = sender
        self.password   = password
        self.recipients = recipients

    def send(self, alert: Alert) -> bool:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[CIB FLOW {alert.severity}] {alert.title}"
        msg["From"]    = self.sender
        msg["To"]      = ", ".join(self.recipients)

        html_body = f"""
        <html><body>
        <h2 style="color:#{'cc0000' if alert.severity=='CRITICAL' else 'e65c00'}">
            [{alert.severity}] {alert.title}
        </h2>
        <p><strong>Run ID:</strong> <code>{alert.run_id}</code></p>
        <p><strong>Alert ID:</strong> {alert.alert_id}</p>
        <hr/>
        <pre>{alert.body}</pre>
        <hr/>
        <small>CIB FLOW Multi-Agent System — {datetime.utcnow().isoformat()} UTC</small>
        </body></html>
        """
        msg.attach(MIMEText(html_body, "html"))

        try:
            with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port) as server:
                server.login(self.sender, self.password)
                server.sendmail(self.sender, self.recipients, msg.as_string())
            logger.info(f"[Alert] Email sent: {alert.alert_id}")
            return True
        except Exception as e:
            logger.error(f"[Alert] Email failed: {e}")
            return False


# ─────────────────────────────────────────────
# Alert factory helpers
# ─────────────────────────────────────────────

def _make_alert_id(run_id: str, suffix: str) -> str:
    ts = datetime.utcnow().strftime("%H%M%S")
    h  = hashlib.md5(f"{run_id}{suffix}".encode()).hexdigest()[:6]
    return f"ALT-{ts}-{h}"


def alerts_from_anomalies(
    anomaly: AnomalyOutput,
    channels: list[str],
    min_severity: Severity = Severity.HIGH,
) -> list[Alert]:
    """Convert anomalies → Alerts, filtered by minimum severity."""
    sev_order = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
    min_idx   = sev_order.index(min_severity)
    alerts    = []

    for a in anomaly.anomalies:
        if sev_order.index(a.severity) < min_idx:
            continue
        body = (
            f"Series:        {a.series}\n"
            f"Date:          {a.anomaly_date}\n"
            f"Value:         {a.observed_value:.6f}\n"
            f"Expected:      [{a.expected_range[0]:.6f}, {a.expected_range[1]:.6f}]\n"
            f"Detector:      {a.detector}\n"
            f"Reason:        {a.reason}\n"
            f"Recommendation:{a.recommendation}"
        )
        alerts.append(Alert(
            alert_id = _make_alert_id(anomaly.run_id, f"{a.series}{a.anomaly_date}"),
            run_id   = anomaly.run_id,
            severity = a.severity,
            title    = f"Anomaly detected: {a.series} [{a.severity}]",
            body     = body,
            channels = channels,
        ))
    return alerts


def alerts_from_dq(
    dq: DQOutput,
    channels: list[str],
    min_severity: Severity = Severity.HIGH,
) -> list[Alert]:
    sev_order = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
    min_idx   = sev_order.index(min_severity)
    alerts    = []

    critical_issues = [i for i in dq.issues if sev_order.index(i.severity) >= min_idx]
    if critical_issues:
        body = "\n".join(
            f"[{i.severity}] {i.table}.{i.column or '*'}: {i.detail}"
            for i in critical_issues[:10]
        )
        alerts.append(Alert(
            alert_id = _make_alert_id(dq.run_id, "dq"),
            run_id   = dq.run_id,
            severity = critical_issues[0].severity,
            title    = f"Data Quality issues — score {dq.quality_score:.1%} [{dq.status}]",
            body     = body,
            channels = channels,
        ))
    return alerts


def alerts_from_compliance(
    compliance: ComplianceOutput,
    channels: list[str],
) -> list[Alert]:
    if not compliance.requires_human_approval:
        return []

    failed = [c for c in compliance.checks if not c.passed]
    body   = "\n".join(f"- {c.check_name}: {c.detail}" for c in failed)
    if compliance.approval_ticket:
        body += f"\n\nJira ticket: {compliance.approval_ticket}"

    return [Alert(
        alert_id = _make_alert_id(compliance.run_id, "compliance"),
        run_id   = compliance.run_id,
        severity = Severity.HIGH,
        title    = f"Human approval required — Run {compliance.run_id}",
        body     = body,
        channels = channels,
    )]


# ─────────────────────────────────────────────
# Alerting Agent
# ─────────────────────────────────────────────

class AlertingAgent:
    """
    Usage:
        agent = AlertingAgent(
            teams=TeamsNotifier(webhook_url="https://..."),
            email=EmailNotifier(...),
            active_channels=["teams", "email"],
            min_severity=Severity.HIGH,
        )
        output = agent.run(ctx, dq, anomaly, compliance)
    """

    def __init__(
        self,
        teams:           Optional[TeamsNotifier] = None,
        email:           Optional[EmailNotifier] = None,
        active_channels: list[str]               = ["teams"],
        min_severity:    Severity                = Severity.HIGH,
        cooldown_hours:  int                     = 24,
    ):
        self.teams           = teams
        self.email           = email
        self.active_channels = active_channels
        self.min_severity    = min_severity
        self.dedup           = AlertDeduplicator(cooldown_hours=cooldown_hours)

    def _dispatch(self, alert: Alert) -> bool:
        success = False
        for channel in alert.channels:
            if channel == "teams" and self.teams:
                ok = self.teams.send(alert)
                success = success or ok
            elif channel == "email" and self.email:
                ok = self.email.send(alert)
                success = success or ok
            else:
                logger.warning(f"[Alert] Unknown or unconfigured channel: {channel}")
        return success

    def run(
        self,
        ctx:        RunContext,
        dq:         Optional[DQOutput]          = None,
        anomaly:    Optional[AnomalyOutput]      = None,
        compliance: Optional[ComplianceOutput]   = None,
    ) -> AlertingOutput:

        # Collect all candidate alerts
        candidates: list[Alert] = []
        if dq:
            candidates.extend(alerts_from_dq(dq, self.active_channels, self.min_severity))
        if anomaly:
            candidates.extend(alerts_from_anomalies(anomaly, self.active_channels, self.min_severity))
        if compliance:
            candidates.extend(alerts_from_compliance(compliance, self.active_channels))

        sent:        list[Alert] = []
        suppressed:  int         = 0

        for alert in candidates:
            should_send, reason = self.dedup.should_send(alert)
            if not should_send:
                alert.suppressed          = True
                alert.suppression_reason  = reason
                suppressed               += 1
                logger.info(f"[Alert] Suppressed: {alert.alert_id} — {reason}")
                continue

            ok = self._dispatch(alert)
            if ok:
                alert.sent_at = datetime.utcnow()
                self.dedup.mark_sent(alert)
                sent.append(alert)
                logger.info(f"[Alert] Sent: {alert.alert_id} [{alert.severity}]")

        status = AgentStatus.OK if sent or not candidates else AgentStatus.WARN

        logger.info(
            f"[Alerting] Run={ctx.run_id} | "
            f"Sent={len(sent)} | Suppressed={suppressed}"
        )

        return AlertingOutput(
            run_id            = ctx.run_id,
            status            = status,
            alerts_sent       = sent,
            alerts_suppressed = suppressed,
        )
