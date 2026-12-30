"""Application start-up: settings, middleware, error handling, routes, background jobs, and the built website."""
import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import add_request_logging, configure_logging
from app.jobs import housekeeping


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if get_settings().environment != "test" and get_settings().run_jobs_in_web:
        task = asyncio.create_task(housekeeping.run_forever())
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="ShopSherpa AI", version="2.0.0", lifespan=lifespan, description=(
        "AI-powered commerce. Payments, SMS codes and delivery are SIMULATED. People use a session cookie. "
        "Agents use /agent/v1 with their own token."))
    add_request_logging(app)
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origin_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Idempotency-Key"],
                       expose_headers=["X-Request-ID", "Content-Disposition"])
    register_error_handlers(app)
    app.include_router(api_router)
    if get_settings().static_dir:
        _serve_website(app, Path(get_settings().static_dir))
    return app


def _serve_website(app: FastAPI, folder: Path) -> None:
    """In the single container the API also serves the built React files, so there is only one address."""
    app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def website(path: str):
        if path.startswith(("api/", "agent/v1")):
            raise HTTPException(404)
        file = (folder / path).resolve()
        inside = file.is_relative_to(folder.resolve()) and file.is_file()
        return FileResponse(file if inside else folder / "index.html")  # React Router handles the rest


app = create_app()
