# Atlas Voyages: the gateway and the two sandbox PSPs, run together by supervisord.
# Build from the repository root:  docker compose build
FROM python:3.13-alpine

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

WORKDIR /app

# Dependencies first, so a code change does not reinstall them. prod.txt holds the runtime
# requirements, the PostgreSQL driver and supervisord.
COPY requires/ requires/
RUN pip install -r requires/prod.txt

COPY alembic.ini ./
COPY atlas_voyages/ atlas_voyages/

# Run as an unprivileged user. Nothing is written to disk: logs go to stdout.
RUN adduser -D -u 10001 atlas
USER atlas

# gateway, Stripely sandbox, Adyenta sandbox
EXPOSE 4000 4001 4002

# The configuration is mounted by docker-compose.yaml at /etc/supervisord.conf.
CMD ["supervisord", "--nodaemon", "--configuration", "/etc/supervisord.conf"]
