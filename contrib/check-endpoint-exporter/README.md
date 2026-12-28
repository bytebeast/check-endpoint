# check-endpoint-exporter

Run [`check-endpoint`](../../check-endpoint) as a Prometheus exporter.

The core script is a CLI tool. Its `--prometheus` flag turns it into a small
pull-based exporter: it serves metrics over HTTP and **re-probes the target on
every scrape**, so Prometheus always pulls fresh per-phase timing (DNS, TCP,
TLS, time-to-first-byte, download, total), the HTTP status, response size, and
the TLS certificate expiry.

This directory holds everything needed to build and run that exporter mode in a
container and on Kubernetes. It is optional and self-contained, which is why it
lives under `contrib/` rather than next to the script.

## Layout

```
contrib/check-endpoint-exporter/
├── README.md                 # this file
├── Dockerfile                # image (pycurl built against Debian's libcurl, non-root)
├── .dockerignore
├── docker-compose.yml        # local test
├── check-endpoint            # copy of the script, so this dir builds standalone
├── kubernetes/               # plain manifests (no Helm)
│   ├── deployment.yaml
│   ├── service.yaml
│   └── servicemonitor.yaml
└── helm/
    └── check-endpoint-exporter/   # Helm chart
        ├── Chart.yaml
        ├── values.yaml
        ├── dashboards/
        │   └── check-endpoint.json   # Grafana dashboard
        └── templates/
```

## Metrics

Every scrape runs `-c` probes (default 1) and exposes:

| Metric                                                            | Type  | Meaning                                             |
| ----------------------------------------------------------------- | ----- | --------------------------------------------------- |
| `check_endpoint_up`                                               | gauge | `1` if the most recent probe succeeded, else `0`    |
| `check_endpoint_http_response_code`                               | gauge | HTTP status of the last successful probe            |
| `check_endpoint_dns_seconds`                                      | gauge | DNS lookup time                                     |
| `check_endpoint_tcp_connect_seconds`                              | gauge | TCP connect time                                    |
| `check_endpoint_tls_handshake_seconds`                            | gauge | TLS handshake time (absent on plain HTTP)           |
| `check_endpoint_pretransfer_seconds`                              | gauge | Connect-ready to request-sent                       |
| `check_endpoint_upload_seconds`                                   | gauge | Request body upload time (only with `-d`)           |
| `check_endpoint_first_byte_seconds`                               | gauge | Time to first byte (after the upload, with `-d`)    |
| `check_endpoint_body_download_seconds`                            | gauge | Body download time                                  |
| `check_endpoint_total_seconds`                                    | gauge | Total request time                                  |
| `check_endpoint_response_bytes`                                   | gauge | Response body size                                  |
| `check_endpoint_total_seconds_samples`                            | gauge | Successful probes the percentiles are computed from |
| `check_endpoint_total_seconds_p50/p90/p95/p99`                    | gauge | Per-scrape percentiles, each only once there are enough samples: p50 from 2, p90 from 10, p95 from 20, p99 from 100 (set with `-c`) |
| `check_endpoint_tls_expiry_days`                                  | gauge | Days until the TLS certificate expires (HTTPS only) |
| `check_endpoint_last_error{reason="..."}`                         | gauge | `1` with the failure reason (`conn-fail`, `tls-fail`, `to`, ...) when the most recent probe failed; absent otherwise |
| `check_endpoint_scrape_probes` / `check_endpoint_scrape_probe_failures` | gauge | Probes run / failed this scrape          |
| `check_endpoint_scrape_reused_probes`                             | gauge | Probes this scrape that went out on an already-open connection (only with `--reuse`) |
| `check_endpoint_scrape_cpu_throttled_periods`                     | gauge | CFS periods the exporter was CPU-throttled during this scrape's probes. Nonzero means the timings include time descheduled by a CPU limit. Absent when there is no cgroup CPU quota to read |
| `check_endpoint_requests_total` / `check_endpoint_failures_total` | counter | Probes run / failed since the exporter started; use with `rate()` |
| `check_endpoint_exporter_info{version="...",args="..."}`          | gauge | Always `1`. `args` is the exporter's command line, with `Authorization`-style headers, `-b` cookie literals, `-d` bodies (not `@file`) and URL credentials redacted |
| `check_endpoint_exporter_start_time_seconds`                     | gauge | Unix time the exporter process started. Lets dashboards tell a restart from a failed scrape |

> **Changed in 3.0.0:** `check_endpoint_requests_total` and
> `check_endpoint_failures_total` used to be per-scrape gauges, which broke
> Prometheus naming rules (`_total` is reserved for counters; `promtool check
> metrics` rejected them). They are now true counters, and the per-scrape
> values moved to `check_endpoint_scrape_probes` and
> `check_endpoint_scrape_probe_failures`. `check_endpoint_up` now follows the
> most recent probe, as documented; before, it stayed `1` if any probe in the
> scrape succeeded.

