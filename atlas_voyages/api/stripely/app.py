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
        ctx (Context | None): The settings, clock and sleep to use. Defaults to settings read from
            the environment and the real clock.

    Returns:
        FastAPI: The FastAPI app. Its database is created on start-up and closed on shutdown.

    Example:
        >>> from fastapi.testclient import TestClient
        >>> from atlas_voyages.api.stripely.app import create_app
        >>> with TestClient(create_app(stripely_ctx)) as client:
        ...     response = client.post("/v1/tokens", headers={"Authorization": "Bearer sk_test_playground"},
        ...         json={"card": {"number": "4242424242424242", "exp_month": 8, "exp_year": 2029, "cvc": "123"}})
        >>> response.status_code, response.json()["brand"]
        (201, 'visa')
    """
    ctx = ctx or Context(Settings.from_env())

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> cabc.AsyncIterator[None]:
        """Create the sandbox database on start-up and remove it on shutdown.

        Args:
            _ (FastAPI): The application. Not used.

        Returns:
            AsyncIterator[None]: Yields once the application is running. Shutdown starts when it
                resumes.
        """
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
        """Check the API key on every ``/v1`` route before anything is parsed.

        Args:
            request (Request): The incoming request.
            call_next (Callable): Calls the rest of the application.

        Returns:
            JSONResponse: The 401 answer if the key is missing or wrong, otherwise the route's
                response.
        """
        if request.url.path.startswith(API_PREFIX):
            try:
                auth.authenticate(ctx, request.headers.get("authorization"))
            except StripelyError as error:
                return JSONResponse(error.body(), status_code=error.status_code)

        return await call_next(request)

    @app.exception_handler(StripelyError)
    async def stripely_error(_: Request, error: StripelyError) -> JSONResponse:
        """Answer a service error with its status and ``{"error": ...}`` body.

        Args:
            _ (Request): The request. Not used.
            error (StripelyError): The error raised by a service.

        Returns:
            JSONResponse: The error's status code and Stripely-style body.
        """
        return JSONResponse(error.body(), status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        """Answer a body that does not match the schema with a 400, as the contract says.

        The message names the fields only. It never repeats a submitted value, so a
        card number cannot leak into an error.

        Args:
            _ (Request): The request. Not used.
            error (RequestValidationError): The validation error, with field names and messages.

        Returns:
            JSONResponse: A 400 answer that names the fields and never repeats a submitted value.
        """
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'][1:])}: {item['msg']}"
            for item in error.errors()
        )
        invalid = InvalidRequestError(f"Invalid request. {problems}")
        return JSONResponse(invalid.body(), status_code=invalid.status_code)

    return app
