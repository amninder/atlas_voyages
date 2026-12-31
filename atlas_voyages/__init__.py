"""Atlas Voyages payment gateway.

One standard API for charges and refunds that routes each payment to a PSP, fails over
when a PSP is down and keeps a ledger of every money movement. The packages are layered:
``api`` (HTTP only), ``core`` (all logic and database work), ``integrations`` (PSP clients)
and ``models`` (tables).
"""
