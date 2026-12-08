import asyncio
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from backend import __version__
from backend.api.jobs import JobManager, create_jobs_router
from backend.api.settings import SettingsManager
from backend.api.store import ApiError, DataStore
from backend.api.system import create_system_router
from backend.api.tools import ToolManager, create_tools_router
from backend.config import load_runtime_config
from backend.models.downloader import DownloadManager

LOGGER = logging.getLogger("api")
JOB_PATH = re.compile(r"^/api/jobs/([^/]+)")


def create_app(data_dir: Path, queue_size: int | None = None) -> FastAPI:
    runtime = load_runtime_config()
    store = DataStore(data_dir)
    settings = SettingsManager(store)
    manager = JobManager(
        store=store,
        settings=settings,
        queue_size=queue_size or runtime.queue_size,
        max_upload_mb=runtime.max_upload_mb,
        retention_days=runtime.job_retention_days,
    )
    downloads = DownloadManager(
        settings,
        store,
        is_conversion_running=lambda: manager.summary()["running"] is not None,
    )
    manager.downloads = downloads
    gate = asyncio.Lock()
    manager.gate = gate
    tools = ToolManager(store, gate=gate)
    manager.on_cleanup = tools.prune_removed

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await manager.start()
        await tools.start()
        try:
            yield
        finally:
            await tools.stop()
            await manager.stop()

    app = FastAPI(title="PDFTools", version=__version__, lifespan=lifespan)
    app.state.manager = manager
    app.state.tools = tools
    app.state.store = store
    app.state.settings = settings
    app.state.downloads = downloads

    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", []))
        message = first.get("msg", "请求参数不合法")
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_request", "message": f"{location}: {message}"}},
        )

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        started = time.monotonic()
        response = await call_next(request)
        if request.url.path.startswith("/api"):
            match = JOB_PATH.match(request.url.path)
            LOGGER.info(
                "api_request method=%s path=%s status=%s elapsed_ms=%s job_id=%s",
                request.method,
                request.url.path,
                response.status_code,
                int((time.monotonic() - started) * 1000),
                match.group(1) if match else "-",
            )
        return response

    app.include_router(create_jobs_router(manager), prefix="/api")
    app.include_router(create_system_router(store, settings, manager, downloads), prefix="/api")
    app.include_router(create_tools_router(tools), prefix="/api")

    dist_dir = Path(__file__).resolve().parents[2] / "web" / "dist"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise ApiError(404, "not_found", "接口不存在")
        if dist_dir.exists():
            candidate = (dist_dir / full_path).resolve()
            if candidate.is_file() and dist_dir.resolve() in candidate.parents:
                return FileResponse(candidate)
            index = dist_dir / "index.html"
            if index.exists():
                return FileResponse(index)
        raise ApiError(404, "not_found", "前端资源未构建，请先执行 make web")

    return app
