"""Saved copy of the tipg collection catalog.

Building the catalog inspects every table in the database. The saved copy is one
gzipped row, so a starting Lambda reads it with one small query instead.
"""

import datetime
import gzip

from fastapi import FastAPI
from pydantic import TypeAdapter
from src.database import tipg_connection
from src.monitoring import logger
from tipg.collections import Catalog, PgCollection, pg_get_collection_index
from tipg.settings import DatabaseSettings, PostgresSettings

# Its own schema keeps the table out of the catalog tipg builds from `public`.
CREATE_SQL = """
CREATE SCHEMA IF NOT EXISTS features_api;
CREATE TABLE IF NOT EXISTS features_api.catalog (
    id boolean PRIMARY KEY DEFAULT true CHECK (id),
    collections bytea NOT NULL
);
"""
SAVE_SQL = """
INSERT INTO features_api.catalog (collections) VALUES ($1)
ON CONFLICT (id) DO UPDATE SET collections = EXCLUDED.collections;
"""
LOAD_SQL = "SELECT collections FROM features_api.catalog;"

collections_adapter = TypeAdapter(dict[str, PgCollection])


async def build_catalog(
    app: FastAPI,
    postgres_settings: PostgresSettings,
    db_settings: DatabaseSettings | None = None,
):
    """Register the catalog built from the database.

    The pool's connections lack the tipg function that builds it, so this opens
    a connection of its own.
    """
    async with tipg_connection(postgres_settings) as conn:
        collections = await pg_get_collection_index(conn, settings=db_settings)
    app.state.collection_catalog = Catalog(
        collections={collection.id: collection for collection in collections},
        last_updated=datetime.datetime.now(),
    )


async def load_catalog(
    app: FastAPI,
    postgres_settings: PostgresSettings,
    db_settings: DatabaseSettings | None = None,
):
    """Register the saved catalog, or build it from the database if there is none."""
    try:
        async with app.state.pool.acquire() as conn:
            saved = await conn.fetchval(LOAD_SQL)
        if saved is None:
            raise LookupError("features_api.catalog is empty")
        app.state.collection_catalog = Catalog(
            collections=collections_adapter.validate_json(gzip.decompress(saved)),
            last_updated=datetime.datetime.now(),
        )
    except Exception as e:
        logger.warning(f"Saved catalog not used, building from the database: {e}")
        await build_catalog(app, postgres_settings, db_settings)


async def save_catalog(
    app: FastAPI,
    postgres_settings: PostgresSettings,
    db_settings: DatabaseSettings | None = None,
):
    """Build the catalog from the database and replace the saved copy with it."""
    await build_catalog(app, postgres_settings, db_settings)
    collections = app.state.collection_catalog["collections"]
    saved = gzip.compress(collections_adapter.dump_json(collections, by_alias=True))
    async with app.state.pool.acquire() as conn:
        await conn.execute(CREATE_SQL)
        await conn.execute(SAVE_SQL, saved)
