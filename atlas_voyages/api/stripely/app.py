"""The FastAPI application of the Stripely sandbox.

Run it with ``uvicorn atlas_voyages.api.stripely.app:create_app --factory --port 4001``
or ``make stripely-mock``. Settings come from ``STRIPELY_*`` environment variables.
"""

from __future__ import annotations

import collections.abc as cabc
import contextlib

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from atlas_voyages.core.stripely import auth, database
from atlas_voyages.core.stripely.errors import InvalidRequestError, StripelyError
from atlas_voyages.core.stripely.settings import Context, Settings

from .routers import router

API_PREFIX = "/v1"
"""Every route lives under this prefix, like the contract's server URLs."""


def create_app(ctx: Context | None = None) -> FastAPI:
    """Build the application.

    Args:
        ctx: The settings, clock and sleep to use. Defaults to settings read from the
            environment and the real clock.

    Returns:
        The FastAPI app. Its database is created on start-up and closed on shutdown.
    """
    ctx = ctx or Context(Settings.from_env())

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> cabc.AsyncIterator[None]:
        database.init_database(ctx.settings)

        try:
            yield
        finally:
            database.dispose_database()

    app = FastAPI(
        title="Stripely API (sandbox mock)",
        version="2026-08-01",
        description="Simulates the Stripely card processor. See stripely.openapi.yaml.",
        lifespan=lifespan,
    )
    app.state.ctx = ctx
    app.include_router(router, prefix=API_PREFIX)

    @app.middleware("http")
    async def require_api_key(request: Request, call_next: cabc.Callable) -> JSONResponse:
        """Check the API key on every ``/v1`` route before anything is parsed."""
        if request.url.path.startswith(API_PREFIX):
            try:
                auth.authenticate(ctx, request.headers.get("authorization"))
            except StripelyError as error:
                return JSONResponse(error.body(), status_code=error.status_code)

        return await call_next(request)

    @app.exception_handler(StripelyError)
    async def stripely_error(_: Request, error: StripelyError) -> JSONResponse:
        """Answer a service error with its status and ``{"error": ...}`` body."""
        return JSONResponse(error.body(), status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        """Answer a body that does not match the schema with a 400, as the contract says.

        The message names the fields only. It never repeats a submitted value, so a
        card number cannot leak into an error.
        """
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'][1:])}: {item['msg']}"
            for item in error.errors()
        )
        invalid = InvalidRequestError(f"Invalid request. {problems}")
        return JSONResponse(invalid.body(), status_code=invalid.status_code)

    return app
