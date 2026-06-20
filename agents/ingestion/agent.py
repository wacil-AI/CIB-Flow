"""
agents/ingestion/agent.py
=========================
Ingestion Agent.
- Connecte aux sources (SQL, SFTP, API REST)
- Normalise vers zone staging (Bronze)
- Calcule le hash des données chargées
- Retourne IngestionOutput strict
"""

from __future__ import annotations
import hashlib
import logging
import time
from datetime import datetime
from typing import Any, Optional

import pandas as pd
import sqlalchemy as sa

from contracts.schemas import AgentStatus, IngestionOutput, RunContext, compute_hash

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Base Connector
# ─────────────────────────────────────────────

class BaseConnector:
    name: str = "base"

    def fetch(self) -> pd.DataFrame:
        raise NotImplementedError


# ─────────────────────────────────────────────
# SQL Connector (Postgres / Oracle / MSSQL)
# ─────────────────────────────────────────────

class SQLConnector(BaseConnector):
    name = "sql"

    def __init__(self, dsn: str, query: str, params: Optional[dict] = None):
        """
        dsn   : SQLAlchemy DSN — ex: "postgresql+psycopg2://user:pwd@host/db"
        query : SQL query ou table name
        """
        self.engine = sa.create_engine(dsn)
        self.query  = query
        self.params = params or {}

    def fetch(self) -> pd.DataFrame:
        logger.info(f"[SQL] Fetching: {self.query[:80]}...")
        with self.engine.connect() as conn:
            df = pd.read_sql(sa.text(self.query), conn, params=self.params)
        logger.info(f"[SQL] Loaded {len(df)} rows, {len(df.columns)} cols.")
        return df


# ─────────────────────────────────────────────
# CSV / File Connector (local ou S3/MinIO)
# ─────────────────────────────────────────────

class FileConnector(BaseConnector):
    name = "file"

    def __init__(self, path: str, sep: str = ",", encoding: str = "utf-8"):
        self.path     = path
        self.sep      = sep
        self.encoding = encoding

    def fetch(self) -> pd.DataFrame:
        logger.info(f"[File] Reading: {self.path}")
        if self.path.endswith(".parquet"):
            df = pd.read_parquet(self.path)
        elif self.path.endswith(".csv"):
            df = pd.read_csv(self.path, sep=self.sep, encoding=self.encoding)
        else:
            raise ValueError(f"Unsupported file type: {self.path}")
        logger.info(f"[File] Loaded {len(df)} rows.")
        return df


# ─────────────────────────────────────────────
# API REST Connector
# ─────────────────────────────────────────────

class APIConnector(BaseConnector):
    name = "api"

    def __init__(self, url: str, headers: Optional[dict] = None, params: Optional[dict] = None):
        self.url     = url
        self.headers = headers or {}
        self.params  = params or {}

    def fetch(self) -> pd.DataFrame:
        import requests
        logger.info(f"[API] GET {self.url}")
        resp = requests.get(self.url, headers=self.headers, params=self.params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # Supporte {"data": [...]} ou directement [...]
        records = data.get("data", data) if isinstance(data, dict) else data
        df = pd.DataFrame(records)
        logger.info(f"[API] Loaded {len(df)} rows.")
        return df


# ─────────────────────────────────────────────
# Staging Writer (Postgres Bronze layer)
# ─────────────────────────────────────────────

class StagingWriter:
    def __init__(self, engine: sa.Engine, schema: str = "bronze"):
        self.engine = engine
        self.schema = schema

    def write(self, df: pd.DataFrame, table_name: str, run_id: str) -> str:
        """Écrit dans bronze.<table_name> avec métadonnées de run."""
        df = df.copy()
        df["_run_id"]     = run_id
        df["_loaded_at"]  = datetime.utcnow()
        full_table        = f"{self.schema}.{table_name}"

        is_sqlite = self.engine.dialect.name == "sqlite"
        if not is_sqlite:
            with self.engine.connect() as conn:
                conn.execute(sa.text(f"CREATE SCHEMA IF NOT EXISTS {self.schema}"))
                conn.commit()

        df.to_sql(
            table_name,
            self.engine,
            schema    = None if is_sqlite else self.schema,
            if_exists = "append",
            index     = False,
            method    = "multi",
        )
        logger.info(f"[Staging] Written {len(df)} rows → {full_table}")
        return full_table


# ─────────────────────────────────────────────
# Ingestion Agent
# ─────────────────────────────────────────────

class IngestionAgent:
    """
    Usage:
        agent = IngestionAgent(staging_engine)
        agent.add_source("pnl", SQLConnector(dsn, query))
        agent.add_source("risk_factors", FileConnector("s3://..."))
        output = agent.run(ctx)
    """

    def __init__(self, staging_engine: sa.Engine):
        self.staging_writer = StagingWriter(staging_engine)
        self._sources: dict[str, BaseConnector] = {}

    def add_source(self, name: str, connector: BaseConnector) -> None:
        self._sources[name] = connector

    def run(self, ctx: RunContext) -> IngestionOutput:
        start = time.time()
        tables_loaded: list[str]      = []
        rows_loaded:   dict[str, int] = {}
        all_hashes:    list[str]      = []
        errors:        list[str]      = []

        for name, connector in self._sources.items():
            try:
                df = connector.fetch()
                self.staging_writer.write(df, table_name=name, run_id=ctx.run_id)
                tables_loaded.append(name)
                rows_loaded[name] = len(df)
                all_hashes.append(compute_hash(df.to_dict(orient="list")))
                logger.info(f"[Ingestion] ✓ {name}: {len(df)} rows")
            except Exception as e:
                logger.error(f"[Ingestion] ✗ {name}: {e}")
                errors.append(f"{name}: {str(e)}")

        combined_hash = hashlib.sha256("|".join(all_hashes).encode()).hexdigest()
        status        = AgentStatus.ERROR if errors else AgentStatus.OK
        duration      = round(time.time() - start, 2)

        return IngestionOutput(
            run_id               = ctx.run_id,
            status               = status,
            tables_loaded        = tables_loaded,
            rows_loaded          = rows_loaded,
            sources_used         = list(self._sources.keys()),
            data_hash            = combined_hash,
            staging_path         = f"bronze/{ctx.run_id}/",
            load_duration_seconds= duration,
        )
