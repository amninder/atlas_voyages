"""FastAPI dependencies of the gateway API."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request

from atlas_voyages.core.gateway.settings import Context


def get_context(request: Request) -> Context:
    """Return the context the app was created with.

    Args:
        request (Request): The incoming request.

    Returns:
        Context: The context the app was created with.
    """
    return request.app.state.ctx


ContextDep = Annotated[Context, Depends(get_context)]
"""Inject the gateway context into a route."""

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_.:\-]+$",
        description="Your own unique key for this request. Repeating it returns the first answer and never acts twice.",
    ),
]
"""The required ``Idempotency-Key`` header: 1 to 64 letters, digits, ``_ . : -``."""
