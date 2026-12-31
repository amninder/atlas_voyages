"""The one SOAP endpoint of the Adyenta sandbox."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from atlas_voyages.constants.adyenta import SOAP_PATH
from atlas_voyages.core.adyenta import service
from atlas_voyages.core.adyenta.errors import AdyentaFault
from atlas_voyages.core.adyenta.settings import Context

from . import soap

router = APIRouter()
MEDIA_TYPE = "text/xml; charset=utf-8"
"""Content type of every answer."""


def _handle(ctx: Context, body: bytes, soap_action: str | None) -> tuple[int, str]:
    """Parse a request, run it in the core and build the answer.

    Returns:
        ``(200, success envelope)`` or ``(500, fault envelope)``. Every SOAP fault, including a
            validation or authentication fault, is HTTP 500 in SOAP 1.1.
    """
    try:
        operation, credentials, fields = soap.parse_request(body, soap_action)
        data = service.handle(ctx, operation, credentials, fields)
    except AdyentaFault as fault:
        return 500, soap.build_fault(fault)

    return 200, soap.build_response(operation, data)


@router.post(SOAP_PATH, summary="Adyenta payment service (SOAP 1.1)")
async def payment(request: Request) -> Response:
    """Accept a SOAP envelope and answer with a SOAP envelope.

    Args:
        request (Request): The incoming SOAP request.

    Returns:
        Response: The SOAP response or SOAP fault, always as XML.
    """
    status, xml = await run_in_threadpool(
        _handle,
        request.app.state.ctx,
        await request.body(),
        request.headers.get("soapaction"),
    )
    return Response(xml, status_code=status, media_type=MEDIA_TYPE)
