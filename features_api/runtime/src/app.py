"""feature services fastapi"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from src.config import FeaturesAPISettings as APISettings
from src.monitoring import ObservabilityMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette_cramjam.middleware import CompressionMiddleware
from tipg import __version__ as tipg_version
from tipg.collections import register_collection_catalog
from tipg.database import close_db_connection, connect_to_db
from tipg.dependencies import datetime_query
from tipg.errors import DEFAULT_STATUS_CODES, add_exception_handlers
from tipg.factory import Endpoints
from tipg.middleware import CacheControlMiddleware, CatalogUpdateMiddleware
from tipg.settings import DatabaseSettings

settings = APISettings()
postgres_settings = settings.load_postgres_settings()
db_settings = DatabaseSettings(datetime_extent=False, spatial_extent=False)


async def startup(app: FastAPI):
    """Run startup tasks - connect to DB and register collection catalog."""
    await connect_to_db(
        app,
        schemas=["public"],
        settings=postgres_settings,
    )
    await register_collection_catalog(
        app,
        db_settings=db_settings,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    await startup(app)
    yield
    await close_db_connection(app)


app = FastAPI(
    title=settings.name,
    version=tipg_version,
    openapi_url="/api",
    docs_url="/docs",
    lifespan=lifespan,
    root_path=settings.root_path,
)

ogc_api = Endpoints(
    title=settings.name,
    with_tiles_viewer=settings.add_tiles_viewer,
)
app.include_router(ogc_api.router)


def require_datetime(request: Request) -> list[str] | None:
    """tipg's datetime filter, made mandatory for the collections in settings."""
    datetime_filter = datetime_query(request.query_params.get("datetime"))
    collection_id = request.path_params.get("collectionId")
    if (
        not datetime_filter
        and collection_id in settings.datetime_required_collections.split(",")
    ):
        raise HTTPException(
            status_code=400,
            detail=f"A `datetime` filter is required for collection '{collection_id}'.",
        )
    return datetime_filter


# tipg reads `datetime` through this dependency on the tile, item-list and
# collection-list routes; the last has no collection id, so it passes through.
app.dependency_overrides[datetime_query] = require_datetime

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=[settings.cors_origins],
)
app.add_middleware(CacheControlMiddleware, cachecontrol=settings.cachecontrol)
app.add_middleware(CompressionMiddleware)
app.add_middleware(
    CatalogUpdateMiddleware,
    func=register_collection_catalog,
    ttl=settings.catalog_ttl,
    db_settings=db_settings,
)
app.add_middleware(ObservabilityMiddleware)

add_exception_handlers(app, DEFAULT_STATUS_CODES)


@app.get(
    "/healthz",
    description="Health Check.",
    summary="Health Check.",
    operation_id="healthCheck",
    tags=["Health Check"],
)
def ping():
    """Health check."""
    return {"ping": "pong!"}


@app.get("/refresh")
async def refresh(request: Request):
    """Refresh catalog."""
    await register_collection_catalog(
        request.app,
        db_settings=db_settings,
    )
    return request.app.state.collection_catalog
