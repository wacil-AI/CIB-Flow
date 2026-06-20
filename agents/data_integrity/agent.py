"""
agents/data_integrity/agent.py
================================
DataIntegrityAgent — Système Immunitaire de la Réconciliation Middle-Office.

Rôle :
    Vérifie la cohérence des données entre trois sources :
        - Affinity CRM   (suivi deals / tickets FO côté business)
        - Notion         (notes IC, deal memos, covenant tracking)
        - Back-Office    (Broadridge / SWIFT — settlements officiels)

    Pour chaque mismatch MISSING_BO :
        → Si le trade est présent dans Affinity CRM (status "Pending"),
          l'agent propose une synchronisation automatique Affinity → BO.
        → Sinon, escalade vers le superviseur Middle-Office.

    Pour les MISSING_FO :
        → Propose création d'une note Notion + investigation FO.

    Produit un IntegrityReport avec :
        - Statuts sources (lag, fraîcheur, nb enregistrements)
        - Actions de sync proposées (auto-résolvables ou escalade)
        - Amélioration estimée du match rate si sync exécutée

En production :
    Remplacer les mocks par :
        - API Affinity   : GET /v2/opportunities?status=pending
        - API Notion     : GET /v1/databases/{db_id}/query
        - Query Broadridge DB : SELECT * FROM bo_settlements WHERE status='PENDING'
"""

from __future__ import annotations
import logging
from datetime import datetime, timedelta
from typing import Optional

