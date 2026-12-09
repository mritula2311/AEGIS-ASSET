"""AEGIS Asset Intelligence v3.1 FastAPI Application Entrypoint."""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

APP_ROOT = Path(__file__).resolve().parents[2]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend.app.api.v1_router import router as v1_router
from storage.db import get_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("aegis.api")

limiter = Limiter(key_func=get_remote_address, default_limits=["240/minute"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = get_db()
    logger.info("AEGIS FastAPI v3.1 started; SQLite entities ready: %s", len(db.count_rows()))
    yield


app = FastAPI(
    title="AEGIS Asset Intelligence API",
    description="Enterprise Agentic Engineering Intelligence & Asset Reliability Platform (v3.1 — FastAPI + LangGraph + AEGMO)",
    version="3.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-AEGIS-Decision-Support"] = "ReadOnly-No-OT-Actuation"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled API exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error in AEGIS backend service."})


@app.get("/", tags=["Health"])
def api_root():
    return {
        "service": "AEGIS Asset Intelligence Backend API",
        "version": "3.1.0",
        "web_ui": "http://localhost:3000 (start Terminal 2 with `cd frontend; npm run dev`)",
        "swagger_docs": "/docs",
        "health": "/health",
        "api_base": "/api/v1",
    }


@app.get("/health", tags=["Health"])
def health_check():
    counts = get_db().count_rows()
    return {"status": "ok", "version": "3.1.0", "streamlit_removed": True, "database_entities": len(counts), "models_registered": counts.get("models", 0)}


app.include_router(v1_router)

