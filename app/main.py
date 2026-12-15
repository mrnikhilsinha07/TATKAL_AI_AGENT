import sqlite3
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from app.records import RecordError
from app.security import LocalBoundary, redact_validation, disable_access_log

from app.api.health import router as health_router
from app.api.planner import router as planner_router
from app.simulation.control import router as simulation_router

app = FastAPI(title="TATKAL AI AGENT", version="1.0.0")
disable_access_log()
app.add_exception_handler(RequestValidationError, redact_validation)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)
app.add_middleware(LocalBoundary)


@app.exception_handler(RecordError)
def locked_records(request, exc):
    return JSONResponse(
        {
            "detail": "Journey data locked. Restore the original database and matching .key file together."
        },
        status_code=503,
    )


@app.exception_handler(sqlite3.Error)
def database_unavailable(request, exc):
    return JSONResponse(
        {
            "detail": "Local database unavailable. Check disk space and permissions, then retry."
        },
        status_code=503,
    )


app.include_router(health_router)
app.include_router(planner_router)
app.include_router(simulation_router)
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
