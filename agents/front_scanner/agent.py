"""
agents/front_scanner/agent.py
==============================
Agent A — Front-Scanner (CA-CIB Middle-Office Reconciliation).

Role : Lit les tickets de trading saisis par le Front-Office
       et les normalise en objets Trade validés.

Sources réelles possibles :
    - Murex MX.3 (API REST ou export DB)
    - Calypso, Summit, ION Trading
    - Bloomberg TOMS
    - Fichier CSV d'export de saisie intraday

Pour l'instant : mock data réaliste avec anomalies injectées.
"""

from __future__ import annotations
import logging
import random
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import numpy as np

from contracts.schemas import (
    AgentStatus, FOScanOutput, Trade, RunContext, Severity,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Référentiels instruments CA-CIB style
# ─────────────────────────────────────────────

INSTRUMENTS = {
    "BNP.PA":   {"isin": "FR0000131104", "currency": "EUR", "desk": "EQUITY_FLOW"},
    "ACA.PA":   {"isin": "FR0000045072", "currency": "EUR", "desk": "EQUITY_FLOW"},
    "SG.PA":    {"isin": "FR0000130809", "currency": "EUR", "desk": "EQUITY_FLOW"},
    "OAT_2034": {"isin": "FR0010171975", "currency": "EUR", "desk": "RATES_DESK"},
    "BUND_2032":{"isin": "DE0001102309", "currency": "EUR", "desk": "RATES_DESK"},
    "EUR/USD":  {"isin": None,           "currency": "USD", "desk": "FX_DESK"},
    "EUR/GBP":  {"isin": None,           "currency": "GBP", "desk": "FX_DESK"},
    "LVMH.PA":  {"isin": "FR0000121014", "currency": "EUR", "desk": "EQUITY_FLOW"},
}

TRADERS = [
    "Dupont_M", "Martin_S", "Bernard_L", "Petit_A",
    "Robert_C", "Leroy_F",  "Moreau_N", "Simon_E",
]

COUNTERPARTIES = [
    "GOLDMAN_SACHS", "JP_MORGAN", "DEUTSCHE_BANK",
    "BARCLAYS", "SOCIETE_GEN", "BNP_PARIBAS", "HSBC",
]

BASE_PRICES = {
    "BNP.PA": 63.42, "ACA.PA": 13.85, "SG.PA": 26.71,
    "OAT_2034": 98.45, "BUND_2032": 102.15,
    "EUR/USD": 1.0823, "EUR/GBP": 0.8412,
    "LVMH.PA": 592.30,
}


# ─────────────────────────────────────────────
# Front-Scanner Agent
# ─────────────────────────────────────────────

class FrontScannerAgent:
    """
    Scanne les tickets FO et retourne une liste de Trade validés.

    Usage:
        agent  = FrontScannerAgent(n_trades=50)
        output = agent.run(ctx)
    """

    def __init__(self, n_trades: int = 50, seed: int = 42):
        self.n_trades = n_trades
        self.seed     = seed

    def run(self, ctx: RunContext) -> FOScanOutput:
        logger.info(f"[FrontScanner] Scanning FO tickets for {ctx.run_date}...")
        try:
            trades = self._generate_trades(ctx.run_date)
            logger.info(f"[FrontScanner] ✓ {len(trades)} tickets FO chargés (desk: EQUITY/RATES/FX)")
            return FOScanOutput(
                run_id      = ctx.run_id,
                status      = AgentStatus.OK,
                trade_date  = ctx.run_date,
                total_trades= len(trades),
                trades      = trades,
            )
        except Exception as e:
            logger.error(f"[FrontScanner] ✗ Erreur: {e}")
            return FOScanOutput(
                run_id      = ctx.run_id,
                status      = AgentStatus.ERROR,
                trade_date  = ctx.run_date,
                total_trades= 0,
                trades      = [],
            )

    def _generate_trades(self, trade_date: date) -> list[Trade]:
        """
        Génère des tickets FO mock réalistes.
        Remplacer par : pd.read_sql("SELECT * FROM fo_trades WHERE trade_date=:d", engine)
        """
        random.seed(self.seed)
        np.random.seed(self.seed)

        instruments = list(INSTRUMENTS.keys())
        trades = []

        for i in range(self.n_trades):
            instr    = random.choice(instruments)
            meta     = INSTRUMENTS[instr]
            base_px  = BASE_PRICES[instr]
            price    = round(base_px * (1 + np.random.normal(0, 0.002)), 4)
            qty      = round(random.choice([100, 500, 1000, 5000, 10000, 50000]) * random.uniform(0.8, 1.2))
            side     = random.choice(["BUY", "SELL"])
            vdate    = trade_date + timedelta(days=2)  # T+2 standard

            trades.append(Trade(
                trade_id    = f"FO-{trade_date.strftime('%Y%m%d')}-{str(i+1).zfill(4)}",
                instrument  = instr,
                isin        = meta["isin"],
                side        = side,
                quantity    = qty,
                price       = price,
                currency    = meta["currency"],
                trader      = random.choice(TRADERS),
                desk        = meta["desk"],
                trade_date  = trade_date,
                value_date  = vdate,
                counterparty= random.choice(COUNTERPARTIES),
                status      = "CONFIRMED",
            ))

        return trades
