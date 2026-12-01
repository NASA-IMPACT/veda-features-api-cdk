"""Collections listed in settings need a `datetime` on tile and item-list requests."""

import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.testclient import TestClient
from tipg.collections import Catalog, PgCollection

TILE = "/collections/public.{}/tiles/WebMercatorQuad/0/0/0"
ITEMS = "/collections/public.{}/items"
DATETIME = "?datetime=2024-01-01T00:00:00Z/2024-01-01T01:00:00Z"


@pytest.fixture
def client(monkeypatch):
    """App with two collections, one of them listed, and a mocked database."""
    # src.app builds its database settings on import; no connection is made.
    os.environ.setdefault("POSTGRES_HOST", "localhost")
    from src import app as app_module

    item_list = {"items": [], "matched": 0, "next": None, "prev": None}
    monkeypatch.setattr(PgCollection, "get_tile", AsyncMock(return_value=b""))
    monkeypatch.setattr(PgCollection, "features", AsyncMock(return_value=item_list))
    monkeypatch.setattr(
        app_module.settings, "datetime_required_collections", "public.listed"
    )
    app_module.app.state.collection_catalog = Catalog(
        collections={
            f"public.{name}": PgCollection(
                type="Table", id=f"public.{name}", table=name, schema="public"
            )
            for name in ("listed", "unlisted")
        },
        last_updated=datetime.now(),
    )
    app_module.app.state.pool = MagicMock()
    return TestClient(app_module.app)


@pytest.mark.parametrize("path", [TILE, ITEMS])
def test_listed_collection_without_datetime_is_rejected(client, path):
    response = client.get(path.format("listed"))
    assert response.status_code == 400
    assert "datetime" in response.json()["detail"]
    client.app.state.pool.acquire.assert_not_called()


@pytest.mark.parametrize("path", [TILE, ITEMS])
def test_other_requests_are_unchanged(client, path):
    assert client.get(path.format("listed") + DATETIME).status_code == 200
    assert client.get(path.format("unlisted")).status_code == 200
    assert client.get(path.format("unlisted") + DATETIME).status_code == 200


def test_collection_list_is_unchanged(client):
    assert client.get("/collections").status_code == 200
