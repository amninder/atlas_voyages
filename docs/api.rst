API reference
=============

The reference is generated from the docstrings. Every ``Example`` block is run by
``tests/test_docstring_examples.py``, so the snippets match what the code does.

Each page of examples assumes the names set up by :mod:`atlas_voyages.playground` (see
:doc:`ipython`).

Package and playground
----------------------

.. automodule:: atlas_voyages
   :no-members:

.. automodule:: atlas_voyages.playground
   :members:
   :show-inheritance:

Constants
---------

.. automodule:: atlas_voyages.constants
   :no-members:

.. automodule:: atlas_voyages.constants.cards
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.constants.crypto
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.constants.sandbox
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.constants.stripely
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.constants.adyenta
   :members:
   :show-inheritance:

Utilities
---------

.. automodule:: atlas_voyages.utils
   :no-members:

.. automodule:: atlas_voyages.utils.crypto
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.utils.luhn
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.utils.pan
   :members:
   :show-inheritance:

Models
------

.. automodule:: atlas_voyages.models
   :no-members:

.. automodule:: atlas_voyages.models.core
   :no-members:

.. automodule:: atlas_voyages.models.core.base
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.core.metadata
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.core.model
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.core.soft_delete
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.enums
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.mixins
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.payment
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.payment_method
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.psp
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.refund
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.ledger
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.stripely
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.models.adyenta
   :members:
   :show-inheritance:

PSP clients (integrations)
--------------------------

.. automodule:: atlas_voyages.integrations
   :no-members:

.. automodule:: atlas_voyages.integrations.types
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.errors
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.http
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.registry
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.stripely
   :no-members:

.. automodule:: atlas_voyages.integrations.stripely.client
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.stripely.mapping
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.adyenta
   :no-members:

.. automodule:: atlas_voyages.integrations.adyenta.client
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.adyenta.mapping
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.integrations.adyenta.soap
   :members:
   :show-inheritance:

Gateway core
------------

.. automodule:: atlas_voyages.core
   :no-members:

.. automodule:: atlas_voyages.core.uow
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway
   :no-members:

.. automodule:: atlas_voyages.core.gateway.settings
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway.errors
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway.auth
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway.database
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway.migrations
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.gateway.views
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.psp
   :no-members:

.. automodule:: atlas_voyages.core.psp.seed
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.psp.selection
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.psp.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.payment_methods
   :no-members:

.. automodule:: atlas_voyages.core.payment_methods.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.payments
   :no-members:

.. automodule:: atlas_voyages.core.payments.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.refunds
   :no-members:

.. automodule:: atlas_voyages.core.refunds.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.ledger
   :no-members:

.. automodule:: atlas_voyages.core.ledger.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.reports
   :no-members:

.. automodule:: atlas_voyages.core.reports.service
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.maintenance
   :no-members:

.. automodule:: atlas_voyages.core.maintenance.purge
   :members:
   :show-inheritance:

Sandbox core: shared
--------------------

.. automodule:: atlas_voyages.core.sandbox
   :no-members:

.. automodule:: atlas_voyages.core.sandbox.cards
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.sandbox.database
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.sandbox.uow
   :members:
   :show-inheritance:

Sandbox core: Stripely
----------------------

.. automodule:: atlas_voyages.core.stripely
   :no-members:

.. automodule:: atlas_voyages.core.stripely.settings
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.errors
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.auth
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.ids
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.database
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.uow
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.tokens
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.charges
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.stripely.refunds
   :members:
   :show-inheritance:

Sandbox core: Adyenta
---------------------

.. automodule:: atlas_voyages.core.adyenta
   :no-members:

.. automodule:: atlas_voyages.core.adyenta.settings
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.errors
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.auth
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.ids
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.amounts
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.database
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.tokens
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.transactions
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.core.adyenta.service
   :members:
   :show-inheritance:

HTTP API: shared
----------------

.. automodule:: atlas_voyages.api
   :no-members:

.. automodule:: atlas_voyages.api.dependencies
   :no-members:

.. automodule:: atlas_voyages.api.routers
   :no-members:

.. automodule:: atlas_voyages.api.schemas
   :no-members:

HTTP API: gateway
-----------------

.. automodule:: atlas_voyages.api.gateway
   :no-members:

.. automodule:: atlas_voyages.api.gateway.app
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.gateway.dependencies
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.gateway.routers
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.gateway.schemas
   :members:
   :show-inheritance:

HTTP API: Stripely sandbox
--------------------------

.. automodule:: atlas_voyages.api.stripely
   :no-members:

.. automodule:: atlas_voyages.api.stripely.app
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.stripely.dependencies
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.stripely.routers
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.stripely.schemas
   :members:
   :show-inheritance:

HTTP API: Adyenta sandbox
-------------------------

.. automodule:: atlas_voyages.api.adyenta
   :no-members:

.. automodule:: atlas_voyages.api.adyenta.app
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.adyenta.routers
   :members:
   :show-inheritance:

.. automodule:: atlas_voyages.api.adyenta.soap
   :members:
   :show-inheritance:
