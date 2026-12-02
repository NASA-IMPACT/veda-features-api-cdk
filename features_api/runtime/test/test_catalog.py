"""Tests for the saved copy of the collection catalog."""

import pytest
from conftest import run_sql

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
        assert refreshed.json()["collections"] >= 2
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
