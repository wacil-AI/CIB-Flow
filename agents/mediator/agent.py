"""
agents/mediator/agent.py
=========================
Agent C — Mediator (CA-CIB Middle-Office Reconciliation).

Role : Compare les tickets FO avec les enregistrements BO,
       identifie les mismatches et les classe par sévérité.

Logique de réconciliation :
    1. Jointure FO ↔ BO sur trade_id
    2. Détection MISSING_BO  : trade FO sans settlement BO
    3. Détection MISSING_FO  : settlement BO orphelin
    4. Détection PRICE       : |prix_FO - prix_BO| > tolérance (bps)
    5. Détection QUANTITY    : |qte_FO - qte_BO| > tolérance (%)

Classification sévérité :
    CRITICAL  → MISSING_BO  ou écart quantité > 1%
    HIGH      → écart prix  > 50 bps  ou MISSING_FO
    MEDIUM    → écart prix  entre 5 et 50 bps
    LOW       → écart prix  < 5 bps (tolérance arrondi)
"""

from __future__ import annotations
import logging
from datetime import datetime

from contracts.schemas import (
    AgentStatus, BOAuditOutput, FOScanOutput,
    Mismatch, MismatchType, ReconciliationOutput,
    RunContext, Severity, Trade, Settlement,
)

logger = logging.getLogger(__name__)

# Seuils de tolérance
PRICE_TOLERANCE_BPS  = 5.0    # < 5 bps → LOW / ignoré selon politique
PRICE_HIGH_BPS       = 50.0   # > 50 bps → HIGH
QTY_TOLERANCE_PCT    = 0.001  # 0.1% écart quantité → MEDIUM
QTY_CRITICAL_PCT     = 0.01   # 1% écart quantité → CRITICAL


