"""Build ``compose/openapi/openapi.yaml`` from the three apps.

One document, three sections (OpenAPI tags): the gateway, Stripely and Adyenta. The gateway and
Stripely paths come from the FastAPI apps, so they cannot drift from the code. Adyenta is SOAP, so
its single operation is written here.

Each section has its own ``servers`` entry. The paths are relative (``/gateway``, ``/stripely``,
``/adyenta``) and are proxied by the ``openapi`` container to the ``atlas_voyages`` container, so
the browser needs no CORS and the Swagger UI "Try it out" button works.

Usage:
    python tools/build_openapi.py
"""

from __future__ import annotations

import copy
import pathlib

import yaml

from atlas_voyages.api.adyenta.app import create_app as adyenta_app
from atlas_voyages.api.gateway.app import create_app as gateway_app
from atlas_voyages.api.stripely.app import create_app as stripely_app
from atlas_voyages.core.gateway.settings import Context, Settings

OUT = pathlib.Path(__file__).resolve().parents[1] / "compose" / "openapi" / "openapi.yaml"

SECTIONS = {
    "Gateway": {
        "prefix": "Gateway",
        "server": "/gateway",
        "description": (
            "The Atlas Voyages payment gateway: one API for charges and refunds. It picks the PSP, "
            "fails over, and keeps the ledger. Send `Authorization: Bearer <GATEWAY_API_KEY>`."
        ),
    },
    "Stripely": {
        "prefix": "Stripely",
        "server": "/stripely",
        "description": (
            "Sandbox of the Stripely PSP (JSON over REST). Send "
            "`Authorization: Bearer <STRIPELY_API_KEY>`. Test cards: 4242424242424242 succeeds, "
            "4000000000000002 is a hard decline, 4000000000009995 is a soft decline."
        ),
    },
    "Adyenta": {
        "prefix": "Adyenta",
        "server": "/adyenta",
        "description": (
            "Sandbox of the Adyenta PSP (SOAP 1.1). One endpoint; the operation is the SOAPAction "
            "header and the first element of the body. Credentials travel in the SOAP header."
        ),
    },
}


