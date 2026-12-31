"""SOAP 1.1 envelopes: parse a request, build a response or a fault.

This is transport only. It knows nothing about what an operation does. Requests are
parsed with ``defusedxml``, so entity-expansion and external-entity tricks are refused.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import defusedxml.ElementTree as safe_et
from defusedxml import DefusedXmlException

from atlas_voyages.constants.adyenta import PAY_NS, SOAP_NS
from atlas_voyages.core.adyenta.auth import Credentials
from atlas_voyages.core.adyenta.errors import AdyentaFault, ValidationFault

_REQUEST_SUFFIX = "Request"
_XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8"?>'


def _local(tag: str) -> str:
    """Return a tag name without its ``{namespace}`` part."""
    return tag.rpartition("}")[2]


def _to_value(element: ET.Element) -> object:
    """Turn an element into its text, or into a dict if it has child elements."""
    if len(element) == 0:
        return (element.text or "").strip()

    return {_local(child.tag): _to_value(child) for child in element}


def _credentials(header: ET.Element | None) -> Credentials | None:
    """Read ``pay:Security`` from the SOAP header, if it is there."""
    security = header.find(f"{{{PAY_NS}}}Security") if header is not None else None

    if security is None:
        return None

    return Credentials(
        username=(security.findtext(f"{{{PAY_NS}}}Username") or "").strip(),
        password=security.findtext(f"{{{PAY_NS}}}Password") or "",
    )


def parse_request(body: bytes, soap_action: str | None) -> tuple[str, Credentials | None, dict]:
    """Read a SOAP request.

    Args:
        body (bytes): The raw HTTP body.
        soap_action (str | None): The ``SOAPAction`` header, quotes and all, or ``None``. When it is
            given it must name the operation in the body.

    Returns:
        tuple[str, Credentials | None, dict]: ``(operation, credentials, fields)``, for example
            ``("AuthoriseAndCapture", Credentials(...), {"merchantAccount": "...", ...})``.

    Raises:
        ValidationFault: The XML is malformed or unsafe, is not a SOAP envelope with one
            ``pay:...Request`` element in the body, or the ``SOAPAction`` differs.

    Example:
        >>> from atlas_voyages.api.adyenta.soap import parse_request
        >>> from atlas_voyages.integrations.adyenta.soap import build_request
        >>> xml = build_request("GetTransactionStatus", "user", "pass", {"pspReference": "123"})
        >>> operation, credentials, fields = parse_request(xml.encode(), '"GetTransactionStatus"')
        >>> operation, credentials.username, fields
        ('GetTransactionStatus', 'user', {'pspReference': '123'})
    """
    try:
        root = safe_et.fromstring(body, forbid_dtd=True)
    except (ET.ParseError, DefusedXmlException):
        raise ValidationFault("the request is not well-formed XML.") from None

    if root.tag != f"{{{SOAP_NS}}}Envelope":
        raise ValidationFault("the request is not a SOAP 1.1 envelope.")

    soap_body = root.find(f"{{{SOAP_NS}}}Body")

    if soap_body is None or len(soap_body) != 1:
        raise ValidationFault("the SOAP body must contain exactly one request element.")

    request = soap_body[0]
    name = _local(request.tag)

    if request.tag != f"{{{PAY_NS}}}{name}" or not name.endswith(_REQUEST_SUFFIX):
        raise ValidationFault("the request element is not in the Adyenta payment namespace.")

    operation = name.removesuffix(_REQUEST_SUFFIX)

    if soap_action is not None and soap_action.strip().strip('"') != operation:
        raise ValidationFault("the SOAPAction header does not match the request.")

    fields = _to_value(request)
    return (
        operation,
        _credentials(root.find(f"{{{SOAP_NS}}}Header")),
        fields if isinstance(fields, dict) else {},
    )


def build_response(operation: str, data: dict[str, str]) -> str:
    """Build a success envelope.

    Args:
        operation (str): The operation name, such as ``"AuthoriseAndCapture"``.
        data (dict[str, str]): The response fields, in the order they should appear.

    Returns:
        str: The XML text with a ``pay:<operation>Response`` element.

    Example:
        >>> from atlas_voyages.api.adyenta.soap import build_response
        >>> xml = build_response("GetTransactionStatus", {"resultCode": "AUTHORISED"})
        >>> xml.startswith("<?xml"), "AUTHORISED" in xml
        (True, True)
    """
    children = "".join(f"<pay:{key}>{escape(value)}</pay:{key}>" for key, value in data.items())
    return _envelope(f"<pay:{operation}Response>{children}</pay:{operation}Response>")


def build_fault(fault: AdyentaFault) -> str:
    """Build a fault envelope.

    Args:
        fault (AdyentaFault): The fault to report.

    Returns:
        str: The XML text with a ``soap:Fault``.

    Example:
        >>> from atlas_voyages.api.adyenta.soap import build_fault
        >>> from atlas_voyages.core.adyenta.errors import InternalFault
        >>> "[905]" in build_fault(InternalFault())
        True
    """
    return _envelope(
        f"<soap:Fault><faultcode>{fault.faultcode}</faultcode>"
        f"<faultstring>{escape(fault.faultstring)}</faultstring></soap:Fault>"
    )


def _envelope(body: str) -> str:
    """Wrap a body in the SOAP envelope with both namespaces declared."""
    return (
        f'{_XML_DECLARATION}<soap:Envelope xmlns:soap="{SOAP_NS}" xmlns:pay="{PAY_NS}">'
        f"<soap:Body>{body}</soap:Body></soap:Envelope>"
    )
