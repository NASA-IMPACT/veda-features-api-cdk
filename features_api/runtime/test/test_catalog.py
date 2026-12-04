"""Tests for the saved copy of the collection catalog."""

import asyncio
import gzip

import asyncpg
import pytest
from conftest import run_sql
from src.catalog import LOCK_SQL, load_catalog, save_catalog
from src.database import postgres_settings

TABLES = [f"public.saved_catalog_test_{name}" for name in "abc"]
DROP_SQL = f"""
DROP SCHEMA IF EXISTS features_api CASCADE;
DROP TABLE IF EXISTS {", ".join(TABLES)};
"""


def create_table(table: str):
    run_sql(f"CREATE TABLE {table} (id int PRIMARY KEY, geom geometry(Point, 4326));")


@pytest.fixture(autouse=True)
def database():
    """Start with one table and no saved copy, and clean up afterwards."""
    run_sql(DROP_SQL)
    create_table(TABLES[0])
    yield
    run_sql(DROP_SQL)


def test_starts_without_saved_copy(start_api):
    """With no saved copy the catalog is built from the database."""
    with start_api() as api:
        assert api.get(f"/collections/{TABLES[0]}").status_code == 200


def test_refresh_saves_catalog_for_next_start(start_api):
    """A new start serves what /refresh saved, without inspecting tables."""
    with start_api() as api:
        create_table(TABLES[1])
        assert api.get(f"/collections/{TABLES[1]}").status_code == 404
        refreshed = api.get("/refresh")
        assert len(refreshed.json()["collections"]) >= 2
        assert refreshed.headers["Cache-Control"] == "no-store"

    # A table added after /refresh shows a new start does not inspect tables.
    create_table(TABLES[2])
    with start_api() as api:
        assert api.get(f"/collections/{TABLES[1]}").status_code == 200
        assert api.get(f"/collections/{TABLES[2]}").status_code == 404


def test_requests_use_connections_without_tipg_setup(start_api):
    """The catalog is built on its own connection, so the pool's stay unpinned."""
    with start_api() as api:
        assert api.get(f"/collections/{TABLES[0]}/items").status_code == 200
        tile = f"/collections/{TABLES[0]}/tiles/WebMercatorQuad/0/0/0"
        assert api.get(tile).status_code == 200
        tipg_function = api.portal.call(
            api.app.state.pool.fetchval, "SELECT to_regproc('pg_temp.tipg_catalog')"
        )
        assert tipg_function is None


def test_reloads_only_when_saved_copy_changes(start_api):
    """A running API keeps its parsed catalog until the saved copy changes."""
    with start_api() as api:
        api.get("/refresh")
        held = api.app.state.collection_catalog
        api.portal.call(load_catalog, api.app)
        assert api.app.state.collection_catalog is held

        empty = gzip.compress(b"{}").hex()
        run_sql(f"UPDATE features_api.catalog SET collections = '\\x{empty}'")
        api.portal.call(load_catalog, api.app)
        assert api.get(f"/collections/{TABLES[0]}").status_code == 404


def test_refresh_waits_for_one_in_progress(start_api):
    """A second /refresh builds only after the first has saved."""

    async def refresh_during_another(app):
        other = await asyncpg.connect(str(postgres_settings.database_url))
        async with other.transaction():
            await other.execute(LOCK_SQL)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(save_catalog(app), timeout=1)
        await other.close()
        await save_catalog(app)

    with start_api() as api:
        api.portal.call(refresh_during_another, api.app)
