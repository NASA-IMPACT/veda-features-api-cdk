"""Database connections that RDS Proxy can share between Lambdas.

RDS Proxy pins a connection to one client once its session holds state. tipg's
pool sets `search_path` and creates functions in `pg_temp` on every connection,
and asyncpg runs `RESET ALL` on every release, so the pool here does neither.
"""

from contextlib import asynccontextmanager

import asyncpg
import orjson
from fastapi import FastAPI
from src.config import FeaturesAPISettings
from tipg.database import connection_factory
from tipg.settings import DatabaseSettings

postgres_settings = FeaturesAPISettings().load_postgres_settings()


async def init(conn: asyncpg.Connection):
    """Register the JSON codecs, the part of tipg's setup that requests need."""
    for json_type in ("json", "jsonb"):
        await conn.set_type_codec(
            json_type, encoder=orjson.dumps, decoder=orjson.loads, schema="pg_catalog"
        )


async def reset(conn: asyncpg.Connection):
    """Send nothing on release: the pool's connections hold no session state."""


async def connect_to_db(app: FastAPI):
    """Create the connection pool, without tipg's per-connection setup."""
    app.state.pool = await asyncpg.create_pool(
        str(postgres_settings.database_url),
        min_size=postgres_settings.db_min_conn_size,
        max_size=postgres_settings.db_max_conn_size,
        max_queries=postgres_settings.db_max_queries,
        max_inactive_connection_lifetime=postgres_settings.db_max_inactive_conn_lifetime,
        init=init,
        reset=reset,
    )


@asynccontextmanager
async def tipg_connection(db_settings: DatabaseSettings):
    """Open a connection of its own with tipg's setup, to build the catalog on."""
    conn = await asyncpg.connect(str(postgres_settings.database_url))
    try:
        await connection_factory(
            schemas=db_settings.schemas, tipg_schema=db_settings.tipg_schema
        )(conn)
        yield conn
    finally:
        await conn.close()
