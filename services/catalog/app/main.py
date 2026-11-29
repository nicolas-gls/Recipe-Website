import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.catalog.models import HealthResponse
from app.catalog.routes import ingredient_router
from app.catalog.routes import router as catalog_router
from app.config import UI_ORIGINS
from app.database import check_read_write, wait_for_database
from app.migrations import run_migrations

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

logger = logging.getLogger("catalog.requests")
VERSION = os.getenv("GIT_SHA", "unknown")


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_database()
    run_migrations()
    yield


app = FastAPI(
    title="Recipe Catalog Service",
    description="Manages recipes and their ingredients.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=UI_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "PUT", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "%s %s failed",
            request.method,
            request.url.path,
        )
        raise

    duration = (time.perf_counter() - start_time) * 1000

    logger.info(
        "%s %s - %s - %.2f ms",
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )

    return response


STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(catalog_router)
app.include_router(ingredient_router)


@app.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "Database unavailable."}},
)
def health_check():
    try:
        check_read_write()
        return {"status": "ok", "db": "ok", "version": VERSION}

    except Exception:
        logger.exception("Catalog database health check failed")

        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "db": "unavailable",
                "version": VERSION,
            },
        )
