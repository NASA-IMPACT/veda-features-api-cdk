"""Test configuration.

The tests need the docker-compose database and no AWS:

    docker compose up -d database
    cd features_api/runtime && python -m pytest
"""

import asyncio
import os

import asyncpg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("POSTGRES_USER", "username")
os.environ.setdefault("POSTGRES_PASS", "password")
os.environ.setdefault("POSTGRES_DBNAME", "postgis")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("POSTGRES_PORT", "5432")
os.environ.setdefault("VEDA_FEATURES_STORED_CATALOG", "true")


def run_sql(sql: str):
    """Run SQL on a connection of its own."""
    from src.database import postgres_settings

    async def run():
        conn = await asyncpg.connect(str(postgres_settings.database_url))
        try:
            await conn.execute(sql)
        finally:
            await conn.close()

    asyncio.run(run())


@pytest.fixture
def start_api():
    """Return a context manager that starts the API, as a new Lambda would."""
    from src.app import app

    def start():
        app.state.catalog_stamp = None  # a new Lambda has loaded nothing yet
        return TestClient(app)

    return start
