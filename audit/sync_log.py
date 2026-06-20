"""
audit/sync_log.py
==================
Journal persistant des actions de nettoyage / synchronisation
effectuées par le DataIntegrityAgent ou l'utilisateur via le dashboard.

Stockage : JSON local (audit/sync_actions.json).
En production : remplacer par INSERT INTO audit.sync_actions (PostgreSQL).

Format d'une entrée :
    {
        "timestamp":   "2026-02-22T14:32:11",
        "trade_id":    "FO-20260222-0003",
        "source_from": "affinity_crm",
        "source_to":   "back_office",
        "action_type": "SYNC",           # SYNC | ESCALATE | REJECT | NOTE
        "description": "...",
        "status":      "EXECUTED",
        "user":        "agent",          # "agent" | "user:<prénom>"
        "impact_pct":  0.04,             # amélioration match rate estimée
    }
"""

from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path

LOG_PATH = Path("audit/sync_actions.json")


def load_log() -> list[dict]:
    """Charge l'historique complet depuis le fichier JSON."""
    if LOG_PATH.exists():
        try:
            return json.loads(LOG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
    return []


def append_entry(entry: dict) -> None:
    """Ajoute une entrée au journal et sauvegarde."""
    log = load_log()
    log.append(entry)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text(
        json.dumps(log, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def log_sync(
    trade_id:    str,
    source_from: str,
    source_to:   str,
    description: str,
    action_type: str = "SYNC",
    status:      str = "EXECUTED",
    user:        str = "agent",
    impact_pct:  float = 0.0,
) -> dict:
    """Enregistre une action de synchronisation et retourne l'entrée créée."""
    entry = {
        "timestamp":   datetime.now().isoformat(timespec="seconds"),
        "trade_id":    trade_id,
        "source_from": source_from,
        "source_to":   source_to,
        "action_type": action_type,
        "description": description,
        "status":      status,
        "user":        user,
        "impact_pct":  impact_pct,
    }
    append_entry(entry)
    return entry


def log_escalation(trade_id: str, description: str, user: str = "agent") -> dict:
    return log_sync(
        trade_id=trade_id,
        source_from="unknown",
        source_to="supervisor",
        description=description,
        action_type="ESCALATE",
        status="ESCALATED",
        user=user,
    )


def log_rejection(trade_id: str, description: str, user: str = "user") -> dict:
    return log_sync(
        trade_id=trade_id,
        source_from="proposed",
        source_to="rejected",
        description=description,
        action_type="REJECT",
        status="REJECTED",
        user=user,
    )
