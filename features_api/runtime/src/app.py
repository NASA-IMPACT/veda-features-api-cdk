"""feature services fastapi"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from src import catalog
from src.config import FeaturesAPISettings as APISettings
from src.monitoring import ObservabilityMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette_cramjam.middleware import CompressionMiddleware
from tipg import __version__ as tipg_version
from tipg.collections import register_collection_catalog
from tipg.database import close_db_connection, connect_to_db
from tipg.errors import DEFAULT_STATUS_CODES, add_exception_handlers
from tipg.factory import Endpoints
from tipg.middleware import CacheControlMiddleware, CatalogUpdateMiddleware
from tipg.settings import DatabaseSettings

settings = APISettings()
postgres_settings = settings.load_postgres_settings()
db_settings = DatabaseSettings(datetime_extent=False, spatial_extent=False)

# The stored catalog is opt-in. Without it the catalog is built from the database.
load_catalog, save_catalog = (
    (catalog.load_catalog, catalog.save_catalog)
    if settings.stored_catalog
    else (register_collection_catalog, register_collection_catalog)
)


async def startup(app: FastAPI):
    """Run startup tasks - connect to DB and register collection catalog."""
    await connect_to_db(
        app,
        schemas=["public"],
        settings=postgres_settings,
    )
    await load_catalog(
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

# Credentials stay off: the API serves public data and reads no cookies or
# auth headers. With them on, Starlette cannot answer `*` and mirrors each
# request's Origin instead, so the same tile URL returns a different
# Access-Control-Allow-Origin per site, and a CDN that caches it without
# Origin in its key hands one site's answer to the next.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.add_middleware(CacheControlMiddleware, cachecontrol=settings.cachecontrol)
app.add_middleware(CompressionMiddleware)
app.add_middleware(
    CatalogUpdateMiddleware,
    func=load_catalog,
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
async def refresh(request: Request, response: Response):
    """Rebuild the catalog from the database and save it."""
    # A cached answer would mean nothing was rebuilt.
    response.headers["Cache-Control"] = "no-store"
    await save_catalog(
        request.app,
        db_settings=db_settings,
    )
    return request.app.state.collection_catalog
