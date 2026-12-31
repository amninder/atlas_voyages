Trying the code in IPython
==========================

:mod:`atlas_voyages.playground` starts everything inside your Python process: the Stripely
and Adyenta sandboxes, the gateway database (in memory) and one saved test card. There are
no servers to run and nothing is left behind.

.. code-block:: console

   $ ipython

The first lines
---------------

.. code-block:: python

   from atlas_voyages.playground import start

   pg = start()
   ctx, clients, method_id, save_card = pg.ctx, pg.clients, pg.method_id, pg.save_card
   # ... try things ...
   pg.stop()    # when you are done

``ctx`` goes into every service. ``clients`` holds the two PSP clients. ``method_id`` is the
saved card ``4242 4242 4242 4242``. ``save_card(number)`` saves another test card. ``pg.namespace()`` returns every name the docstring
examples use (``ctx``, ``clients``, ``method_id``, ``card``, ``save_card``, ``stripely_ctx``
and ``adyenta_ctx``).

The walkthrough below is run by the tests, so it works as shown. It starts from
``ctx``, ``clients``, ``method_id`` and ``save_card`` as set up above.

Charge a card
-------------

>>> from atlas_voyages.core.payments.service import PaymentRequest, create_payment
>>> from atlas_voyages.models.enums import Region
>>> request = PaymentRequest(
...     idempotency_key="bkg-1",
...     payment_method_id=method_id,
...     amount_minor=1050,          # 10.50: money is always whole minor units
...     currency="USD",
...     region=Region.US,
...     merchant_reference="BKG-1",
... )
>>> payment, created = create_payment(ctx, request)
>>> payment["status"], created
('succeeded', True)
>>> [(a["psp"], a["outcome"]) for a in payment["attempts"]]
[('stripely', 'succeeded')]

Send the same request again. The idempotency key makes it a replay, so nothing is charged:

>>> again, created = create_payment(ctx, request)
>>> created, again["id"] == payment["id"]
(False, True)

Sandbox cards
-------------

Both sandboxes behave the same for these cards:

========================  =================================================================
Card                      What happens
========================  =================================================================
``4242 4242 4242 4242``   Succeeds.
``4000 0000 0000 9995``   Soft decline (insufficient funds). Another PSP may still accept.
``4000 0000 0000 9979``   Hard decline (stolen card). Final.
``4000 0000 0000 0119``   The PSP fails (HTTP 500 or fault 905). The outcome is unknown.
``4000 0000 0000 5900``   Hangs, then fails. The outcome is unknown.
========================  =================================================================

A soft decline is tried at the next PSP. When both decline, the payment fails:

>>> import dataclasses
>>> declined = save_card("4000000000009995")
>>> payment, _ = create_payment(ctx, dataclasses.replace(request, idempotency_key="bkg-3", payment_method_id=declined))
>>> payment["status"]
'failed'
>>> [(a["psp"], a["outcome"], a["decline_code"]) for a in payment["attempts"]]
[('stripely', 'soft_decline', 'insufficient_funds'), ('adyenta', 'soft_decline', '51')]

A hard decline stops at once:

>>> stolen = save_card("4000000000009979")
>>> payment, _ = create_payment(ctx, dataclasses.replace(request, idempotency_key="bkg-4", payment_method_id=stolen))
>>> payment["status"], [a["outcome"] for a in payment["attempts"]]
('failed', ['hard_decline'])

When the PSP fails and the outcome is unknown, the money may have moved. The gateway does
**not** try another PSP, because that could charge the card twice. The payment is held
for reconciliation:

>>> broken = save_card("4000000000000119")
>>> payment, _ = create_payment(ctx, dataclasses.replace(request, idempotency_key="bkg-5", payment_method_id=broken))
>>> payment["status"], [a["outcome"] for a in payment["attempts"]]
('needs_reconciliation', ['unknown'])

Refund
------

>>> from atlas_voyages.core.refunds.service import RefundRequest, create_refund
>>> from atlas_voyages.core.payments.service import get_payment
>>> first = get_payment(ctx, 1)
>>> refund, _ = create_refund(ctx, RefundRequest(first["id"], "refund-1", 400))
>>> refund["status"], refund["amount_minor"]
('succeeded', 400)
>>> view = get_payment(ctx, first["id"])
>>> view["status"], view["refunded_minor"], view["refundable_minor"]
('partially_refunded', 400, 650)

How much did we take
--------------------

Net is charges minus refunds, per currency, read from the ledger. Payments held for
reconciliation are listed separately, because the ledger holds only money that moved:

>>> from atlas_voyages.core.reports.service import net_report
>>> report = net_report(ctx)
>>> [(t["currency"], t["charges_minor"], t["refunds_minor"], t["net_minor"]) for t in report["totals"]]
[('USD', 1050, 400, 650)]
>>> report["unsettled"]["payments_needing_reconciliation"]
[{'currency': 'USD', 'count': 1, 'amount_minor': 1050}]

Look at the database
--------------------

>>> import sqlalchemy as sa
>>> from atlas_voyages.core.uow import unit_of_work
>>> from atlas_voyages.models import LedgerEntry
>>> with unit_of_work() as session:
...     rows = session.execute(sa.select(LedgerEntry.entry_type, LedgerEntry.amount_minor, LedgerEntry.psp_code)).all()
>>> [(kind.value, amount, psp) for kind, amount, psp in rows]
[('charge', 1050, 'stripely'), ('refund', -400, 'stripely')]

When the first PSP cannot take the payment
------------------------------------------

Leave Stripely out of the clients, as if it were down. The gateway tries it, gets
``unavailable``, and fails over to Adyenta:

>>> from atlas_voyages.core.psp.service import list_psps
>>> down = dataclasses.replace(ctx, clients={"adyenta": clients["adyenta"]})
>>> payment, _ = create_payment(down, dataclasses.replace(request, idempotency_key="bkg-2"))
>>> payment["status"]
'succeeded'
>>> [(a["psp"], a["outcome"]) for a in payment["attempts"]]
[('stripely', 'unavailable'), ('adyenta', 'succeeded')]

The gateway also remembers that Stripely looked down. For ``health_window_seconds`` (60 by
default) it does not try Stripely at all:

>>> payment, _ = create_payment(ctx, dataclasses.replace(request, idempotency_key="bkg-6"))
>>> [a["psp"] for a in payment["attempts"]]
['adyenta']
>>> [(p["code"], p["available"]) for p in list_psps(ctx)]
[('stripely', False), ('adyenta', True)]
