"""FastAPI entrypoint serving REST API + built TypeScript/TailwindCSS SPA."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.database import get_engine, get_session_factory, init_db
from app.seed import seed_initial_data
from app.services.grant_service import is_weekly_sync_due, sync_grants_for_company

logger = logging.getLogger(__name__)
WEEKLY_GRANT_CHECK_SECONDS = 6 * 60 * 60

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIST = Path(os.environ.get("JEOLSEMIEIN_FRONTEND_DIR", str(ROOT_DIR / "frontend" / "dist"))).resolve()
LOGS_DIR = ROOT_DIR / "backend" / "logs"


async def _weekly_grants_sync_loop() -> None:
    await asyncio.sleep(5)
    while True:
        try:
            SessionFactory = get_session_factory()
            with SessionFactory() as db:
                if is_weekly_sync_due(db):
                    await sync_grants_for_company(db, fetch_external=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Weekly grant auto-sync check failed: %s", exc)
        await asyncio.sleep(WEEKLY_GRANT_CHECK_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    SessionFactory = get_session_factory()
    with SessionFactory() as db:
        seed_initial_data(db)

    shutdown_token = secrets.token_hex(24)
    app.state.shutdown_token = shutdown_token
    wrote_runtime_files = not os.environ.get("JEOLSEMIEIN_TEST_DB_URL", "").strip()
    token_file = LOGS_DIR / "shutdown.token"
    pid_file = LOGS_DIR / "server.pid"
    sync_task: asyncio.Task[None] | None = None
    if wrote_runtime_files:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        token_file.write_text(shutdown_token, encoding="utf-8")
        pid_file.write_text(str(os.getpid()), encoding="utf-8")
        sync_task = asyncio.create_task(_weekly_grants_sync_loop())
    try:
        yield
    finally:
        if sync_task is not None:
            sync_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sync_task
        get_engine().dispose()
        if wrote_runtime_files:
            for p in (token_file, pid_file):
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass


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

    @app.get("/favicon.ico", include_in_schema=False)
    def serve_favicon():
        favicon_svg = FRONTEND_DIST / "favicon.svg"
        if favicon_svg.is_file():
            return FileResponse(str(favicon_svg), media_type="image/svg+xml")
        return Response(status_code=204)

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
