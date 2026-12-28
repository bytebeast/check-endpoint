# Prometheus exporter

[Back to README](../README.md)

## Prometheus exporter (`--prometheus`)

`--prometheus` turns the tool into a small pull-based Prometheus exporter
instead of printing the table. It serves metrics over HTTP and **re-probes the
target on every scrape**, so Prometheus always pulls fresh per-phase timing,
HTTP status, response size, and TLS certificate expiry. It runs in the
foreground until `Ctrl+C`. Use `--prometheus-port` (default 9109) and
`--prometheus-bind` (default all interfaces) to control the listener.

```bash
# serve metrics on :9109, probing example.com on each scrape
./check-endpoint --prometheus --prometheus-port 9109 https://example.com
# then, from anywhere that can reach it:
curl localhost:9109/metrics
```

![check-endpoint --prometheus, scraped with curl](../images/prometheus.png)

Any `GET` path returns metrics and runs a probe; `/metrics` is the convention.
`/healthz` answers `200` without probing, so point liveness and readiness checks
there rather than at the target.

Each scrape runs `-c` probes (default 1), so `-c > 1` also exposes per-scrape
total-time percentiles (each one only once there are enough samples: p90 needs
`-c 10`, p95 `-c 20`, p99 `-c 100`; below that they would just repeat the max).
Exposed series include `check_endpoint_up` (the most recent probe), the
per-phase `*_seconds` gauges (plus `check_endpoint_upload_seconds` when probing
with `-d`), `check_endpoint_http_response_code`,
`check_endpoint_response_bytes`, (over HTTPS) `check_endpoint_tls_expiry_days`,
`check_endpoint_tls_verification_disabled`, and (when a cgroup CPU quota is
readable) `check_endpoint_scrape_cpu_throttled_periods`.
`check_endpoint_exporter_info` carries the exporter's version and its command
line as labels (auth headers, cookie literals, `-d` bodies and URL credentials
redacted), so a dashboard can show how each target is probed, and
`check_endpoint_exporter_start_time_seconds` marks when it started.

**Cold vs warm in the exporter:** with `--reuse` and `-c 2` or more, each
scrape opens one connection, sends the rest of its probes on it, and closes it
when the scrape ends. Every scrape therefore starts cold, and no idle connection
is held open against the target between scrapes, where a keep-alive or load
balancer idle timeout would make the result depend on luck. The per-phase
gauges and the total-time percentiles come in two series, labelled
`connection="new"` and `connection="reused"` (the warm series has no DNS, TCP
or TLS gauges), and `check_endpoint_scrape_reused_probes` counts the warm
probes. Without `--reuse` there is no `connection` label, so turning it on
changes the series your dashboards and alerts query.

```promql
# what connection setup adds for a new client
check_endpoint_total_seconds{connection="new"}
  - ignoring(connection) check_endpoint_total_seconds{connection="reused"}
```

`check_endpoint_tls_verification_disabled` is `1` when the exporter is running
with `-k`. Alert on it if you don't expect it: with verification off,
`check_endpoint_up` stays `1` against an endpoint whose certificate has expired
or is signed by an unknown CA, and `check_endpoint_tls_expiry_days` describes a
certificate that was never validated.

```promql
# an exporter is running without certificate verification
check_endpoint_tls_verification_disabled == 1
```

**Deploying it:** a ready-to-use Docker image, Helm chart, and raw Kubernetes
manifests live in
**[contrib/check-endpoint-exporter](../contrib/check-endpoint-exporter/README.md)**,
together with instructions for wiring it into Prometheus (via a ServiceMonitor
or scrape annotations), a Grafana dashboard, and example alert rules.