All series are labeled `url` and `host`, with credentials in the URL shown as
`<redacted>`. The server answers metrics on **any**
path except `/healthz`; `/metrics` is used by convention. Every metrics request
runs a probe, so point liveness and readiness checks at `/healthz`, which
answers `200` without touching the target.

### Cold vs warm connections (`--reuse`)

By default every probe opens its own connection, so every number is what a new
client sees. Add `--reuse` with `probe.count` of 2 or more to also measure a
warm connection: each scrape opens one connection, sends the rest of its probes
on it, and closes it when the scrape ends.

- **Every scrape starts cold.** No connection is held open between scrapes. A
  connection left idle for a scrape interval would be closed by a keep-alive or
  load balancer idle timeout some of the time and not others, and the metrics
  would flap between cold and warm.
- **The per-phase gauges and `check_endpoint_total_seconds_*` percentiles get a
  `connection` label**, `"new"` for the cold probe and `"reused"` for the warm
  ones. The `reused` series has no `dns`, `tcp_connect` or `tls_handshake`
  gauge, because those phases never ran. With the usual single cold probe per
  scrape, percentiles only appear on the `reused` series.
- **`check_endpoint_scrape_reused_probes`** counts the warm probes. If it is
  lower than `probe.count - 1`, connections were closed mid-scrape (keep-alive
  limits, idle timeouts, or a failed probe).

Without `--reuse` there is no `connection` label at all, so switching it on
replaces the unlabelled series with labelled ones. Update dashboards and alerts
at the same time.

```yaml
probe:
  count: 5
  extraArgs: [--reuse]
```

```promql
# what connection setup adds for a new client
check_endpoint_total_seconds{connection="new"}
  - ignoring(connection) check_endpoint_total_seconds{connection="reused"}
```

## Build the image

Build from the **repository root** so the Dockerfile can copy the script:

```bash
docker build -f contrib/check-endpoint-exporter/Dockerfile -t check-endpoint-exporter:latest .
```

Or build from this directory (it contains a copy of the script):

```bash
cd contrib/check-endpoint-exporter
docker build -t check-endpoint-exporter:latest .
```

Released images are published as `ghcr.io/bytebeast/check-endpoint-exporter`
(`3.0.0`, `3.0`, `3`, `latest`), and the chart defaults to the release matching
its `appVersion`, so you only need your own build for local changes.

## Run with Docker

```bash
docker run --rm -p 9109:9109 check-endpoint-exporter:latest \
  --prometheus --prometheus-bind 0.0.0.0 https://example.com

# in another terminal
curl localhost:9109/metrics
```

Or `docker compose up --build` (edit the target URL in `docker-compose.yml`
first). Extra probe flags go after the URL-less options, e.g. add `--http2` or
`-H "Authorization: Bearer TOKEN"` or `-c 10` (per-scrape percentiles).

## Deploy to Kubernetes with Helm

```bash
helm upgrade --install check-endpoint \
  contrib/check-endpoint-exporter/helm/check-endpoint-exporter \
  --namespace monitoring --create-namespace \
  --set target.url=https://example.com \
  --set serviceMonitor.enabled=true      # if you run the Prometheus Operator
```

Common values (see `values.yaml` for the full list):

| Value                             | Default                          | Purpose                                     |
| --------------------------------- | -------------------------------- | ------------------------------------------- |
| `target.url`                      | `https://example.com`            | Endpoint to probe (**set this**)            |
| `probe.count`                     | `1`                              | Probes per scrape; `>1` adds percentiles    |
| `probe.timeout`                   | `8`                              | Per-request timeout (seconds); keep `count` x `timeout` under `serviceMonitor.scrapeTimeout` |
| `probe.extraArgs`                 | `[]`                             | Any extra flags, e.g. `{--http2}`           |
| `image.repository` / `image.tag`  | `ghcr.io/bytebeast/...` / appVersion | Image                                   |
| `exporter.port` / `exporter.path` | `9109` / `/metrics`              | Listen port / scrape path                   |
| `serviceMonitor.enabled`          | `false`                          | Create a Prometheus Operator ServiceMonitor |
| `service.prometheusAnnotations`   | `false`                          | Add `prometheus.io/*` scrape annotations    |
| `grafanaDashboard.enabled`        | `false`                          | Ship the Grafana dashboard as a ConfigMap for the Grafana sidecar. Enable on one release only |
| `grafanaDashboard.labels`         | `{grafana_dashboard: "1"}`       | Labels the sidecar selects dashboards by    |

