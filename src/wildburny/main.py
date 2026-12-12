import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from wildburny import auth, requests, workflow
from wildburny.database import create_database_engine, resolve_database_path
from wildburny.schema import metadata


def create_app(
    *, database_path: str | Path | None = None, jwt_secret: str | None = None
) -> FastAPI:
    path = resolve_database_path(database_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(path)
        try:
            metadata.create_all(engine)
            app.state.db_engine = engine
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="WildBurny", version="0.1.0", lifespan=lifespan, openapi_url=None)
    app.state.jwt_secret = os.getenv("WILDBURNY_JWT_SECRET") if jwt_secret is None else jwt_secret

    @app.middleware("http")
    async def secure_responses(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'self'; object-src 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
        return JSONResponse({"detail": "Service unavailable"}, status_code=503)

    app.include_router(auth.router)
    app.include_router(requests.router)
    app.include_router(workflow.router)

    web = Path(__file__).with_name("web")
    app.mount("/assets", StaticFiles(directory=web), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/health")
    def health(request: Request) -> dict[str, str]:
        with request.app.state.db_engine.connect() as connection:
            connection.execute(text("SELECT name FROM sqlite_master LIMIT 1"))
        return {"status": "ok"}

    return app
