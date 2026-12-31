"""The FastAPI application of the Adyenta sandbox.

Run it with ``uvicorn atlas_voyages.api.adyenta.app:create_app --factory --port 4002``
or ``make adyenta-mock``. Settings come from ``ADYENTA_*`` environment variables.
"""

from __future__ import annotations

import collections.abc as cabc
import contextlib

from fastapi import FastAPI

from atlas_voyages.core.adyenta import database
from atlas_voyages.core.adyenta.settings import Context, Settings

from .routers import router


def create_app(ctx: Context | None = None) -> FastAPI:
    """Build the application.

    Args:
        ctx (Context | None): The settings, clock, sleep and random source to use. Defaults to
            settings read from the environment and the real clock.

    Returns:
        FastAPI: The FastAPI app. Its database is created on start-up and closed on shutdown.

    Example:
        >>> from fastapi.testclient import TestClient
        >>> from atlas_voyages.api.adyenta.app import create_app
        >>> with TestClient(create_app(adyenta_ctx)) as client:
        ...     status = client.get("/docs").status_code
        >>> status
        200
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
        title="Adyenta Payment Service (sandbox mock)",
        version="v12",
        description="Simulates the Adyenta SOAP 1.1 card processor. See ADYENTA.md.",
        lifespan=lifespan,
    )
    app.state.ctx = ctx
    app.include_router(router)
    return app