To probe several endpoints, install the chart multiple times with different
release names and `target.url` values:

```bash
helm upgrade --install check-endpoint-api  ./helm/check-endpoint-exporter --set target.url=https://api.example.com ...
helm upgrade --install check-endpoint-web  ./helm/check-endpoint-exporter --set target.url=https://www.example.com ...
```

## Deploy without Helm

Edit the image and URL in `kubernetes/deployment.yaml`, then:

```bash
kubectl apply -n monitoring -f contrib/check-endpoint-exporter/kubernetes/deployment.yaml
kubectl apply -n monitoring -f contrib/check-endpoint-exporter/kubernetes/service.yaml
# Prometheus Operator users:
kubectl apply -n monitoring -f contrib/check-endpoint-exporter/kubernetes/servicemonitor.yaml
```

## Wire up Prometheus

**Prometheus Operator (ServiceMonitor):** enable `serviceMonitor.enabled` (Helm)
or apply `kubernetes/servicemonitor.yaml`. Make sure its labels match your
Prometheus `serviceMonitorSelector`.

**Plain Prometheus (static or kubernetes_sd):** the Service carries the classic
annotations when `service.prometheusAnnotations=true`. For a static scrape:

```yaml
scrape_configs:
  - job_name: check-endpoint
    metrics_path: /metrics
    static_configs:
      - targets: ["check-endpoint-exporter.monitoring.svc:9109"]
```

## Grafana dashboard

[`check-endpoint.json`](helm/check-endpoint-exporter/dashboards/check-endpoint.json) covers every
exporter Prometheus scrapes. Pick targets with the `job`, `url` and `instance`
dropdowns. The top table lists each exporter with its version and args, and the
"Exporter started / args changed" annotation marks the time series when an
exporter starts, restarts or its args change. A failed scrape shorter than 10
minutes does not count as a start. The phase breakdown repeats once per
selected URL.

Import it from **Dashboards > New > Import**, or provision it from a file. It
asks for a Prometheus data source through its `datasource` dropdown.

With the Grafana sidecar (kube-prometheus-stack), let the chart ship it as a
ConfigMap:

```bash
helm upgrade --install check-endpoint-api ./helm/check-endpoint-exporter \
  --set target.url=https://api.example.com \
  --set grafanaDashboard.enabled=true
```

- **Enable it on one release only.** The dashboard already covers every
  exporter, and each release would ship another copy with the same dashboard
  uid.
- **Namespace:** the sidecar watches Grafana's own namespace by default.
  Install that release there, or set the sidecar's `searchNamespace` to `ALL`.
- If your sidecar selects on a different label, override
  `grafanaDashboard.labels`.

## Example alerts

```yaml
groups:
  - name: check-endpoint
    rules:
      - alert: EndpointDown
        expr: check_endpoint_up == 0
        for: 2m
        labels: { severity: critical }
        annotations:
          summary: "{{ $labels.url }} is failing probes"

      - alert: EndpointFailureRate
        expr: rate(check_endpoint_failures_total[10m]) / rate(check_endpoint_requests_total[10m]) > 0.1
        for: 10m
        labels: { severity: warning }
        annotations:
          summary: "{{ $labels.url }} failing over 10% of probes"

      - alert: EndpointSlowTTFB
        expr: check_endpoint_first_byte_seconds > 1
        for: 5m
        labels: { severity: warning }
        annotations:
          summary: "{{ $labels.url }} TTFB above 1s"

      - alert: TLSCertExpiringSoon
        expr: check_endpoint_tls_expiry_days < 15
        labels: { severity: warning }
        annotations:
          summary: "{{ $labels.url }} certificate expires in {{ $value }} days"
```

## Notes

- **CA certificates**: the probe verifies TLS by default, so the image ships
  `ca-certificates`. To test an internal/self-signed endpoint, add `-k` via
  `probe.extraArgs`.
- **Security**: the container runs as uid 10001, non-root, with a read-only root
  filesystem, no added capabilities, and `RuntimeDefault` seccomp. It needs no
  persistent storage.
- **No CPU limit**: the chart and manifests set a CPU request but no CPU limit,
  because CFS throttling stalls the prober mid-probe and that time is reported
  as network latency. If a `LimitRange` injects one anyway,
  `check_endpoint_scrape_cpu_throttled_periods` going above 0 tells you.
- **One target per instance**: like the blackbox exporter's simplest setup, each
  deployment probes one URL. Run multiple releases for multiple targets.
- **HEALTHCHECK / probes** assume port 9109. If you change `--prometheus-port`,
  update the container `HEALTHCHECK` and `exporter.port` accordingly.
