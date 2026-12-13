"""FastAPI entrypoint serving REST API + built TypeScript/TailwindCSS SPA."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.database import get_session_factory, init_db
from app.seed import seed_initial_data

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIST = Path(os.environ.get("JEOLSEMIEIN_FRONTEND_DIR", str(ROOT_DIR / "frontend" / "dist"))).resolve()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    SessionFactory = get_session_factory()
    with SessionFactory() as db:
        seed_initial_data(db)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="절세미인 (節稅美人) ERP API", version="2.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\]|testserver|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            if full_path:
                candidate = (FRONTEND_DIST / full_path).resolve()
                if candidate.is_relative_to(FRONTEND_DIST) and candidate.is_file():
                    return FileResponse(str(candidate))
            return FileResponse(str(index_file))
        return {
            "app": "Jeolsemiein ERP Backend",
            "status": "frontend_dist_not_built",
            "hint": "Run 'npm run build' in frontend/ first.",
        }

    return app


app = create_app()