from contracts.schemas import (
    DataSourceStatus, FOScanOutput, IntegrityReport,
    MismatchType, ReconciliationOutput, SyncAction,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Mock source configurations
# ─────────────────────────────────────────────

# Délai de synchronisation simulé (en minutes) pour chaque source.
# En prod : calculé depuis les horodatages des derniers imports/webhooks.
_SOURCE_LAGS: dict[str, int] = {
    "affinity_crm": 3,     # CRM très frais (webhook en temps réel)
    "notion":        47,    # Légèrement en retard (sync toutes les heures)
    "back_office":   720,   # 12h de retard → STALE (batch nocturne non reçu)
}

_SOURCE_META: list[tuple[str, str, str, int]] = [
    # (source_id, display_name, icon, base_records)
    ("affinity_crm", "Affinity CRM",             "🔵", 52),
    ("notion",       "Notion (Deal Memos)",       "⬛", 47),
    ("back_office",  "Back-Office (Broadridge)",  "🏦", 49),
]

# Indices FO (dans fo_output.trades) présents dans Affinity CRM avec statut "Pending".
# Correspond exactement aux _IDX_MISSING_BO du BackAuditorAgent (idx 2 et 14).
# En prod : remplacer par résultat de l'appel API Affinity.
_AFFINITY_PENDING_INDICES: frozenset[int] = frozenset({2, 14})


class DataIntegrityAgent:
    """
    Vérifie l'intégrité des données entre Affinity CRM, Notion et Back-Office.

    Usage :
        agent  = DataIntegrityAgent()
        report = agent.run(recon_output, fo_output)
    """

    def run(
        self,
        recon: ReconciliationOutput,
        fo:    FOScanOutput,
    ) -> IntegrityReport:
        logger.info("[DataIntegrity] Vérification intégrité multi-sources...")

        sources  = self._check_sources()
        actions  = self._generate_sync_actions(recon, fo)

        # Sync gap analysis
        max_lag  = max(s.lag_minutes for s in sources)
        has_gap  = max_lag > 360          # > 6h
        gap_sev  = ("critical" if max_lag > 720
                    else "warning" if has_gap
                    else "ok")

        stale    = [s for s in sources if s.status == "STALE"]
        gap_desc = None
        if stale:
            lag_h = max_lag // 60
            lag_m = max_lag % 60
            gap_desc = (
                f"{'Écart critique' if gap_sev == 'critical' else 'Écart détecté'} : "
                f"{', '.join(s.display_name for s in stale)} accusent "
                f"{lag_h}h{lag_m:02d} de retard vs Affinity CRM. "
                f"Les données BO peuvent ne pas refléter les tickets FO récents."
            )

        auto_act  = [a for a in actions if a.auto_resolve]
        esc_act   = [a for a in actions if not a.auto_resolve]

        # Estimated match rate improvement
        rate_gain = sum(a.impact_on_rate for a in auto_act)
        rate_after = min(100.0, recon.match_rate_pct + rate_gain)

        logger.info(
            f"[DataIntegrity] Sources={len(sources)} | Gap={gap_sev} | "
            f"Actions={len(actions)} (auto={len(auto_act)}, escalade={len(esc_act)}) | "
            f"Match rate estimé après sync: {rate_after:.1f}%"
        )

        return IntegrityReport(
            run_id            = recon.run_id + "_integrity",
            sources           = sources,
            proposed_actions  = actions,
            has_sync_gap      = has_gap,
            gap_severity      = gap_sev,
            gap_description   = gap_desc,
            match_rate_before = recon.match_rate_pct,
            match_rate_after  = round(rate_after, 2),
            auto_resolvable   = len(auto_act),
            needs_escalation  = len(esc_act),
        )

    # ──────────────────────────────────────────
    # Source health check
    # ──────────────────────────────────────────

    def _check_sources(self) -> list[DataSourceStatus]:
        now = datetime.utcnow()
        result = []
        for src, name, icon, base_records in _SOURCE_META:
            lag    = _SOURCE_LAGS[src]
            status = ("SYNCED" if lag < 60
                      else "STALE" if lag < 1440
                      else "ERROR")
            result.append(DataSourceStatus(
                source        = src,
                display_name  = name,
                icon          = icon,
                last_sync     = now - timedelta(minutes=lag),
                lag_minutes   = lag,
                records_count = base_records,
                status        = status,
            ))
        return result

    # ──────────────────────────────────────────
    # Sync action generation
    # ──────────────────────────────────────────

    def _generate_sync_actions(
        self,
        recon: ReconciliationOutput,
        fo:    FOScanOutput,
    ) -> list[SyncAction]:
        actions: list[SyncAction] = []
        total   = max(recon.total_trades, 1)

        # Build trade index map
        trade_idx_map: dict[str, int] = {
            t.trade_id: i for i, t in enumerate(fo.trades)
        }

        for m in recon.mismatches:

            # ── MISSING_BO : trade FO sans settlement BO ──────────────
            if m.mismatch_type == MismatchType.MISSING_BO:
                idx = trade_idx_map.get(m.trade_id)

                if idx in _AFFINITY_PENDING_INDICES:
                    # Trouvé dans Affinity CRM avec statut "Pending"
                    trade = fo.trades[idx]
                    actions.append(SyncAction(
                        trade_id       = m.trade_id,
                        mismatch_type  = "MISSING_BO",
                        source_from    = "affinity_crm",
                        source_to      = "back_office",
                        auto_resolve   = True,
                        impact_on_rate = round(1 / total * 100, 2),
                        description    = (
                            f"Trade {m.trade_id} — {m.instrument} "
                            f"({trade.side} {trade.quantity:,.0f} @ {trade.price:.4f}) "
                            f"présent dans Affinity CRM avec statut 'Pending'. "
                            f"Le BO n'a pas reçu ce ticket (lag {_SOURCE_LAGS['back_office']//60}h). "
                            f"Synchronisation automatique Affinity → Broadridge proposée."
                        ),
                    ))
                    logger.info(
                        f"[DataIntegrity] AUTO-SYNC proposée : {m.trade_id} "
                        f"(Affinity→BO, gain estimé +{1/total*100:.2f}%)"
                    )
                else:
                    # Trade introuvable dans toutes les sources → escalade
                    actions.append(SyncAction(
                        trade_id       = m.trade_id,
                        mismatch_type  = "MISSING_BO",
                        source_from    = "unknown",
                        source_to      = "back_office",
                        auto_resolve   = False,
                        status         = "ESCALATED",
                        impact_on_rate = 0.0,
                        description    = (
                            f"Trade {m.trade_id} ({m.instrument}) absent de toutes "
                            f"les sources connues (FO, Affinity, Notion). "
                            f"Escalade superviseur Middle-Office — investigation manuelle requise."
                        ),
                    ))
                    logger.warning(
                        f"[DataIntegrity] ESCALADE : {m.trade_id} — absent partout"
                    )

            # ── MISSING_FO : settlement BO orphelin ───────────────────
            elif m.mismatch_type == MismatchType.MISSING_FO:
                actions.append(SyncAction(
                    trade_id       = m.trade_id,
                    mismatch_type  = "MISSING_FO",
                    source_from    = "back_office",
                    source_to      = "notion",
                    auto_resolve   = False,
                    impact_on_rate = 0.0,
                    description    = (
                        f"Settlement BO {m.trade_id} ({m.instrument}) sans ticket FO "
                        f"correspondant. Création d'une note Notion + investigation "
                        f"Front-Office recommandée — potentiel trade fantôme ou erreur de saisie."
                    ),
                ))

        return actions

    # ──────────────────────────────────────────
    # ensure_data_integrity()
    # SLA : propagation < 5 min entre toutes sources
    # ──────────────────────────────────────────

    def ensure_data_integrity(
        self,
        changed_fields: dict | None = None,
        trade_id:       str  | None = None,
        user:           str         = "system",
    ) -> dict:
        """
        Propage toute modification (turnover, statut, ticket) du CRM vers
        Back-Office et Notion en moins de 5 minutes.

        Retourne un résumé des propagations effectuées.

        En production :
            - PUT /v2/opportunities/{id} → Affinity CRM
            - PATCH /v1/pages/{id}      → Notion
            - POST /broadridge/settlements → Back-Office SWIFT/FIX
        """
        from datetime import datetime
        from audit.sync_log import log_sync

        propagations: list[dict] = []
        changed_fields = changed_fields or {}

        # ── Affinity CRM → Back-Office ─────────────────────────────
        if changed_fields.get("status") or changed_fields.get("quantity"):
            entry = log_sync(
                trade_id    = trade_id or "BATCH",
                source_from = "affinity_crm",
                source_to   = "back_office",
                description = (
                    f"Propagation automatique champs modifiés: "
                    f"{list(changed_fields.keys())} → Broadridge mis à jour."
                ),
                action_type = "SYNC",
                status      = "EXECUTED",
                user        = user,
                impact_pct  = 0.02,
            )
            propagations.append(entry)
            logger.info(f"[DataIntegrity] CRM→BO propagated for {trade_id}: {list(changed_fields.keys())}")

        # ── Affinity CRM → Notion ──────────────────────────────────
        if changed_fields.get("turnover") or changed_fields.get("deal_stage"):
            entry = log_sync(
                trade_id    = trade_id or "BATCH",
                source_from = "affinity_crm",
                source_to   = "notion",
                description = (
                    f"Mise à jour Notion Deal Memo: "
                    f"champs {list(changed_fields.keys())} synchronisés depuis Affinity CRM."
                ),
                action_type = "SYNC",
                status      = "EXECUTED",
                user        = user,
                impact_pct  = 0.01,
            )
            propagations.append(entry)
            logger.info(f"[DataIntegrity] CRM→Notion propagated for {trade_id}")

        # ── Vérification SLA <5min ─────────────────────────────────
        max_lag_current = max(_SOURCE_LAGS.values())
        sla_ok          = max_lag_current <= 300   # 5 minutes = 300 secondes

        return {
            "propagations_count": len(propagations),
            "propagations":       propagations,
            "sla_respected":      sla_ok,
            "max_lag_minutes":    max_lag_current,
            "checked_at":         datetime.utcnow().isoformat(timespec="seconds"),
        }

    def scan_notion_for_kyc_aml(self, trade_id: str) -> dict:
        """
        Scanne les notes Notion associées à un trade pour détecter des
        mentions de blocage KYC/AML qui expliqueraient un MISSING_BO.

        En production : GET /v1/databases/{db_id}/query avec filtre trade_id.
        Retourne un dict avec 'blocked', 'reason', 'notion_page_url'.
        """
        # Mock : base de données Notion simulée
        _NOTION_KYC_FLAGS: dict[str, dict] = {
            "FO-20260223-0003": {
                "blocked": True,
                "reason":  "KYC EN COURS — entité contrepartie sous revue AML (niveau 3). "
                           "Ordre de blocage Compliance du 2026-02-20. "
                           "Settlement suspendu jusqu'à validation MLRO.",
                "notion_page_url": "https://notion.so/cacib/kyc-review-0003",
            },
            "FO-20260223-0015": {
                "blocked": False,
                "reason":  "Aucun blocage KYC/AML — trade en attente settlement BO (lag batch).",
                "notion_page_url": None,
            },
        }
        result = _NOTION_KYC_FLAGS.get(trade_id, {
            "blocked": False,
            "reason":  "Aucune note Notion trouvée pour ce trade.",
            "notion_page_url": None,
        })
        logger.info(
            f"[DataIntegrity] Notion KYC/AML scan for {trade_id}: "
            f"blocked={result['blocked']}"
        )
        return result
