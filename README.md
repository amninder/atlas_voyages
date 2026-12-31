# Atlas Voyages payment gateway

One standard API for charges and refunds. The gateway routes each payment to a payment service
provider (PSP), fails over when a PSP is down or declines softly, keeps a ledger of every money
movement, and reports what was taken net of refunds, per currency and per PSP.

There are no real PSP accounts, so the project also holds two sandbox PSPs: **Stripely** (JSON
over REST) and **Adyenta** (SOAP).

## Quick start

```console
$ python -m venv .venv && . .venv/bin/activate
$ make init          # install the development requirements
$ make test          # run the tests
$ make lint          # ruff
$ make docs          # build the docs in docs/_build/html
$ make help          # every target
```

Try it in IPython without starting any server:

```python
from atlas_voyages.playground import start

pg = start()
ctx, clients, method_id = pg.ctx, pg.clients, pg.method_id
```

Run the three servers (mocks first) and call the API with HTTPie:

```console
$ make stripely-mock
$ make adyenta-mock
$ GATEWAY_API_KEY=dev-key STRIPELY_API_KEY=sk_test_atlas_demo \
  ADYENTA_USERNAME=AtlasVoyages_TEST ADYENTA_PASSWORD=sandbox-secret make gateway
```

## Documentation

`make docs` builds the Sphinx docs (`docs/`) and fails on any warning. Start at
`docs/_build/html/index.html`. The pages cover the design, the IPython walkthrough, the HTTP API,
the settings and migrations, and an API reference generated from the docstrings.

Docstrings use the Google style. The `Example` blocks in them, and the IPython walkthrough, are
run by the tests (`tests/test_docstring_examples.py`).

## Layout

| Path | What it holds |
| --- | --- |
| `atlas_voyages/api` | HTTP only: the gateway and the two sandboxes (FastAPI) |
| `atlas_voyages/core` | All the logic and database work |
| `atlas_voyages/integrations` | One client per PSP |
| `atlas_voyages/models` | SQLAlchemy tables |
| `atlas_voyages/migrations` | Alembic migrations (`make migrate`) |
| `tests` | The test suite |
| `docs` | Sphinx sources |