def rename_refs(node: object, prefix: str) -> object:
    """Prefix every ``#/components/schemas/X`` reference so the three sections cannot clash."""
    if isinstance(node, dict):
        return {
            key: (
                value.replace("#/components/schemas/", f"#/components/schemas/{prefix}")
                if key == "$ref" and isinstance(value, str)
                else rename_refs(value, prefix)
            )
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [rename_refs(item, prefix) for item in node]
    return node


def from_app(app: object, section: str, security: str) -> tuple[dict, dict]:
    """Return ``(paths, schemas)`` of one FastAPI app, tagged and prefixed for ``section``."""
    spec = copy.deepcopy(app.openapi())
    prefix = SECTIONS[section]["prefix"]
    paths = {}

    for path, operations in spec["paths"].items():
        item = {"servers": [{"url": SECTIONS[section]["server"]}]}

        for method, operation in operations.items():
            operation = rename_refs(operation, prefix)
            operation["tags"] = [section]
            operation["operationId"] = f"{section.lower()}_{operation['operationId']}"
            operation["security"] = [{security: []}] if path != "/health" else []
            item[method] = operation

        paths[path] = item

    schemas = {
        f"{prefix}{name}": rename_refs(schema, prefix)
        for name, schema in spec.get("components", {}).get("schemas", {}).items()
    }
    return paths, schemas


ENVELOPE = """<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:pay="http://payment.adyenta.com/v12">
  <soap:Header>
    <pay:Security>
      <pay:Username>AtlasVoyages_TEST</pay:Username>
      <pay:Password>sandbox-secret</pay:Password>
    </pay:Security>
  </soap:Header>
  <soap:Body>
%s
  </soap:Body>
</soap:Envelope>
"""

ADYENTA_EXAMPLES = {
    "CreateCardToken": (
        "<pay:CreateCardTokenRequest>\n"
        "      <pay:merchantAccount>AtlasVoyages</pay:merchantAccount>\n"
        "      <pay:card>\n"
        "        <pay:number>4242424242424242</pay:number>\n"
        "        <pay:expiryMonth>08</pay:expiryMonth>\n"
        "        <pay:expiryYear>2029</pay:expiryYear>\n"
        "        <pay:cvc>123</pay:cvc>\n"
        "      </pay:card>\n"
        "    </pay:CreateCardTokenRequest>"
    ),
    "AuthoriseAndCapture": (
        "<pay:AuthoriseAndCaptureRequest>\n"
        "      <pay:merchantAccount>AtlasVoyages</pay:merchantAccount>\n"
        "      <pay:merchantReference>BKG-1</pay:merchantReference>\n"
        "      <pay:amount><pay:value>10.50</pay:value><pay:currency>USD</pay:currency></pay:amount>\n"
        "      <pay:cardToken>tok_ad_replace_me</pay:cardToken>\n"
        "    </pay:AuthoriseAndCaptureRequest>"
    ),
    "RefundTransaction": (
        "<pay:RefundTransactionRequest>\n"
        "      <pay:merchantAccount>AtlasVoyages</pay:merchantAccount>\n"
        "      <pay:originalPspReference>replace-me</pay:originalPspReference>\n"
        "      <pay:amount><pay:value>4.00</pay:value><pay:currency>USD</pay:currency></pay:amount>\n"
        "    </pay:RefundTransactionRequest>"
    ),
    "GetTransactionStatus": (
        "<pay:GetTransactionStatusRequest>\n"
        "      <pay:pspReference>replace-me</pay:pspReference>\n"
        "    </pay:GetTransactionStatusRequest>"
    ),
}


def adyenta_paths() -> dict:
    """Return the single SOAP operation, with one example envelope per SOAP operation."""
    examples = {
        name: {"summary": name, "value": ENVELOPE % body} for name, body in ADYENTA_EXAMPLES.items()
    }
    xml = {"schema": {"type": "string"}, "examples": examples}
    return {
        "/soap/Payment/v12": {
            "servers": [{"url": SECTIONS["Adyenta"]["server"]}],
            "post": {
                "tags": ["Adyenta"],
                "summary": "Adyenta payment service (SOAP 1.1)",
                "description": (
                    "Operations: `CreateCardToken`, `AuthoriseAndCapture`, `RefundTransaction` and "
                    "`GetTransactionStatus`. Amounts are decimal strings in major units. A SOAP "
                    "fault is answered with HTTP 500, as SOAP 1.1 says. Pick an example in the "
                    "request body list and set the `SOAPAction` header to the same operation name, "
                    'in quotes, for example `"CreateCardToken"`.'
                ),
                "operationId": "adyenta_payment",
                "security": [],
                "parameters": [
                    {
                        "name": "SOAPAction",
                        "in": "header",
                        "required": False,
                        "schema": {"type": "string", "example": '"CreateCardToken"'},
                        "description": "The operation name, in quotes. Must match the body.",
                    }
                ],
                "requestBody": {"required": True, "content": {"text/xml": xml}},
                "responses": {
                    "200": {
                        "description": "The SOAP response envelope.",
                        "content": {"text/xml": {"schema": {"type": "string"}}},
                    },
                    "500": {
                        "description": "A SOAP fault (bad credentials, bad request, unknown token).",
                        "content": {"text/xml": {"schema": {"type": "string"}}},
                    },
                },
            },
        }
    }


def build() -> dict:
    """Return the whole OpenAPI document."""
    gateway = gateway_app(Context(Settings(api_key="docs-only")))
    paths, schemas = {}, {}

    for app, section, security in (
        (gateway, "Gateway", "gatewayKey"),
        (stripely_app(), "Stripely", "stripelyKey"),
    ):
        part_paths, part_schemas = from_app(app, section, security)
        clash = paths.keys() & part_paths.keys()
        assert not clash, f"the sections share paths: {clash}"
        paths |= part_paths
        schemas |= part_schemas

    paths |= adyenta_paths()
    adyenta_app()  # the app must still build, so the docs fail loudly if it does not

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Atlas Voyages payment services",
            "version": "1.0.0",
            "description": (
                "The three services that run in the `atlas_voyages` container: the **gateway** "
                "(port 4000) and the **Stripely** (4001) and **Adyenta** (4002) sandbox PSPs. "
                "Generated by `tools/build_openapi.py`; do not edit by hand. "
                "Requests go through the `openapi` container, which forwards them to the "
                "`atlas_voyages` container."
            ),
        },
        "tags": [{"name": name, "description": s["description"]} for name, s in SECTIONS.items()],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "gatewayKey": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "GATEWAY_API_KEY",
                },
                "stripelyKey": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "STRIPELY_API_KEY",
                },
            },
            "schemas": schemas,
        },
    }


def main() -> None:
    """Write the document."""
    document = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    header = "# Generated by tools/build_openapi.py. Do not edit by hand.\n"
    OUT.write_text(header + yaml.safe_dump(document, sort_keys=False, width=100))
    print(f"wrote {OUT} ({len(document['paths'])} paths)")


if __name__ == "__main__":
    main()
