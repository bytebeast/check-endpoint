# check-endpoint interactive CLI image.
#
# The sibling image in contrib/check-endpoint-exporter/ is a long-lived daemon
# with a port and a healthcheck. This one is the opposite: a tool you invoke,
# either from a laptop like any other CLI, or from inside a cluster as a debug
# pod so you can probe an endpoint from the network that actually matters.
#
# Build from the REPOSITORY ROOT (so check-endpoint is in the context):
#   docker build -f contrib/check-endpoint-cli/Dockerfile -t check-endpoint .
#
# Multi-arch, since laptops are usually arm64 and clusters usually amd64:
#   docker buildx build --platform linux/amd64,linux/arm64 \
#       -f contrib/check-endpoint-cli/Dockerfile \
#       -t ghcr.io/bytebeast/check-endpoint:dev --push .

# Pinned so the image is reproducible: without this, a new pycurl release
# silently changes what gets installed. Bump deliberately.
ARG PYCURL_VERSION=7.47.0

# pycurl is compiled here against Debian trixie's libcurl, which has HTTP/3
# (OpenSSL 3.5's QUIC stack plus nghttp3). PyPI's manylinux wheel bundles a
# libcurl without it, so --http3-only would exit 2.
FROM python:3.12-slim AS build
ARG PYCURL_VERSION
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        libc6-dev \
        libcurl4-openssl-dev \
    && rm -rf /var/lib/apt/lists/*
RUN pip wheel --no-cache-dir --no-binary=pycurl --wheel-dir /wheels \
        "pycurl==${PYCURL_VERSION}"

FROM python:3.12-slim

# Extra diagnostic tools, off by default to keep the image small. Once you are
# exec'd into a pod, having dig and curl on hand to cross-check the probe is
# often worth the megabytes:
#   --build-arg EXTRA_PACKAGES="dnsutils curl iputils-ping"
#   --build-arg EXTRA_PACKAGES="ping netcat openssl"
#   --build-arg EXTRA_PACKAGES="mtr traceroute jq yq"

ARG EXTRA_PACKAGES=""

# ca-certificates - required for TLS verification, which is on by default.
#                   Without it EVERY https target returns <TLS-FAIL>, which
#                   looks identical to a genuinely broken certificate.
# libcurl4t64     - the libcurl pycurl was compiled against in the build stage.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libcurl4t64 \
        ${EXTRA_PACKAGES} \
    && rm -rf /var/lib/apt/lists/*

# The bind mount keeps the wheel out of the image layers. The HTTP/3 check
# (CURL_VERSION_HTTP3, bit 25) fails the build if a base image bump ever brings
# a libcurl without it, instead of shipping an image that silently lost it.
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index /wheels/pycurl-*.whl \
    && python -c "import pycurl, sys; sys.exit(0 if pycurl.version_info()[4] & (1 << 25) else 'no HTTP/3: ' + pycurl.version)" \
    # pip exists only to place that wheel. Nothing at runtime uses it, it
    # carries CVEs of its own (CVE-2025-8869, CVE-2026-6357, CVE-2026-3219,
    # CVE-2026-8643), and removing it also removes the only package-install
    # path inside a container that is otherwise read-only. `python -m ensurepip`
    # brings it back if you ever need it interactively.
    && pip uninstall --yes pip setuptools wheel

# Installed on PATH so an interactive session can type
# `check-endpoint https://...` exactly as you would on a laptop.
WORKDIR /usr/local/bin
COPY check-endpoint /usr/local/bin/check-endpoint
RUN chmod 0755 /usr/local/bin/check-endpoint

# Colour is auto-disabled when stdout is not a TTY, so this only has an effect
# under `docker run -it` or `kubectl exec -it`. Piping still gives clean text.
ENV TERM=xterm-256color

# Unprivileged, and /tmp as the working directory so --cookie-jar and other
# writes land somewhere that stays writable under readOnlyRootFilesystem
# (mount an emptyDir there - see debug-pod.yaml).
RUN useradd --system --uid 10001 --no-create-home probe
USER 10001
WORKDIR /tmp

# No EXPOSE and no HEALTHCHECK: this image is not a server. --prometheus still
# works if you want it, but the exporter image is the better fit for that.
#
# To get a shell instead of the probe:
#   docker run --rm -it --entrypoint bash check-endpoint
ENTRYPOINT ["check-endpoint"]
CMD ["--help"]
