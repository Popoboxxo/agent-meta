# agent-meta fleet server -- minimal runtime image.
#
# Dependencies: python:3.12-slim only. The server (scripts/fleet-server.py) imports
# lib.fleet_protocol -> lib.redaction and nothing else outside the stdlib, so PyYAML
# is NOT installed: PyYAML is a client-side requirement (sync/CLI), not a server one.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Reproducible build: the documented build passes the last commit date (Git
# `%ct`) so date-derived output stays byte-stable across rebuilds. Empty or
# invalid values fall through safely in `_resolve_agent_meta_date`.
ARG SOURCE_DATE_EPOCH
ENV SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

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