class MediatorAgent:
    """
    Réconcilie FO vs BO et produit un rapport de mismatches.

    Usage:
        agent  = MediatorAgent()
        output = agent.run(ctx, fo_output, bo_output)
    """

    def __init__(
        self,
        price_tolerance_bps: float = PRICE_TOLERANCE_BPS,
        qty_tolerance_pct:   float = QTY_TOLERANCE_PCT,
    ):
        self.price_tol_bps = price_tolerance_bps
        self.qty_tol_pct   = qty_tolerance_pct

    def run(
        self,
        ctx:       RunContext,
        fo_output: FOScanOutput,
        bo_output: BOAuditOutput,
    ) -> ReconciliationOutput:

        logger.info(f"[Mediator] Réconciliation : {fo_output.total_trades} trades FO "
                    f"↔ {bo_output.total_settlements} settlements BO")

        mismatches: list[Mismatch] = []

        fo_by_id: dict[str, Trade]      = {t.trade_id: t for t in fo_output.trades}
        bo_by_id: dict[str, Settlement] = {s.trade_id: s for s in bo_output.settlements}

        fo_ids = set(fo_by_id.keys())
        bo_ids = set(bo_by_id.keys())

        # ── 1. Trades FO sans settlement BO (MISSING_BO) ──────
        for tid in fo_ids - bo_ids:
            trade = fo_by_id[tid]
            m = Mismatch(
                trade_id      = tid,
                instrument    = trade.instrument,
                desk          = trade.desk,
                mismatch_type = MismatchType.MISSING_BO,
                severity      = Severity.CRITICAL,
                description   = (f"Trade {tid} ({trade.instrument} · {trade.side} "
                                 f"{trade.quantity:,.0f} @ {trade.price}) "
                                 f"absent du système BO — règlement à risque."),
            )
            mismatches.append(m)
            logger.warning(f"[Mediator] ✗ MISSING_BO CRITICAL → {tid}")

        # ── 2. Settlements BO orphelins (MISSING_FO) ──────────
        for tid in bo_ids - fo_ids:
            sett = bo_by_id[tid]
            m = Mismatch(
                trade_id      = tid,
                instrument    = sett.instrument,
                desk          = "UNKNOWN",
                mismatch_type = MismatchType.MISSING_FO,
                severity      = Severity.HIGH,
                description   = (f"Settlement BO {tid} ({sett.instrument} · "
                                 f"{sett.settled_quantity:,.0f} @ {sett.settled_price}) "
                                 f"sans ticket FO correspondant — potentiel trade fantôme."),
            )
            mismatches.append(m)
            logger.warning(f"[Mediator] ✗ MISSING_FO HIGH → {tid}")

        # ── 3. Comparaison FO ↔ BO sur les trades communs ─────
        matched = 0
        for tid in fo_ids & bo_ids:
            trade = fo_by_id[tid]
            sett  = bo_by_id[tid]
            trade_mismatches = []

            # Prix
            price_delta     = abs(trade.price - sett.settled_price)
            price_delta_bps = (price_delta / trade.price) * 10_000 if trade.price else 0

            if price_delta_bps >= self.price_tol_bps:
                severity = (Severity.HIGH   if price_delta_bps >= PRICE_HIGH_BPS
                            else Severity.MEDIUM if price_delta_bps >= self.price_tol_bps
                            else Severity.LOW)
                m = Mismatch(
                    trade_id      = tid,
                    instrument    = trade.instrument,
                    desk          = trade.desk,
                    mismatch_type = MismatchType.PRICE,
                    fo_value      = trade.price,
                    bo_value      = sett.settled_price,
                    delta         = round(trade.price - sett.settled_price, 6),
                    delta_pct     = round(price_delta_bps, 2),
                    severity      = severity,
                    description   = (f"Ecart prix {trade.instrument}: "
                                     f"FO={trade.price} vs BO={sett.settled_price} "
                                     f"({price_delta_bps:.1f} bps)"),
                )
                trade_mismatches.append(m)

            # Quantité
            qty_delta     = abs(trade.quantity - sett.settled_quantity)
            qty_delta_pct = qty_delta / trade.quantity if trade.quantity else 0

            if qty_delta_pct > QTY_TOLERANCE_PCT:
                severity = (Severity.CRITICAL if qty_delta_pct >= QTY_CRITICAL_PCT
                            else Severity.MEDIUM)
                m = Mismatch(
                    trade_id      = tid,
                    instrument    = trade.instrument,
                    desk          = trade.desk,
                    mismatch_type = MismatchType.QUANTITY,
                    fo_value      = trade.quantity,
                    bo_value      = sett.settled_quantity,
                    delta         = trade.quantity - sett.settled_quantity,
                    delta_pct     = round(qty_delta_pct * 100, 4),
                    severity      = severity,
                    description   = (f"Ecart quantité {trade.instrument}: "
                                     f"FO={trade.quantity:,.0f} vs BO={sett.settled_quantity:,.0f} "
                                     f"(Δ={trade.quantity - sett.settled_quantity:+,.0f})"),
                )
                trade_mismatches.append(m)

            if trade_mismatches:
                mismatches.extend(trade_mismatches)
                for mm in trade_mismatches:
                    logger.warning(f"[Mediator] ✗ {mm.mismatch_type} {mm.severity} → {tid}")
            else:
                matched += 1

        # ── Summary ───────────────────────────────────────────
        critical_count = sum(1 for m in mismatches if m.severity == Severity.CRITICAL)
        high_count     = sum(1 for m in mismatches if m.severity == Severity.HIGH)
        match_rate     = round(matched / fo_output.total_trades * 100, 2) if fo_output.total_trades else 0
        status         = (AgentStatus.NEEDS_APPROVAL if critical_count > 0
                          else AgentStatus.WARN if mismatches else AgentStatus.OK)

        logger.info(f"[Mediator] Run={ctx.run_id} | Trades={fo_output.total_trades} | "
                    f"Matched={matched} | Mismatches={len(mismatches)} | "
                    f"Critical={critical_count} | Match rate={match_rate}%")

        return ReconciliationOutput(
            run_id         = ctx.run_id,
            status         = status,
            trade_date     = fo_output.trade_date,
            total_trades   = fo_output.total_trades,
            matched        = matched,
            mismatches     = mismatches,
            critical_count = critical_count,
            high_count     = high_count,
            match_rate_pct = match_rate,
        )
