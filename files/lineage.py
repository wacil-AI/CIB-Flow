"""
audit/lineage.py
================
Audit & Lineage Agent.
Log chaque run : run_id, données utilisées (hash), versions modèle/prompt,
décisions, approbations — pour audit interne / MRM.
"""

from __future__ import annotations
import json
import logging
from datetime import datetime
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy.orm import Session, declarative_base

from contracts.schemas import RunState

logger = logging.getLogger(__name__)
Base = declarative_base()


# ─────────────────────────────────────────────
# ORM Models
# ─────────────────────────────────────────────

class RunRecord(Base):
    __tablename__ = "polaris_runs"

    id            = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    run_id        = sa.Column(sa.String(64), unique=True, nullable=False, index=True)
    run_date      = sa.Column(sa.Date, nullable=False)
    perimeter     = sa.Column(sa.String(64), nullable=False)
    triggered_by  = sa.Column(sa.String(32), nullable=False)
    status        = sa.Column(sa.String(16), nullable=False)   # OK/WARN/ERROR/ABORTED
    aborted       = sa.Column(sa.Boolean, default=False)
    dry_run       = sa.Column(sa.Boolean, default=False)
    created_at    = sa.Column(sa.DateTime, default=datetime.utcnow)
    finished_at   = sa.Column(sa.DateTime, nullable=True)
    error_summary = sa.Column(sa.Text, nullable=True)


class AgentAuditRecord(Base):
    __tablename__ = "polaris_agent_audits"

    id             = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    run_id         = sa.Column(sa.String(64), sa.ForeignKey("polaris_runs.run_id"), nullable=False, index=True)
    agent_name     = sa.Column(sa.String(64), nullable=False)
    status         = sa.Column(sa.String(16), nullable=False)
    data_hash      = sa.Column(sa.String(64), nullable=True)    # SHA256 inputs
    model_version  = sa.Column(sa.String(64), nullable=True)
    prompt_version = sa.Column(sa.String(64), nullable=True)
    output_summary = sa.Column(sa.JSON, nullable=True)
    duration_ms    = sa.Column(sa.Integer, nullable=True)
    recorded_at    = sa.Column(sa.DateTime, default=datetime.utcnow)


class ApprovalRecord(Base):
    __tablename__ = "polaris_approvals"

    id             = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    run_id         = sa.Column(sa.String(64), sa.ForeignKey("polaris_runs.run_id"), nullable=False, index=True)
    ticket_id      = sa.Column(sa.String(64), nullable=True)
    requested_at   = sa.Column(sa.DateTime, default=datetime.utcnow)
    approved_by    = sa.Column(sa.String(128), nullable=True)
    approved_at    = sa.Column(sa.DateTime, nullable=True)
    decision       = sa.Column(sa.String(16), nullable=True)    # "approved" | "rejected"
    comment        = sa.Column(sa.Text, nullable=True)


# ─────────────────────────────────────────────
# Lineage Manager
# ─────────────────────────────────────────────

class LineageManager:
    """
    Interface principale pour écrire et lire l'audit lineage.
    Usage:
        lm = LineageManager(engine)
        lm.init_db()
        lm.start_run(state)
        lm.log_agent(run_id, "ingestion", status, hash, ...)
        lm.finish_run(state)
    """

    def __init__(self, engine: sa.Engine):
        self.engine = engine

    def init_db(self) -> None:
        """Créer les tables si inexistantes."""
        Base.metadata.create_all(self.engine)
        logger.info("Audit DB initialized.")

    def start_run(self, state: RunState) -> None:
        ctx = state.context
        with Session(self.engine) as session:
            existing = session.query(RunRecord).filter_by(run_id=ctx.run_id).first()
            if existing:
                logger.warning(f"Run {ctx.run_id} already exists in audit store — skipping insert.")
                return
            record = RunRecord(
                run_id       = ctx.run_id,
                run_date     = ctx.run_date,
                perimeter    = ctx.perimeter,
                triggered_by = ctx.triggered_by,
                status       = "RUNNING",
                dry_run      = ctx.dry_run,
            )
            session.add(record)
            session.commit()
            logger.info(f"[Lineage] Run started: {ctx.run_id}")

    def log_agent(
        self,
        run_id:         str,
        agent_name:     str,
        status:         str,
        data_hash:      Optional[str]  = None,
        model_version:  Optional[str]  = None,
        prompt_version: Optional[str]  = None,
        output_summary: Optional[Any]  = None,
        duration_ms:    Optional[int]  = None,
    ) -> None:
        with Session(self.engine) as session:
            record = AgentAuditRecord(
                run_id         = run_id,
                agent_name     = agent_name,
                status         = status,
                data_hash      = data_hash,
                model_version  = model_version,
                prompt_version = prompt_version,
                output_summary = output_summary,
                duration_ms    = duration_ms,
            )
            session.add(record)
            session.commit()
            logger.info(f"[Lineage] Agent logged: {agent_name} → {status} (run={run_id})")

    def log_approval_request(self, run_id: str, ticket_id: Optional[str]) -> None:
        with Session(self.engine) as session:
            record = ApprovalRecord(run_id=run_id, ticket_id=ticket_id)
            session.add(record)
            session.commit()
            logger.info(f"[Lineage] Approval requested for {run_id}, ticket={ticket_id}")

    def update_approval(
        self,
        run_id:      str,
        decision:    str,
        approved_by: str,
        comment:     Optional[str] = None,
    ) -> None:
        with Session(self.engine) as session:
            record = (
                session.query(ApprovalRecord)
                .filter_by(run_id=run_id)
                .order_by(ApprovalRecord.id.desc())
                .first()
            )
            if record:
                record.decision    = decision
                record.approved_by = approved_by
                record.approved_at = datetime.utcnow()
                record.comment     = comment
                session.commit()
                logger.info(f"[Lineage] Approval updated: {run_id} → {decision} by {approved_by}")

    def finish_run(self, state: RunState, final_status: str) -> None:
        with Session(self.engine) as session:
            record = session.query(RunRecord).filter_by(run_id=state.context.run_id).first()
            if record:
                record.status       = final_status
                record.aborted      = state.aborted
                record.finished_at  = datetime.utcnow()
                record.error_summary = "; ".join(state.errors) if state.errors else None
                session.commit()
                logger.info(f"[Lineage] Run finished: {state.context.run_id} → {final_status}")

    def get_run_history(self, limit: int = 50) -> list[dict]:
        with Session(self.engine) as session:
            rows = (
                session.query(RunRecord)
                .order_by(RunRecord.created_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "run_id":      r.run_id,
                    "run_date":    str(r.run_date),
                    "perimeter":   r.perimeter,
                    "status":      r.status,
                    "finished_at": str(r.finished_at),
                }
                for r in rows
            ]
