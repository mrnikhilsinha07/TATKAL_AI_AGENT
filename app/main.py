from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.planner import router as planner_router
from app.simulation.control import router as simulation_router

app = FastAPI(title="TATKAL AI AGENT", version="0.4.0")
app.include_router(health_router)
app.include_router(planner_router)
app.include_router(simulation_router)
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
