Overview
========

Layers
------

``atlas_voyages.api``
    HTTP only. It parses requests, calls the core and shapes answers. No business logic.

``atlas_voyages.core``
    All the logic and all the database work: payments, refunds, PSP selection, the ledger and
    reports. One function per use case, each in its own ``service`` module.

``atlas_voyages.integrations``
    One client per PSP, behind one interface (:class:`atlas_voyages.integrations.types.PspClient`).
    The clients know the vendor's wire format and nothing about the database.

``atlas_voyages.models``
    SQLAlchemy tables, with soft delete, bind keys and an append-only ledger.

Money
-----

* Amounts are **integers in minor units** (1050 is 10.50) with an ISO currency code. There are
  no floats anywhere. Adyenta writes decimals (``"10.50"``) and Stripely minor integers. The
  clients convert at the edge.
* Net is **charges minus refunds**, per currency. Currencies are never added together. Vendor
  fees are not subtracted.
* The ledger is append-only. A charge is a positive row, a refund a negative one. An attempt has
  at most one charge row and a refund at most one refund row, so a retried posting cannot count
  twice.

A payment
---------

1. The caller sends ``POST /v1/payments`` with an ``Idempotency-Key``. A repeat of the same
   request returns the first answer. The same key with other parameters is a conflict.
2. The gateway picks PSPs that are enabled, serve the region and currency, hold a token for the
   card and have not been seen down recently. They are ordered by priority. The caller may name a
   PSP.
3. For each PSP in turn, an attempt row (with its own idempotency key) is saved **before** the
   call. No database transaction is open during the call.
4. What happens next depends on the outcome:

   ``succeeded``
       The payment succeeds and the charge is posted to the ledger, in one transaction.
   ``soft_decline``, ``unavailable``, ``invalid_request``, ``auth_error``
       Try the next PSP, until the deadline (the fare's expiry) passes.
   ``hard_decline``
       Stop. The payment fails.
   ``unknown``
       The money may have moved. Stripely, which supports idempotency keys, is asked again with
       the same key. If it is still unknown, or at once for Adyenta, the payment is held as
       ``needs_reconciliation``. **No other PSP is tried**, since that could charge twice.

Refunds
-------

The amount is always explicit and is limited to what is left. Refunds that are pending or
unknown hold their amount, so two refunds cannot take the same money. A refund the PSP did not
confirm is never sent again.

Defaults chosen
---------------

These are the business defaults the code uses. Change them in
:class:`atlas_voyages.core.gateway.settings.Settings`.

* Failover window: the caller's ``expires_at``, otherwise 300 seconds, at most 3600.
* A PSP seen down is skipped for 60 seconds.
* A named PSP that is down is an error (``psp_unavailable``) unless ``allow_fallback`` is set.
* One token per PSP per card, created when the card is saved.
* Unknown outcomes are held for reconciliation. Nothing resolves them yet.
