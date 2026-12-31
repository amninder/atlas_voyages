Using the HTTP API
==================

Start the servers in three terminals (the mocks first, because saving a card tokenizes it at
both):

.. code-block:: console

   $ make stripely-mock
   $ ADYENTA_LATENCY_MS=0 make adyenta-mock
   $ GATEWAY_API_KEY=dev-gateway-key STRIPELY_API_KEY=sk_test_atlas_demo \
     ADYENTA_USERNAME=AtlasVoyages_TEST ADYENTA_PASSWORD=sandbox-secret make gateway

The gateway listens on port 4000. Its interactive reference is at
``http://localhost:4000/docs``.

With `HTTPie <https://httpie.io>`_
----------------------------------

``name=value`` sends a string, ``name:=123`` a number, ``Header:value`` a header, ``name==value``
a query parameter.

.. code-block:: console

   $ gw() { http --ignore-stdin -A bearer -a dev-gateway-key "$@"; }

   $ http :4000/health
   $ gw GET :4000/v1/psps

   $ gw POST :4000/v1/payment-methods \
       card:='{"number":"4242424242424242","exp_month":8,"exp_year":2029,"cvc":"123"}'

   $ gw POST :4000/v1/payments Idempotency-Key:demo-1 \
       payment_method_id:=1 amount_minor:=1050 currency=USD region=us merchant_reference=BKG-1

   $ gw GET :4000/v1/payments/1

   $ gw POST :4000/v1/payments/1/refunds Idempotency-Key:demo-r1 amount_minor:=400 reason="bag lost"

   $ gw GET :4000/v1/reports/net
   $ gw GET :4000/v1/reports/net from==2026-12-01 to==2026-12-31

Repeating a request with the same ``Idempotency-Key`` returns ``200`` and the first answer
instead of ``201``. The same key with another amount is ``409 idempotency_key_reused``.

Errors
------

Every error has the same shape. Validation errors name the fields and never repeat a value, so a
card number cannot end up in a log.

.. code-block:: json

   {"error": {"code": "refund_exceeds_remaining", "message": "..."}}

========================  ======  ====================================================
Code                      Status  Meaning
========================  ======  ====================================================
authentication_required   401     The API key is missing or wrong.
invalid_request           422     The request does not match the schema.
card_rejected             422     Every PSP says the card is invalid.
refund_exceeds_remaining  422     The refund is more than what is left.
not_found                 404     No such payment.
idempotency_key_reused    409     The key was used for a different request.
no_eligible_psp           409     No PSP serves this region, currency and card.
psp_unavailable           409     The named PSP is down and fallback is not allowed.
payment_not_refundable    409     The payment has not succeeded, or is fully refunded.
upstream_unavailable      502     No PSP could tokenize the card.
========================  ======  ====================================================
