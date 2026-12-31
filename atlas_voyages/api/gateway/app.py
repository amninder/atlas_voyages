"""The FastAPI application of the gateway.

Run it with ``uvicorn atlas_voyages.api.gateway.app:create_app --factory --port 4000``
or ``make gateway``. Settings come from ``GATEWAY_*`` variables and the vendor clients
from ``STRIPELY_*`` and ``ADYENTA_*`` variables.
"""

from __future__ import annotations

import collections.abc as cabc
import contextlib

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from atlas_voyages.core.gateway import auth, database
from atlas_voyages.core.gateway.errors import GatewayError, InvalidRequest
from atlas_voyages.core.gateway.settings import Context, Settings
from atlas_voyages.core.psp.seed import seed_psps
from atlas_voyages.core.uow import unit_of_work
from atlas_voyages.integrations import build_clients

from .routers import router

API_PREFIX = "/v1"


def create_app(ctx: Context | None = None) -> FastAPI:
    """Build the application.

    Args:
        ctx: The settings, PSP clients and clock to use. Defaults to settings and
            clients read from the environment.

    Returns:
        The FastAPI app. Its database is created and the known PSPs are seeded on
        start-up, and everything is closed on shutdown.
    """
    ctx = ctx or Context(Settings.from_env(), build_clients())

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> cabc.AsyncIterator[None]:
        database.init_database(ctx.settings)

        if ctx.settings.seed_psps:
            with unit_of_work() as session:
                seed_psps(session)

        try:
            yield
        finally:
            database.dispose_database()

            for client in ctx.clients.values():
                client.close()

    app = FastAPI(
        title="Atlas Voyages Payment Gateway",
        version="1.0.0",
        description=(
            "One standard API for charges and refunds across PSPs. Money is integer minor "
            "units. Every charge and refund takes an `Idempotency-Key`. Authenticate with "
            "`Authorization: Bearer <key>`."
        ),
        lifespan=lifespan,
    )
    app.state.ctx = ctx
    app.include_router(router, prefix=API_PREFIX)

    @app.get("/health", tags=["health"], summary="Liveness check")
    def health() -> dict[str, str]:
        """Say the process is up. Needs no key."""
        return {"status": "ok"}

    @app.middleware("http")
    async def require_api_key(request: Request, call_next: cabc.Callable) -> JSONResponse:
        """Check the key on every ``/v1`` route before anything is parsed."""
        if request.url.path.startswith(API_PREFIX):
            try:
                auth.authenticate(ctx, request.headers.get("authorization"))
            except GatewayError as error:
                return JSONResponse(error.body(), status_code=error.status_code)

        return await call_next(request)

    @app.exception_handler(GatewayError)
    async def gateway_error(_: Request, error: GatewayError) -> JSONResponse:
        """Answer a service error with its status and ``{"error": ...}`` body."""
        return JSONResponse(error.body(), status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        """Answer a request that does not match the schema.

        The message names the fields only. It never repeats a submitted value, so a
        card number cannot leak into an error.
        """
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors()
        )
        invalid = InvalidRequest(f"Invalid request. {problems}")
        return JSONResponse(invalid.body(), status_code=invalid.status_code)

    return app
