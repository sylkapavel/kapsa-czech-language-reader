"""Kapsa backend: FastAPI app that serves the API and the built frontend."""

from __future__ import annotations

import os
import threading
import webbrowser
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import api, db, dictionary, seed

APP_NAME = "Kapsa"
APP_VERSION = "0.8.1"
APP_URL = os.environ.get("KAPSA_URL") or "http://127.0.0.1:8000"
DIST_DIR = db.BACKEND_DIR.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    try:
        dictionary.ensure_imported()
    except Exception:  # the app must start even if the dictionary source is broken
        pass
    try:
        seed.ensure_seeded()
    except Exception:  # the app must start even if the seed file or UDPipe model is unavailable
        pass
    if os.environ.get("KAPSA_OPEN_BROWSER") == "1":
        threading.Timer(1.0, webbrowser.open, args=(APP_URL,)).start()
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
app.include_router(api.router)


@app.get("/api/health")
def health() -> JSONResponse:
    try:
        tables = db.list_tables()
    except Exception as exc:  # pragma: no cover - only on a broken database
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "app": APP_NAME,
                "version": APP_VERSION,
                "db": "error",
                "detail": str(exc),
            },
        )
    return JSONResponse(
        content={
            "status": "ok",
            "app": APP_NAME,
            "version": APP_VERSION,
            "db": "ok",
            "tables": tables,
        }
    )


if DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="frontend")
else:

    @app.get("/")
    def frontend_not_built() -> dict[str, str]:
        return {
            "app": APP_NAME,
            "message": "Фронтенд ещё не собран: выполните npm run build в папке frontend.",
        }
