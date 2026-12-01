"""feature services fastapi"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from src.catalog import load_catalog, save_catalog
from src.config import FeaturesAPISettings as APISettings
from src.database import connect_to_db
from src.monitoring import ObservabilityMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette_cramjam.middleware import CompressionMiddleware
from tipg import __version__ as tipg_version
from tipg.database import close_db_connection
from tipg.errors import DEFAULT_STATUS_CODES, add_exception_handlers
from tipg.factory import Endpoints
from tipg.middleware import CacheControlMiddleware, CatalogUpdateMiddleware
from tipg.settings import DatabaseSettings

settings = APISettings()
postgres_settings = settings.load_postgres_settings()
db_settings = DatabaseSettings(datetime_extent=False, spatial_extent=False)


async def startup(app: FastAPI):
    """Run startup tasks - connect to DB and register collection catalog."""
    await connect_to_db(app, postgres_settings)
    await load_catalog(
        app,
        postgres_settings=postgres_settings,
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
    func=load_catalog,
    ttl=settings.catalog_ttl,
    postgres_settings=postgres_settings,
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
    """Rebuild the catalog from the database and save it."""
    await save_catalog(
        request.app,
        postgres_settings=postgres_settings,
        db_settings=db_settings,
    )
    return {"collections": len(request.app.state.collection_catalog["collections"])}
