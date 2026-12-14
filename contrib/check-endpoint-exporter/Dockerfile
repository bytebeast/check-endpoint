# check-endpoint Prometheus exporter image.
#
# check-endpoint needs pycurl, which is a compiled binding to libcurl. It is
# compiled in a build stage against Debian trixie's libcurl, which has HTTP/3
# (OpenSSL 3.5's QUIC stack plus nghttp3); PyPI's manylinux wheel bundles a
# libcurl without it.
#
# Build from the REPOSITORY ROOT (so check-endpoint is in the context):
#   docker build -f contrib/check-endpoint-exporter/Dockerfile -t check-endpoint-exporter .
#
# Or build from this directory (a copy of the script lives here too):
#   docker build -t check-endpoint-exporter .

# Pinned so the image is reproducible; matches contrib/check-endpoint-cli.
ARG PYCURL_VERSION=7.47.0

FROM python:3.12-slim AS build
ARG PYCURL_VERSION
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gcc \
      libc6-dev \
      libcurl4-openssl-dev \
 && rm -rf /var/lib/apt/lists/*
RUN pip wheel --no-cache-dir --no-binary=pycurl --wheel-dir /wheels \
      "pycurl==${PYCURL_VERSION}"

FROM python:3.12-slim

# ca-certificates is required for TLS verification (the probe verifies
# certificates by default). libcurl4t64 is the libcurl pycurl was compiled
# against in the build stage.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      libcurl4t64 \
 && rm -rf /var/lib/apt/lists/*

# The bind mount keeps the wheel out of the image layers. The HTTP/3 check
# (CURL_VERSION_HTTP3, bit 25) fails the build if a base image bump ever brings
# a libcurl without it. pip is only needed to place the wheel; it carries its
# own CVEs and nothing uses it at runtime.
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index /wheels/pycurl-*.whl \
 && python -c "import pycurl, sys; sys.exit(0 if pycurl.version_info()[4] & (1 << 25) else 'no HTTP/3: ' + pycurl.version)" \
 && pip uninstall --yes pip setuptools wheel

WORKDIR /app
COPY check-endpoint /app/check-endpoint
RUN chmod 0755 /app/check-endpoint

# Run as an unprivileged user.
RUN useradd --system --uid 10001 --no-create-home exporter
USER 10001

# Default exporter port (override with --prometheus-port).
EXPOSE 9109

# /healthz answers without probing the target; any other path runs a probe.
# NOTE: if you change --prometheus-port, override this HEALTHCHECK too.
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:9109/healthz').read()"]

# The script is the entrypoint; pass the daemon flags and target URL as args.
# Example:
#   docker run -p 9109:9109 check-endpoint-exporter \
#     --prometheus --prometheus-bind 0.0.0.0 https://example.com
ENTRYPOINT ["python", "/app/check-endpoint"]
CMD ["--help"]
