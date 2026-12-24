# check-endpoint

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/Version-4.3.0-89b4fa?style=flat">
  <a href="https://github.com/bytebeast/check-endpoint/blob/main/LICENSE"><img alt="License" src="https://img.shields.io/badge/License-MIT-a6e3a1?style=flat"></a>
  <a href="https://www.python.org/downloads/"><img alt="Python" src="https://img.shields.io/badge/Python-3.9+-cba6f7?style=flat"></a><br>
  <a href="https://www.bestpractices.dev/projects/18077"><img src="https://www.bestpractices.dev/projects/18077/badge" alt="OpenSSF Best Practices"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/test.yml"><img alt="test" src="https://github.com/bytebeast/check-endpoint/actions/workflows/test.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/github-code-scanning/codeql"><img src="https://github.com/bytebeast/check-endpoint/actions/workflows/github-code-scanning/codeql/badge.svg" alt="CodeQL"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/ruff.yml"><img alt="ruff" src="https://github.com/bytebeast/check-endpoint/actions/workflows/ruff.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/python-security.yml"><img alt="python-security" src="https://github.com/bytebeast/check-endpoint/actions/workflows/python-security.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/contrib-checks.yml"><img alt="contrib-checks" src="https://github.com/bytebeast/check-endpoint/actions/workflows/contrib-checks.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/image.yml"><img alt="image" src="https://github.com/bytebeast/check-endpoint/actions/workflows/image.yml/badge.svg"></a>
</p>

<p align="center">
  <a href="https://bytebeast.github.io/check-endpoint/"><b>bytebeast.github.io/check-endpoint</b></a> · see it run live<br>
  <a href="https://bytebeast.github.io/check-endpoint/docs/"><b>Documentation</b></a> · install, flags, reading the timings
</p>

> I originally wrote this script after discovering that curl can independently
> measure each phase of an HTTP connection. I've since built it out with AI
> assistance into something considerably more complete and robust.

**_A live, per-phase HTTP timing probe_**, like `curl -w` on steroids using
`pycurl`. Each timing field prints the moment it becomes available, so a hung
request visibly stalls at exactly the phase where it's stuck rather than
silently timing out.

**Built for checking internal and external endpoints from the outside in**,
especially the ones you don't control or can't get shell access to: a
third-party API, a partner's service, a backend hidden behind a load balancer or
CDN. When the endpoint owner insists "everything looks fine on our end" but your
users say otherwise, `check-endpoint` gives you independent, client-side,
per-phase evidence of exactly where the time goes (or where it breaks), so you
can point at the real problem instead of guessing. Add `--assert-status` /
`--max-*` to turn that evidence into a pass/fail check, or `--prometheus` to
watch it continuously.

<p align="center">
  <img src="images/phases.png" alt="HTTP request phases">
</p>

---

## Quick install

With Homebrew on macOS or Linux:

```bash
brew install bytebeast/check-endpoint/check-endpoint
check-endpoint https://example.com
```

The formula builds pycurl against Homebrew's curl, so `--http3-only` works too.

Or from a clone, on macOS or Linux with Python 3.10+, pip installs a prebuilt
pycurl wheel and there's nothing to compile:

```bash
git clone https://github.com/bytebeast/check-endpoint.git
cd check-endpoint
python3 -m venv ~/.venvs/check-endpoint
source ~/.venvs/check-endpoint/bin/activate
pip install pycurl
chmod +x check-endpoint
./check-endpoint https://example.com
```

Or skip the install entirely and run the container image:

```bash
docker run --rm -it ghcr.io/bytebeast/check-endpoint:4 https://example.com
```

For older Pythons, RHEL, Amazon Linux, Alpine, FreeBSD, an HTTP/3 build,
Kubernetes, or a standalone binary, see the
**[installation guide](docs/installation.md)**.

---

## Usage

```
./check-endpoint [options] <url>
```

### Probe an endpoint 10 times

Each row is one request, and each cell prints the moment that phase finishes.

```bash
./check-endpoint -c 10 https://www.amazon.com
```

![check-endpoint -c 10](images/basic.png)

### See the tail, not just the average

`--stats` adds min / p50 / p90 / p95 / p99 / max / mean / stdev per phase.

