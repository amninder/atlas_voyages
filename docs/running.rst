Running and configuring
=======================

Make targets
------------

.. code-block:: console

   $ make help

``make init``
    Install the development requirements (``requires/dev.txt``) into the active virtualenv.
``make lint`` and ``make format``
    Check the code with ruff, or reformat it.
``make test`` and ``make coverage``
    Run the test suite, with or without a coverage report.
``make docs`` and ``make docs-clean``
    Build these docs with warnings as errors, or remove the build.
``make gateway``, ``make stripely-mock``, ``make adyenta-mock``
    Run the gateway on port 4000 and the two sandboxes on ports 4001 and 4002.
``make migrate``, ``make migration MSG="..."``, ``make rollback``
    Apply, create or undo database migrations.
``make openapi``
    Regenerate ``compose/openapi/openapi.yaml``.
``make docker-up``, ``make docker-down``, ``make docker-logs``
    Run everything in Docker with PostgreSQL.
``make purge-deleted``
    Permanently delete rows that were soft-deleted (a nightly job).

Settings
--------

The gateway reads :class:`atlas_voyages.core.gateway.settings.Settings` from the environment.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Variable
     - Meaning
   * - ``GATEWAY_API_KEY``
     - Required. Callers send it as a Bearer token.
   * - ``GATEWAY_DATABASE_URL``
     - SQLAlchemy URL. In-memory SQLite by default.
   * - ``GATEWAY_DEFAULT_WINDOW_SECONDS``
     - Failover window when the caller gives none (300).
   * - ``GATEWAY_MAX_WINDOW_SECONDS``
     - The longest window a caller may ask for (3600).
   * - ``GATEWAY_HEALTH_WINDOW_SECONDS``
     - How long a PSP seen down is skipped (60).
   * - ``GATEWAY_UNKNOWN_REPLAYS``
     - Replays of an unknown charge at Stripely (2).
   * - ``GATEWAY_SEED_PSPS``
     - Whether to create the two PSP rows on start (true).
   * - ``STRIPELY_API_KEY``, ``STRIPELY_BASE_URL``
     - The Stripely client.
   * - ``ADYENTA_URL``, ``ADYENTA_USERNAME``, ``ADYENTA_PASSWORD``, ``ADYENTA_MERCHANT_ACCOUNT``
     - The Adyenta client.

Database and migrations
-----------------------

The gateway's schema is managed by Alembic (``atlas_voyages/migrations``). With a real
database, run ``make migrate`` before starting the gateway. It refuses to start on a database
that is not at the latest migration. With in-memory SQLite (tests and the playground) the
tables are created directly.

For production use PostgreSQL with ``postgresql+psycopg://user:pass@host:5432/atlas``. After
changing a model, run ``make migration MSG="what changed"`` and review the file it writes. A
test fails if the models and the migrations disagree.

Docker
------

``docker-compose.yaml`` runs the gateway, both sandboxes and PostgreSQL:

.. code-block:: console

   $ cp .env.example .env      # then change the passwords and keys
   $ make docker-up            # docker compose up --build -d
   $ make docker-logs
   $ make docker-down

The image (``compose/atlas_voyages/Dockerfile``) is based on ``python:3.13-alpine``. Its default
command starts **supervisord**, which keeps the three API services running and restarts any that
exit. Its configuration, ``compose/atlas_voyages/supervisord.conf``, is mounted into the container.
All logs go to the container's output at ``info`` level.

``.env`` holds every setting the services read (see ``.env.example``). It is ignored by git.
``docker-compose.yaml`` passes it to the container and builds the gateway's database URL from the
``POSTGRES_*`` values, so the gateway uses the ``postgres`` service. The gateway runs
``alembic upgrade head`` each time it starts.

The ports default to 4000 (gateway), 4001 (Stripely) and 4002 (Adyenta) and can be changed in
``.env``. PostgreSQL is published on ``127.0.0.1`` only. Inside the container:

.. code-block:: console

   $ docker compose exec atlas_voyages supervisorctl status
   $ docker compose exec atlas_voyages supervisorctl restart gateway

Swagger UI
~~~~~~~~~~

The ``openapi`` service serves Swagger UI at http://localhost:8080 (``OPENAPI_PORT``) from
``compose/openapi/openapi.yaml``. The endpoints are in three sections, one per provider: **Gateway**,
**Stripely** and **Adyenta**. Use *Authorize* to enter the gateway or Stripely key, then
*Try it out*.

The browser only talks to the ``openapi`` container. Its nginx forwards ``/gateway/``,
``/stripely/`` and ``/adyenta/`` to ports 4000, 4001 and 4002 of the ``atlas_voyages`` container over
the compose network, so the services need no CORS settings. The container's healthcheck calls all
three services, so it is only healthy when they are reachable.

The file is generated from the FastAPI apps (the Adyenta SOAP operation is written by hand in
``tools/build_openapi.py``). After changing an endpoint, run ``make openapi``. A test fails if the
file is out of date.
