"""
agents/back_auditor/agent.py
=============================
Agent B — Back-Auditor (CA-CIB Middle-Office Reconciliation).

Role : Interroge la base de données de règlement-livraison BO
       et retourne les enregistrements Settlement validés.

Sources réelles possibles :
    - Murex Back-Office
    - Broadridge (ex-SunGard)
    - SWIFT MT54x / ISO 20022
    - Euroclear / Clearstream
    - DTCC

Injections de mismatches contrôlées pour la démo :
    - 3 écarts de prix (arrondi ou manipulation)
    - 2 écarts de quantité
    - 2 trades FO sans enregistrement BO (MISSING_BO)
    - 1 enregistrement BO orphelin (MISSING_FO)
"""

from __future__ import annotations
import logging
import random
from datetime import date, timedelta

import numpy as np

from contracts.schemas import (
    AgentStatus, BOAuditOutput, FOScanOutput, Settlement, RunContext,
)

logger = logging.getLogger(__name__)

# Indices des trades FO qui auront des anomalies injectées
_IDX_PRICE_MISMATCH    = [3, 11, 27]   # Ecarts de prix
_IDX_QTY_MISMATCH      = [7, 19]        # Ecarts de quantité
_IDX_MISSING_BO        = [2, 14]        # Trades FO sans BO
_ORPHAN_BO_COUNT       = 1              # Enregistrements BO sans FO


class BackAuditorAgent:
    """
    Interroge le système BO et retourne les settlements.

    Usage:
        agent  = BackAuditorAgent()
        output = agent.run(ctx, fo_output)
    """

    def __init__(self, seed: int = 99):
        self.seed = seed

    def run(self, ctx: RunContext, fo_output: FOScanOutput) -> BOAuditOutput:
        logger.info(f"[BackAuditor] Interrogation BO pour {ctx.run_date} "
                    f"({fo_output.total_trades} trades FO à vérifier)...")
        try:
            settlements = self._build_settlements(fo_output)
            logger.info(f"[BackAuditor] ✓ {len(settlements)} enregistrements BO récupérés")
            return BOAuditOutput(
                run_id           = ctx.run_id,
                status           = AgentStatus.OK,
                total_settlements= len(settlements),
                settlements      = settlements,
            )
        except Exception as e:
            logger.error(f"[BackAuditor] ✗ Erreur: {e}")
            return BOAuditOutput(
                run_id           = ctx.run_id,
                status           = AgentStatus.ERROR,
                total_settlements= 0,
                settlements      = [],
            )

    def _build_settlements(self, fo_output: FOScanOutput) -> list[Settlement]:
        """
        Construit les enregistrements BO à partir des trades FO,
        avec injection contrôlée de mismatches.

        Remplacer par :
            pd.read_sql("SELECT * FROM bo_settlements WHERE settlement_date=:d", engine)
        """
        random.seed(self.seed)
        np.random.seed(self.seed)

        settlements = []

        for idx, trade in enumerate(fo_output.trades):

            # Trades FO sans enregistrement BO (MISSING_BO)
            if idx in _IDX_MISSING_BO:
                logger.debug(f"[BackAuditor] Injection MISSING_BO → {trade.trade_id}")
                continue

            # Prix identique par défaut
            settled_price = trade.price
            settled_qty   = trade.quantity

            # Injection écart de prix
            if idx in _IDX_PRICE_MISMATCH:
                # Ecart typique : arrondi différent ou mauvais tick
                offset = random.choice([0.05, -0.03, 0.12, -0.08])
                settled_price = round(trade.price + offset, 4)
                logger.debug(f"[BackAuditor] Injection PRICE_MISMATCH → {trade.trade_id} "
                             f"(FO={trade.price}, BO={settled_price})")

            # Injection écart de quantité
            if idx in _IDX_QTY_MISMATCH:
                # Ecart typique : faute de saisie ou lot erroné
                settled_qty = trade.quantity + random.choice([-100, 100, -500, 500])
                logger.debug(f"[BackAuditor] Injection QTY_MISMATCH → {trade.trade_id} "
                             f"(FO={trade.quantity}, BO={settled_qty})")

            settlements.append(Settlement(
                trade_id         = trade.trade_id,
                instrument       = trade.instrument,
                settled_quantity = settled_qty,
                settled_price    = settled_price,
                currency         = trade.currency,
                settlement_date  = trade.value_date,
                status           = "MATCHED" if (
                    idx not in _IDX_PRICE_MISMATCH and
                    idx not in _IDX_QTY_MISMATCH
                ) else "PENDING",
            ))

        # Enregistrements BO orphelins (trade BO sans FO correspondant)
        for i in range(_ORPHAN_BO_COUNT):
            settlements.append(Settlement(
                trade_id         = f"BO-ORPHAN-{str(i+1).zfill(3)}",
                instrument       = "BNP.PA",
                settled_quantity = 1000.0,
                settled_price    = 63.50,
                currency         = "EUR",
                settlement_date  = fo_output.trade_date + timedelta(days=2),
                status           = "PENDING",
            ))
            logger.debug(f"[BackAuditor] Injection MISSING_FO → BO-ORPHAN-{str(i+1).zfill(3)}")

        return settlements
