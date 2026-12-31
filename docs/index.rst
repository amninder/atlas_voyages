Atlas Voyages Payment Gateway
=============================

One standard API for charges and refunds. The gateway routes each payment to a payment
service provider (PSP), fails over to another PSP when one is down or declines softly, keeps a
ledger of every money movement, and can say how much was taken, net of refunds, per currency
and per PSP.

Atlas has API specifications for its PSPs but no real accounts, so this project holds two
sandbox PSPs (**Stripely**, JSON over REST, and **Adyenta**, SOAP) and the gateway in front of
them.

.. toctree::
   :maxdepth: 2
   :caption: Contents

   overview
   ipython
   http_api
   running
   api

Building the docs
-----------------

.. code-block:: console

   $ make init     # installs Sphinx with the other development requirements
   $ make docs     # builds docs/_build/html and fails on any warning

Open ``docs/_build/html/index.html``. ``make docs-clean`` removes the build.

Every docstring follows the Google style, which :mod:`sphinx.ext.napoleon` reads. The
``Example`` blocks in the docstrings and the walkthrough in :doc:`ipython` are run by the test
suite (``tests/test_docstring_examples.py``).

Indices
-------

* :ref:`genindex`
* :ref:`modindex`
