# check-endpoint Prometheus exporter image.
#
# check-endpoint.py needs pycurl, which is a compiled binding to libcurl.
# pycurl's manylinux wheel bundles its own libcurl and OpenSSL, so the image
# installs that and needs no compiler and no libcurl package.
#
# Build from the REPOSITORY ROOT (so check-endpoint.py is in the context):
#   docker build -f contrib/check-endpoint-exporter/Dockerfile -t check-endpoint-exporter .
#
# Or build from this directory (a copy of the script lives here too):
#   docker build -t check-endpoint-exporter .

# Pinned so the image is reproducible; matches contrib/check-endpoint-cli.
ARG PYCURL_VERSION=7.47.0

FROM python:3.12-slim
ARG PYCURL_VERSION

# ca-certificates is required for TLS verification (the probe verifies
# certificates by default).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# --only-binary: a missing wheel fails the build rather than falling back to
# a source build with no compiler. pip is only needed to place the wheel; it
# carries its own CVEs and nothing uses it at runtime.
RUN pip install --no-cache-dir --only-binary=:all: "pycurl==${PYCURL_VERSION}" \
 && pip uninstall --yes pip setuptools wheel

WORKDIR /app
COPY check-endpoint.py /app/check-endpoint.py
RUN chmod 0755 /app/check-endpoint.py \
    && ln -s check-endpoint.py /app/check-endpoint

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
ENTRYPOINT ["python", "/app/check-endpoint.py"]
CMD ["--help"]
