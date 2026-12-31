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
        name: The element name without its namespace, such as
            ``AuthoriseAndCaptureResponse`` or ``Fault``.
        fields: Child elements of a response, name to text.
        faultstring: The ``faultstring`` of a fault, otherwise ``None``.
    """

    name: str
    fields: dict[str, str]
    faultstring: str | None = None

    @property
    def is_fault(self) -> bool:
        """Return whether the body is a ``soap:Fault``."""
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
        operation: The operation name, such as ``"AuthoriseAndCapture"``.
        username: Value for ``pay:Username``.
        password: Value for ``pay:Password``.
        fields: The request fields, in order.

    Returns:
        The XML text. The password is in it, so it must never be logged.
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
        text: The response body.

    Returns:
        The response element with its fields, or the fault.

    Raises:
        MalformedAnswer: Not XML, not a SOAP envelope, or the body is empty.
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
