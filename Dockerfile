# agent-meta fleet server -- minimal runtime image.
#
# Dependencies: the stdlib plus PyYAML 6.0.3, hash-pinned in requirements-fleet.txt.
# PyYAML is needed by `serve --config` (fleet.yaml is YAML); nothing else is installed.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

# Reproducible build: the documented build passes the last commit date (Git
# `%ct`) so date-derived output stays byte-stable across rebuilds. Empty or
# invalid values fall through safely in `_resolve_agent_meta_date`.
ARG SOURCE_DATE_EPOCH
ENV SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Hash-pinned install: --require-hashes refuses any artifact that differs from the pin.
COPY requirements-fleet.txt /tmp/requirements-fleet.txt
RUN pip install --no-cache-dir --no-compile --require-hashes --only-binary=:all: \
    -r /tmp/requirements-fleet.txt && rm /tmp/requirements-fleet.txt

# Only what `serve` needs: the server, its stdlib-only lib/ package and the UI page
# (loaded as ../docs/ui/fleet-ui.html relative to scripts/fleet-server.py).
COPY scripts /app/scripts
COPY docs/ui/fleet-ui.html /app/docs/ui/fleet-ui.html

# /data is the only writable path (read-only rootfs). Mode 0700 is mandatory: the
# server refuses a state dir that is group/other-accessible (SecurityRefusal, exit 2).
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin fleet \
    && install -d -m 0700 -o 10001 -g 10001 /data

USER fleet

VOLUME ["/data"]
EXPOSE 7430

# /healthz needs no token. TLS terminates in the container by default, so probe https
# first (self-signed aware) and fall back to http for the loopback-proxy variant.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=10s \
    CMD python3 -c "import ssl, urllib.request as u; u.urlopen('https://127.0.0.1:7430/healthz', timeout=5, context=ssl._create_unverified_context())" \
        || python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:7430/healthz', timeout=5)"

CMD ["python3", "scripts/fleet-server.py", "serve", "--host", "0.0.0.0", "--port", "7430", \
     "--state-dir", "/data", "--tls-cert", "/certs/tls.crt", "--tls-key", "/certs/tls.key"]
