"""FastAPI dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from atlas_voyages.core.stripely.settings import Context


def get_context(request: Request) -> Context:
    """Return the context the app was created with.

    Args:
        request (Request): The current request.

    Returns:
        Context: The :class:`~atlas_voyages.core.stripely.settings.Context` in ``app.state``.
    """
    return request.app.state.ctx


ContextDep = Annotated[Context, Depends(get_context)]
"""Inject the sandbox context into a route."""