```bash
./check-endpoint -c 20 --stats https://www.nfl.com
```

![check-endpoint -c 20 --stats](images/stats.png)

For more on percentiles and cold vs warm connections (`--reuse`), see
[Percentiles and connection reuse](docs/stats-and-reuse.md).

### Fail a CI job when an endpoint is slow or wrong

Any assertion makes the exit code meaningful: `0` all good, `1` an assertion
breached, `2` bad arguments, `3` a request got no HTTP response.

```bash
./check-endpoint -c 5 --assert-status 200 --max-ttfb 100ms https://www.amazon.com
```

![check-endpoint with --assert-status and --max-ttfb](images/assertions.png)

For more on assertions, body checks and exit codes, see
[Assertions and exit codes](docs/assertions.md).

**Every flag, grouped by topic: [Command Line Options](docs/options.md).**

---

## Features

- **Live, per-phase output** - each phase prints as it completes, and every
  column is that phase's own duration, not a running total.
  [Output](docs/output.md)
- **Clear empty cells** - dim `n/a` for a phase that doesn't apply, `-` for one
  that's empty, `reused` for a warm connection. [Output](docs/output.md#columns)
- **Failure markers** - `<DNS-FAIL>`, `<CONN-FAIL>`, `<TLS-FAIL>`, `<TO>` and
  more, in the column of the phase that failed, with libcurl's reason printed
  under the table. [Failure Markers](docs/output.md#failure-markers)
- **Redirect accounting** - a `REDIRECT` column with count and time.
  [`[REDIRECT]`](docs/what-can-it-find.md#redirect---redirect-chains)
- **Self-explaining TLS failures** - a `<TLS-FAIL>` prints the cause and the
  offending certificate, no flag or re-run needed.
  [TLS](docs/tls.md#automatic-tls-failure-diagnosis)
- **TLS inspection** - `--tls-info`, `--cacert`, `-k`, and `--curves` to pick
  the key-exchange groups offered. [TLS](docs/tls.md)
- **Percentiles and cold vs warm** - `--stats`, `--reuse`.
  [Percentiles and connection reuse](docs/stats-and-reuse.md)
- **HTTP/2 and HTTP/3** - `--http2`, `--http2-prior-knowledge`,
  `--http3-only`, and a `PROTO` column. [HTTP/2 and HTTP/3](docs/http2-http3.md)
- **Streaming and LLM token timing** - `-S` times every chunk; with `--stats`,
  inter-token latency percentiles. [Streaming](docs/streaming.md)
- **Assertions for CI and cron** - `--assert-status`, `--max-*`,
  `--expect-body`, `--expect-regex`. [Assertions](docs/assertions.md)
- **curl-compatible request flags** - `-H`, `-d`, `-X`, `-4`/`-6`, `-F`, `-a`,
  `-p`/`-P`, plus an `UPLOAD` column for request bodies.
  [Shaping the request](docs/requests.md)
- **Cookies** - `-b`, `-j`, `--show-cookies`, persisting across `-c N` runs.
  [Cookies](docs/cookies.md)
- **Per-request provenance** - `--show-headers`, `--server-hints`,
  `--capture-header`, `--full-cdn`. [Headers](docs/headers.md)
- **Output capture** - `--capture-on` writes full responses to disk, as text or
  JSON, without moving the timings. [Capture](docs/capture.md)
- **Prometheus exporter** - `--prometheus` re-probes on every scrape.
  [Prometheus](docs/prometheus.md)
- **Runs as a container** - probe from inside a cluster, CI job or bastion, with
  a warning when a CPU limit throttled a run.
  [Running in a container](docs/installation.md#running-in-a-container)
- **Catppuccin Mocha colors** - off automatically when piped.
  [Color Scheme](#color-scheme-catppuccin-mocha)

---

## What Can It Find?

Run with `-c 10` or `-c 20` to surface patterns invisible in a single request,
then jump to the column that looks wrong. Each one has its own section on what
it can point at.

| Column | What it can point at |
| --- | --- |
| `#` | [Run count, warm-up & outliers](docs/what-can-it-find.md#---run-count-warm-up--outliers) |
| `IP_ADDRESS` | [Load balancing & round-robin](docs/what-can-it-find.md#ip_address---load-balancing--round-robin) |
| `DNS` | [DNS & resolution](docs/what-can-it-find.md#dns---dns--resolution) |
| `TCP_CONNECT` | [TCP & network](docs/what-can-it-find.md#tcp_connect---tcp--network) |
| `TLS_HANDSHAKE` | [TLS & security](docs/what-can-it-find.md#tls_handshake---tls--security) |
| `PRE-TRANSFER` | [Client-side & proxy setup](docs/what-can-it-find.md#pre-transfer---client-side--proxy-setup) |
| `UPLOAD` | [Request body upload (`-d`)](docs/what-can-it-find.md#upload---request-body-upload-only-with--d) |
| `1ST_BYTE` | [Server processing](docs/what-can-it-find.md#1st_byte---server-processing) |
| `REDIRECT` | [Redirect chains](docs/what-can-it-find.md#redirect---redirect-chains) |
| `BODY_DL` | [Body transfer & server-side IO](docs/what-can-it-find.md#body_dl---body-transfer--server-side-io) |
| `TOTAL_TIME` | [End-to-end budget](docs/what-can-it-find.md#total_time---end-to-end-budget) |
| `HTTP_CODE` | [Status codes & flakiness](docs/what-can-it-find.md#http_code---status-codes--flakiness) |
| `TOTAL_BYTES` | [Response size & content drift](docs/what-can-it-find.md#total_bytes---response-size--content-drift) |
| `PROTO` | [HTTP version](docs/what-can-it-find.md#proto---http-version) |
| `CHUNKS` / `AVG_GAP` / `MAX_GAP` | [Streaming responses (`-S`), and gap percentiles / ITL with `--stats`](docs/what-can-it-find.md#chunks-avg_gap-max_gap---streaming-responses-sse--chunked-transfer) |

What each failure marker typically means, by the column it lands in, is under
[Failure markers](docs/what-can-it-find.md#failure-markers). Two more sections
cover flags rather than columns:
[`--server-hints` / `--capture-header`](docs/what-can-it-find.md#--server-hints----capture-header---cdn-edge--backend-provenance)
and [`-H` / `-d` / `-X`](docs/what-can-it-find.md#-h---d---x---authentication--specific-endpoints).
What each column measures, and every failure marker, is in
[Output](docs/output.md).

---

## Mapping to curl `-w` variables

check-endpoint reads the same libcurl timers that `curl -w` prints, so every
column can be reproduced from curl output. The difference is that curl's
`time_*` variables are cumulative from the start of the request, and the
columns here are per-phase deltas. What each phase does and doesn't include,
and the common misreadings, is in
[Reading the timings](docs/output.md#reading-the-timings).

<p align="center">
  <img src="images/curl-timeline.png" alt="curl -w timers on an HTTPS request, each labelled with the check-endpoint column for the phase that ends there">
</p>

| check-endpoint                                         | curl `-w`                                     | How the column is derived                                                                                   |
| ------------------------------------------------------ | --------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `IP_ADDRESS`                                           | `remote_ip`                                   | First address curl opens a socket to; `(connected: IP)` from `remote_ip` when it ends up elsewhere          |
| `DNS`                                                  | `time_namelookup`                             | As is                                                                                                       |
| `TCP_CONNECT`                                          | `time_connect`                                | `time_connect - time_namelookup`; `n/a` with `--http3-only`                                                 |
| `TLS_HANDSHAKE`                                        | `time_appconnect`                             | `time_appconnect - time_connect`; `n/a` on plain `http://`; from `time_namelookup` with `--http3-only`      |
| `PRE-TRANSFER`                                         | `time_pretransfer`                            | Minus `time_appconnect` (or `time_connect` on plain `http://`)                                              |
| `UPLOAD` (`-d` only)                                   | `time_posttransfer`                           | `time_posttransfer - time_pretransfer`, only once `size_upload` reaches the full body size                  |
| `1ST_BYTE`                                             | `time_starttransfer`                          | Minus `time_pretransfer`, or minus `time_posttransfer` when `UPLOAD` is shown; never below 0                |
| `REDIRECT`                                             | `num_redirects`, `time_redirect`              | Shown as `count× time`                                                                                      |
| `BODY_DL`                                              | `time_total`, `time_starttransfer`            | `time_total - time_starttransfer`, or minus `time_posttransfer` when that is later                          |
| `TOTAL_TIME`                                           | `time_total`                                  | As is                                                                                                       |
| `HTTP_CODE`                                            | `http_code` / `response_code`                 | As is                                                                                                       |
| `TOTAL_BYTES`                                          | `size_download`                               | Shown in human units                                                                                        |
| `PROTO`                                                | `http_version`                                | `1.1` → `h1`, `1.0` → `h1.0`, `2` → `h2`, `3` → `h3`                                                        |
| Failure markers                                        | `exitcode`, `errormsg`                        | The marker comes from the exit code; the FAILURE and TLS FAILURE blocks print `errormsg`. Captures record the exit code |
| `--tls-info`, TLS FAILURE block                        | `certs`, `num_certs`                          | The chain is parsed and the leaf certificate printed                                                        |
| `tls:` line in `--tls-info`                            | none                                          | libcurl's `-v` line `SSL connection using ...`, printed as is                                               |
| `reused` in `DNS`/`TCP_CONNECT`/`TLS_HANDSHAKE`        | `num_connects`                                | `0` with `--reuse` means the request went out on an already-open connection                                 |
| `local-port=` in `--server-hints` and captures         | `local_port`                                  | As is                                                                                                       |
| `--show-headers`, `--server-hints`, `--capture-header` | `header{name}`, `header_json`, `content_type` | Selected response headers by name                                                                           |
| `CHUNKS`, `AVG_GAP`, `MAX_GAP` (`-S`)                  | none                                          | curl has no per-chunk timing; check-endpoint timestamps every libcurl write callback                        |

Because `UPLOAD` and `1ST_BYTE` are measured against `time_posttransfer`, a
`-d` row lines up with curl only on curl 8.10 or newer, which added that
variable. On a server that answers `Expect: 100-continue`, curl itself
reports `time_starttransfer` earlier than `time_posttransfer`, because it is
stamped on the `100`; see [`[UPLOAD]`](docs/what-can-it-find.md#upload---request-body-upload-only-with--d).

The curl `-w` variables check-endpoint leaves out, and why, are in
[docs/curl-mapping.md](docs/curl-mapping.md). How the timers line up over
HTTP/2 and HTTP/3 is in [HTTP/2 and HTTP/3](docs/http2-http3.md#how-the-timers-line-up).

### Doing it with curl alone

This is how it would be done using only curl.
![curl-timings](images/curl-timings.png)

My script provides the same functionality as curl, but because it's built with
pycurl, I have much finer programmatic control over the output and can customize
it in ways that aren't as convenient with the curl command-line interface.

---

## Color Scheme (Catppuccin Mocha)

Colors are auto-disabled when output is piped to a file or another command.

| Element               | Color                                                        |
| --------------------- | ------------------------------------------------------------ |
| Header row            | Bold blue                                                    |
| Odd rows              | Primary text                                                 |
| Even rows             | Slightly dimmed                                              |
| `<1ms`                | Dim (sub-millisecond)                                        |
| `1-9ms`               | Sky blue - fast                                              |
| `10-99ms`             | Teal - moderate                                              |
| `≥100ms`              | Yellow/peach - getting slow                                  |
| Seconds               | Bold peach - slow                                            |
| Minutes               | Bold red - very slow                                         |
| `REDIRECT`            | Peach                                                        |
| Error markers         | Bold red                                                     |
| `n/a`, `-`, `reused`  | Dim overlay (same shade as the row number)                   |
| `2xx` codes           | Green                                                        |
| `3xx` codes           | Mauve                                                        |
| `4xx` codes           | Maroon                                                       |
| `5xx` codes           | Bold red                                                     |
| Bytes                 | Green → yellow → peach → red (B → KB → MB → GB)              |
| IP address            | Lavender                                                     |
| Row number            | Dim                                                          |
| `CHUNKS`              | Primary text (row color)                                     |
| `AVG_GAP` / `MAX_GAP` | Same magnitude-based timing colors as other duration columns |
| `note:` lines         | Blue label, subtext body, dim detail, flags in teal          |

---

## Last Note

If you find this useful, please consider starring the repo ⭐, it helps others
find it.

---

## License

MIT
