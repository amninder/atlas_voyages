"""SOAP 1.1 for the Adyenta client: build requests, read answers.

Requests are built as text with every value escaped, so card numbers and references
cannot inject markup. Answers come from the network, so they are parsed with
``defusedxml``, which refuses DTDs and entity tricks.
"""

from __future__ import annotations

import dataclasses
import typing as t
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import defusedxml.ElementTree as safe_et
from defusedxml import DefusedXmlException

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
PAY_NS = "http://payment.adyenta.com/v12"

Fields = dict[str, t.Any]
"""Request fields in the order they must appear. A dict value is a child element."""


class MalformedAnswer(Exception):
    """The answer is not a SOAP envelope we can read."""


@dataclasses.dataclass(frozen=True)
class Answer:
    """What came back in the SOAP body.

    Attributes:
        name (str): The element name without its namespace, such as ``AuthoriseAndCaptureResponse``
            or ``Fault``.
        fields (dict[str, str]): Child elements of a response, name to text.
        faultstring (str | None): The ``faultstring`` of a fault, otherwise ``None``.
    """

    name: str
    fields: dict[str, str]
    faultstring: str | None = None

    @property
    def is_fault(self) -> bool:
        """Return whether the body is a ``soap:Fault``.

        Returns:
            bool: Whether the answer is a SOAP fault.

        Example:
            >>> from atlas_voyages.integrations.adyenta.soap import Answer
            >>> Answer("Fault", {}, "[905] Internal error").is_fault
            True
            >>> Answer("GetTransactionStatusResponse", {"resultCode": "AUTHORISED"}, None).is_fault
            False
        """
        return self.faultstring is not None


def _render(name: str, value: t.Any) -> str:
    """Render one ``pay:`` element, recursing into dicts."""
    if isinstance(value, dict):
        inner = "".join(_render(key, child) for key, child in value.items())
    else:
        inner = escape(str(value))

    return f"<pay:{name}>{inner}</pay:{name}>"


def build_request(operation: str, username: str, password: str, fields: Fields) -> str:
    """Build a request envelope with the ``Security`` header.

    Args:
        operation (str): The operation name, such as ``"AuthoriseAndCapture"``.
        username (str): Value for ``pay:Username``.
        password (str): Value for ``pay:Password``.
        fields (Fields): The request fields, in order.

    Returns:
        str: The XML text. The password is in it, so it must never be logged.

    Example:
        >>> from atlas_voyages.integrations.adyenta.soap import build_request
        >>> xml = build_request("GetTransactionStatus", "user", "pass", {"pspReference": "123"})
        >>> "GetTransactionStatusRequest" in xml, "<pay:pspReference>123</pay:pspReference>" in xml
        (True, True)
    """
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP_NS}" xmlns:pay="{PAY_NS}">'
        "<soap:Header><pay:Security>"
        f"<pay:Username>{escape(username)}</pay:Username>"
        f"<pay:Password>{escape(password)}</pay:Password>"
        "</pay:Security></soap:Header>"
        f"<soap:Body>{_render(f'{operation}Request', fields)}</soap:Body>"
        "</soap:Envelope>"
    )


def _local(tag: str) -> str:
    """Return a tag without its ``{namespace}`` part."""
    return tag.rpartition("}")[2]


def parse_answer(text: str) -> Answer:
    """Read the body of an answer.

    Args:
        text (str): The response body.

    Returns:
        Answer: The response element with its fields, or the fault.

    Raises:
        MalformedAnswer: Not XML, not a SOAP envelope, or the body is empty.

    Example:
        >>> from atlas_voyages.api.adyenta.soap import build_fault, build_response
        >>> from atlas_voyages.core.adyenta.errors import ValidationFault
        >>> from atlas_voyages.integrations.adyenta.soap import parse_answer
        >>> answer = parse_answer(build_response("GetTransactionStatus", {"resultCode": "AUTHORISED"}))
        >>> answer.is_fault, answer.fields
        (False, {'resultCode': 'AUTHORISED'})
        >>> parse_answer(build_fault(ValidationFault("bad"))).faultstring
        '[702] Request validation failed: bad'
    """
    try:
        root = safe_et.fromstring(text, forbid_dtd=True)
    except (ET.ParseError, DefusedXmlException, ValueError):
        raise MalformedAnswer from None

    body = root.find(f"{{{SOAP_NS}}}Body") if root.tag == f"{{{SOAP_NS}}}Envelope" else None

    if body is None or len(body) == 0:
        raise MalformedAnswer

    element = body[0]
    name = _local(element.tag)

    if name == "Fault":
        return Answer(name, {}, faultstring=(element.findtext("faultstring") or "").strip())

    return Answer(name, {_local(child.tag): (child.text or "").strip() for child in element})
