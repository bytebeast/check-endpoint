# check-endpoint.py

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/Version-3.8.1-89b4fa?style=flat">
  <img alt="Status" src="https://img.shields.io/badge/Status-beta-f9e2af?style=flat">
  <a href="https://github.com/bytebeast/check-endpoint/blob/main/LICENSE"><img alt="License" src="https://img.shields.io/badge/License-MIT-a6e3a1?style=flat"></a>
  <a href="https://www.python.org/downloads/"><img alt="Python" src="https://img.shields.io/badge/Python-3.9+-cba6f7?style=flat"></a>
  <a href="https://github.com/bytebeast/check-endpoint/"><img src="https://img.shields.io/github/stars/bytebeast/check-endpoint?style=flat&label=Stars" alt="GitHub Stars"></a><br>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/github-code-scanning/codeql"><img src="https://github.com/bytebeast/check-endpoint/actions/workflows/github-code-scanning/codeql/badge.svg" alt="CodeQL"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/ruff.yml"><img alt="ruff" src="https://github.com/bytebeast/check-endpoint/actions/workflows/ruff.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/python-security.yml"><img alt="python-security" src="https://github.com/bytebeast/check-endpoint/actions/workflows/python-security.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/contrib-checks.yml"><img alt="contrib-checks" src="https://github.com/bytebeast/check-endpoint/actions/workflows/contrib-checks.yml/badge.svg"></a>
  <a href="https://github.com/bytebeast/check-endpoint/actions/workflows/image.yml"><img alt="image" src="https://github.com/bytebeast/check-endpoint/actions/workflows/image.yml/badge.svg"></a>
</p>

<p align="center">
  <a href="https://bytebeast.github.io/check-endpoint/"><b>bytebeast.github.io/check-endpoint</b></a> · see it run live
</p>

> I originally wrote this script after discovering that curl can independently
> measure each phase of an HTTP connection. I've since vibe-coded it into
> something considerably more complete and robust.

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

## Screenshots

This is how it would be done using only curl.
![curl-timings](images/curl-timings.png)

My script provides the same functionality as curl, but because it's built with
pycurl, I have much finer programmatic control over the output and can customize
it in ways that aren't as convenient with the curl command-line interface.
![check-endpoint sample output 1](images/check-endpoint-sample-output.png)
![check-endpoint sample output 2](images/check-endpoint-sample-output-2.png)

---

## Features

- **Live streaming output** - each phase prints as it completes, not all at once
  at the end
- **Per-phase deltas** - every column is the duration of that phase only, not a
  cumulative total
- **Redirect accounting** - a `REDIRECT` column shows count and total time when
  redirects are followed, explaining why `TOTAL_TIME` can exceed the sum of the
  other columns
- **Failure markers** - `<DNS-FAIL>`, `<CONN-FAIL>`, `<TLS-FAIL>`, `<TO>`, and
  more - printed at exactly the phase that failed
- **Self-explaining TLS failures** - a `<TLS-FAIL>` run automatically prints
  libcurl's verify result ("certificate has expired", "self-signed
  certificate", "no alternative certificate subject name matches...") followed
  by the offending certificate. No flag, and no re-run: the certificate is read
  off the connection that actually failed
- **Clear empty-cell conventions** - a dim `n/a` marks a phase that structurally
  doesn't apply (e.g. `TLS_HANDSHAKE` on plain `http://`, `TCP_CONNECT` with
  `--http3-only`, or `REDIRECT` when none occurred); a dim `-` marks a field
  that's empty for any other reason; a dim `reused` marks DNS/TCP/TLS on a
  `--reuse` run that went out on an already-open connection
- **IP pinning** - pin repeated requests to one IP to avoid measuring different
  backends across a DNS round-robin
- **Streaming / chunked-transfer testing** - `-S`/`--stream` times every chunk
  as it arrives (not just first/last byte) and reports `CHUNKS`, `AVG_GAP`, and
  `MAX_GAP` columns - the gaps measured are strictly _between_ chunks, not
  including the first chunk's arrival (that span is already covered by the
  DNS/TCP/TLS/PRE-TRANSFER/1ST_BYTE columns) - so you can see whether an SSE or
  chunked response streams smoothly or stalls mid-transfer
- **Streaming gap percentiles (ITL)** - `-S --stats` adds a `STREAM GAPS`
  footer with min/p50/p90/p95/p99/max/mean/stdev over every inter-chunk gap.
  It samples _gaps_, not requests, so a single 400-chunk response is already
  399 samples and the percentiles mean something at `-c 1`. It also counts SSE
  frames, so when a proxy batches several events into one write you get a
  second `EVENT_GAP` row showing per-token latency alongside the cadence the
  client actually sees
- **Catppuccin Mocha color theme** - timing magnitude encoded in color (cool
  blues for fast, warm peach/red for slow); auto-disabled when output is piped
- **curl-compatible flags** - `-H`, `-d`, `-X`, `-4`/`-6`, `-F`, `-a`,
  `-p`/`-P`, `-S`, `-b`/`-j`
- **Cookie support** - `-b`/`--cookie` sends a literal cookie string or reads
  from a file, curl-style; `-j`/`--cookie-jar` writes accumulated cookies out in
  Netscape jar format (curl calls this `-c`, taken here by `--count`, so it's
  remapped to `-j`); `--show-cookies` prints everything sent or received.
  Cookies persist across every `-c N` run in the same invocation, so login flows
  and session-affinity behavior can be tested across repeated requests, not just
  one
- **HTTP/2 and HTTP/3** - `--http2` requests HTTP/2 via ALPN negotiation and
  falls back gracefully to HTTP/1.1; `--http3-only` forces HTTP/3 over QUIC. A
  `PROTO` column (printed last, after `TOTAL_BYTES`) shows the protocol actually
  used (`h1`, `h1.0`, `h2`, or `h3`)
- **CPU throttling detection** - on Linux, a warning on stderr when a container
  CPU limit stalled a run, so throttling isn't mistaken for network latency
- **Body and header support** - POST payloads, auth headers, custom content
  types; works against authenticated and stateful endpoints
- **Upload timing** - with `-d`, an `UPLOAD` column splits sending the request
  body out of `1ST_BYTE`, so a slow upload and a slow server no longer look the
  same (libcurl 8.10+)
- **Percentile summary** - `--stats` reports min / p50 / p90 / p95 / p99 / max /
  mean / stdev per phase across `-c N` runs, so you see tail latency and jitter,
  not just a single sample; with `-S` it also reports the same spread over
  streaming chunk gaps
- **Cold vs warm connections** - `--reuse` keeps the connection open between
  runs, so run 1 shows the full DNS + TCP + TLS cost and the rest show
  warm-connection latency; `--stats` reports the two as separate groups
- **Built-in assertions (CI / cron ready)** - `--assert-status`, `--max-total`,
  `--max-ttfb`, `--max-dns`/`--max-tcp`/`--max-tls`/`--max-download` make the
  probe exit non-zero if any request breaches, so it drops straight into
  pipelines and alerting
- **Response body validation** - `--expect-body` and `--expect-regex` fail the
  run when the body is wrong, not just when the status code is
- **TLS certificate inspection** - `--tls-info` prints the certificate issuer,
  expiry with days remaining (colored yellow as it nears expiry, red once
  expired), Subject Alternative Names, and the negotiated TLS version, cipher
  and key exchange group. Not needed to diagnose a failure -
  the same block prints on its own when a handshake fails
- **Response header capture** - `--show-headers` prints selected response
  headers and a detected cache `HIT`/`MISS` verdict, handy for debugging CDNs
  and proxies
- **Per-request provenance** - `--server-hints` prints, for every request, the
  headers that reveal which server, edge, CDN, or backend answered (`server`,
  `via`, `x-served-by`, `x-cache`, `cf-ray`, `x-amz-cf-pop`, `x-backend`, and
  more), then classifies each header as constant, varied, or per-request so you
  can see at a glance which backend served each of your `-c N` requests
- **Custom header capture** - `--capture-header NAME` (repeatable) tracks any
  specific response header you name and shows its value per request in the same
  summary; missing values render as `-`
- **CDN hop flattening** - by default, comma-chained CDN/cache headers
  (`x-served-by`, `x-cache`, `x-cache-hits`, `via`) are collapsed to just the
  final hop (the edge that actually served you) with the chain depth noted,
  making multi-hop Fastly/Varnish output readable; pass `--full-cdn` to see
  every hop in the chain
- **Output capture** - `--capture-on` writes full responses to disk (status,
  headers, body, and every phase timing) so a failure seen in the table can be
  opened and read afterwards instead of re-run and hoped for. Capture every run
  (`all`), or only the ones that matter: `failed`, `assert`, or `error`. Each
  invocation gets its own `ce-capture/{YYYYMMDDHHMMSS}-{pid}/` directory
  containing the command statement used and one file per recorded run, named
  for the run number in the `#` column. Built so it cannot move the timings it
  exists to explain
- **Prometheus exporter mode** - `--prometheus` runs as a pull-based exporter
  daemon that re-probes on every scrape; see
  [contrib/check-endpoint-exporter](contrib/check-endpoint-exporter/README.md)
- **Runs as a container** - a CLI image for probing from inside the network you
  are debugging: a Kubernetes pod, a CI job, a bastion. No pycurl build
  required; see
  [contrib/check-endpoint-cli](contrib/check-endpoint-cli/README.md)

---

## What Can It Find?

Some of the cases below are ones I have run into myself. The others are common
or fairly obvious issues that are simply worth having written down. Either way
this is not an exhaustive list, and each column can point at plenty of things
not covered here. If you know of a root cause that belongs under one of these
columns, whether it drives up latency, produces intermittent failures, or just
makes a column read strangely, please
[open an issue](https://github.com/bytebeast/check-endpoint/issues) and I will
add it.

Run with `-c 10` or `-c 20` to surface patterns invisible in a single request.

Sections below follow the **left-to-right order of the output columns**, so you
can read a row of output and jump straight to the section for whichever column
looks wrong. Every column has a section; the two at the end are cross-column and
are driven by flags rather than by a single field.

| Column                           | Section                        |
| -------------------------------- | ------------------------------ |
| `#`                              | Run count, warm-up & outliers  |
| `IP_ADDRESS`                     | Load balancing & round-robin   |
| `DNS`                            | DNS & resolution               |
| `TCP_CONNECT`                    | TCP & network                  |
| `TLS_HANDSHAKE`                  | TLS & security                 |
| `PRE-TRANSFER`                   | Client-side & proxy setup      |
| `UPLOAD`                         | Request body upload (`-d`)     |
| `1ST_BYTE`                       | Server processing              |
| `REDIRECT`                       | Redirect chains                |
| `BODY_DL`                        | Body transfer & server-side IO |
| `TOTAL_TIME`                     | End-to-end budget              |
| `HTTP_CODE`                      | Status codes & flakiness       |
| `TOTAL_BYTES`                    | Response size & content drift  |
| `PROTO`                          | HTTP version                   |
| `CHUNKS` / `AVG_GAP` / `MAX_GAP` | Streaming responses (`-S`), and gap percentiles / ITL with `--stats` |

---

### `[#]` - Run count, warm-up & outliers

- **Every run is a cold request** - its own DNS lookup, a new TCP connection
  and a full TLS handshake. Nothing is reused between runs, so rows are directly
  comparable. DNS can still drop after run 1, but that is the operating system's
  resolver cache, not this tool (see the `DNS` section)
- **Warm connections with `--reuse`** - run 1 stays cold and later runs go out
  on its open connection, showing what a client with a warm connection gets.
  See [Cold vs warm connections](#cold-vs-warm-connections---reuse---stats)
- **Outlier requests** - a single request dramatically slower than the rest
  reveals cold cache misses, JVM garbage collection pauses, or lock contention
- **Intermittent timeouts** - one or two `<TO>` markers among otherwise
  successful requests indicate connection pool exhaustion, GC pauses, or health
  check races
- **How many runs you need** - `-c 10` is enough to spot round-robin and obvious
  flakiness; `--stats` p95/p99 only become meaningful around `-c 20` and up

### `[IP_ADDRESS]` - Load balancing & round-robin

- **Uneven backends** - without `-P`, different IPs per request show which
  backends are in rotation; timing differences per IP identify the slow ones
- **Isolate one backend** - use `-P` to pin all requests to a single IP; then
  switch IPs to compare them individually
- **Backend-specific errors** - correlate the `IP_ADDRESS` column with
  `HTTP_CODE` to see which backend is misbehaving
- **Rotation mid-test** - the IP changing partway through a `-c N` run means a
  DNS TTL expired and the resolver handed back a different member of the pool
- **One IP is not one server** - behind a CDN or an anycast address, every
  request hits the same IP while landing on different edge nodes. `IP_ADDRESS`
  cannot see that; `--server-hints` can
- **IPv4 vs IPv6 paths differ** - run `-4` and `-6` separately against the same
  host; a large gap points at a misconfigured or unoptimised AAAA path

### `[DNS]` - DNS & resolution

- **Slow or flaky resolvers** - high or variable DNS times across runs
- **Missing local DNS cache** - DNS stays high every request instead of dropping
  to ~0ms after the first lookup
- **Short TTLs** - DNS spikes when the record expires mid-test
- **A local resolver cache hides the real cost** - runs 2+ can show ~0ms
  because the OS (mDNSResponder, systemd-resolved, nscd) cached the answer, not
  because your resolver is fast. Run 1 is the honest number
- **Deep CNAME chains** - a hostname pointing through several CNAMEs before the
  final A/AAAA record costs extra round-trips, showing as consistently elevated
  DNS even on a healthy resolver
- **`<DNS-FAIL>`** - hostname cannot be resolved at all

### `[TCP_CONNECT]` - TCP & network

- **Geographic latency** - high TCP_CONNECT reveals round-trip time to the
  server
- **Connection backlog** - TCP time grows as the server runs out of accept queue
  capacity under load
- **Firewall / filtering** - `<CONN-FAIL>` on specific ports or from specific
  network paths
- **A real handshake on every row** - each run opens a new connection, so
  `TCP_CONNECT` is measured every time, not just on run 1. With `--reuse` only
  run 1 connects and later rows read `reused`
- **Packet loss** - an occasional TCP time several times the median, with the
  rest steady, suggests a lost SYN being retransmitted
- **A proxy shortens what you're measuring** - with a proxy in the path this
  column is the time to the _proxy_, not to the origin
- **`n/a` with `--http3-only`** - QUIC runs over UDP and has no TCP handshake

### `[TLS_HANDSHAKE]` - TLS & security

- **The whole QUIC handshake with `--http3-only`** - transport included, so
  compare it with `TCP_CONNECT` + `TLS_HANDSHAKE` from an `h2` run, not with
  `TLS_HANDSHAKE` alone

- **Every run does a full handshake** - TLS sessions are not resumed between
  runs, so this column does not show whether the server supports resumption.
  With `--reuse` there is no handshake after run 1 at all, and the column reads
  `reused`
- **Slow OCSP validation or long cert chains** - consistently elevated TLS time
  even without load
- **TLS 1.2 vs 1.3** - 1.3 completes in one round-trip and 1.2 needs two, so a
  handshake at roughly twice the TCP time suggests the server negotiated 1.2.
  The `tls:` line of `--tls-info` shows the version, cipher and key exchange
  group actually negotiated
- **`n/a` on an `http://` URL is expected**; a _value_ here on an `http://` URL
  means the request was redirected to HTTPS - check the `REDIRECT` column
- **Certificate expiry** - pair with `--tls-info` for issuer, SANs, and days
  remaining before the certificate lapses
- **`<TLS-FAIL>`** - expired cert, hostname mismatch, or untrusted CA. All
  three produce the same marker, so the `TLS FAILURE` block printed under the
  table is what tells them apart: libcurl's verify result, then the
  certificate itself with an expired date called out in red. Check the `san:`
  line against the hostname you asked for - a certificate can be entirely
  valid and still not cover the name you requested
- **Private CA or self-signed cert** - use `--cacert FILE` to verify against
  your own bundle rather than reaching for `-k`; verification stays on, so a
  real fault is still caught. `-k` is for when the certificate is knowingly
  broken and you need the timings anyway
- **A missing SAN cannot be fixed with `--cacert`** - OpenSSL 3 ignores the
  Common Name entirely for hostname matching, so a `CN=host` certificate with no
  `subjectAltName` fails verification even against the correct CA. That one
  genuinely does need `-k`

### `[PRE-TRANSFER]` - Client-side & proxy setup

- **Non-zero `PRE-TRANSFER`** - this phase is internal libcurl bookkeeping and
  is normally ~0ms; consistently high values indicate CPU pressure on the
  machine running the script
- **Proxy tunnel setup** - when connecting through an HTTP proxy, the `CONNECT`
  exchange lands in this column rather than in `TCP_CONNECT`
- **A useful control** - because it should be ~0ms on a direct connection, a
  non-zero value warns that the measurements themselves may be distorted by
  local load; treat the rest of that row with suspicion

### `[UPLOAD]` - Request body upload (only with `-d`)

Without this column, the time spent sending a request body sits inside
`1ST_BYTE`, so a slow upload reads as a slow server. With `-d` it gets its own
column and `1ST_BYTE` counts from the end of the upload. Needs libcurl 8.10 or
newer; on older builds the column is left out and upload time stays inside
`1ST_BYTE` as before.

- **A round `1.00s`** - curl sends `Expect: 100-continue` on large bodies and
  waits up to a second for the server to say go ahead. A server or proxy that
  ignores `Expect` costs every large upload that full second. Add `-H "Expect:"`
  to confirm: the second disappears
- **Slow uplink or a throttling proxy** - `UPLOAD` grows with body size while
  `1ST_BYTE` stays flat
- **`-` with a `413` or `401`** - the server answered off the headers alone and
  the body was never sent, which is what you want from a body size limit or an
  auth check in front of the backend
- **Small bodies read `<1ms` even on a slow link** - the timer stops when the
  last byte is handed to the kernel, not when the server has it. A body that
  fits the socket buffer is "sent" instantly
- **When the server does answer `100 Continue`** - libcurl times the first byte
  on the `100`, so `1ST_BYTE` reads `<1ms` and the server's processing time shows
  up in `BODY_DL` instead. That's a libcurl limitation. Add `-H "Expect:"` to
  skip the handshake and get processing time back in `1ST_BYTE`

### `[1ST_BYTE]` - Server processing

The most diagnostic column in the table.

- **Slow backend** - high 1ST_BYTE reveals heavy server work: DB queries, auth
  checks, computation, rendering
- **Queue depth behind a reverse proxy** - fast TCP but slow 1ST_BYTE means the
  proxy accepted the connection but the backend was busy
- **Backend inconsistency** - variable 1ST_BYTE across runs reveals hot/cold
  cache states, uneven DB load, or connection pool exhaustion
- **Classic pattern: high `1ST_BYTE` + fast `BODY_DL`** - server is slow to
  produce the response but fast to deliver it; the bottleneck is computation or
  IO server-side, not the network
- **Slow DB providing response data** - consistently high 1ST_BYTE while BODY_DL
  is fast points directly at backend data retrieval time
- **Turn it into a check** - `--max-ttfb 300ms` fails the run when the backend
  crosses your threshold, the single most useful assertion for CI

### `[REDIRECT]` - Redirect chains

- **Why `TOTAL_TIME` exceeds the sum of the other columns** - every other column
  describes the _final_ connection only. Redirect round-trips are accounted for
  here and nowhere else
- **The cost of an `http://` → `https://` upgrade** - hitting the plain-HTTP URL
  pays for an extra DNS + TCP round-trip before the real request starts. Request
  the `https://` URL directly and this column drops to `n/a`
- **Redirects to a different host** - when the redirect crosses hostnames, the
  `DNS`, `TCP_CONNECT` and `TLS_HANDSHAKE` columns describe the _destination_,
  not the URL you asked for, and `IP_ADDRESS` will not match the original
  hostname
- **Cross-region redirects** - a `.com` that redirects to a country-specific
  domain can add latency invisible in any other column
- **`<RDR-FAIL>`** - a redirect loop, or a chain longer than libcurl will follow

### `[BODY_DL]` - Body transfer & server-side IO

- **Slow server IO** - high BODY_DL relative to content size (slow disk reads,
  DB result streaming)
- **Bandwidth throttling** - BODY_DL scales disproportionately with response
  size
- **Responses are uncompressed by default** - the probe does not send
  `Accept-Encoding`, so servers return identity encoding. Add
  `-H "Accept-Encoding: gzip"` to measure what a browser actually experiences;
  `BODY_DL` and `TOTAL_BYTES` should both drop sharply, and if they don't,
  compression isn't configured, which is the finding
- **TCP slow-start on large bodies** - every run uses a fresh connection, so
  every large body pays for slow-start; a long `BODY_DL` on a big response is
  partly the client ramping up, not only the server. `--reuse` keeps the
  connection, whose congestion window has already grown if earlier runs moved
  enough data, so comparing its `BODY_DL` with a cold run's separates
  slow-start from the server

### `[TOTAL_TIME]` - End-to-end budget

- **The only cumulative column** - every other timing column is that phase
  alone. Use this one for SLOs and user-facing budgets
- **When it doesn't add up** - if `TOTAL_TIME` is much larger than the sum of
  the phases, the difference is almost always in `REDIRECT`
- **Tail latency, not averages** - `--stats` reports p50/p90/p95/p99; a healthy
  p50 alongside a p99 several times higher is the signature of an intermittent
  problem that averages hide
- **Turn it into a check** - `--max-total 1s` exits non-zero when breached, so
  the probe drops straight into CI or cron

### `[HTTP_CODE]` - Status codes & flakiness

- **Mixed response codes** - running `-c 20` surfaces occasional 502/503 mixed
  with 200s, revealing backend instability, pods cycling in Kubernetes, or
  upstream timeouts
- **Rate limiting under repetition** - 429s appearing partway through a `-c 20`
  run mean you found the rate limit, not an outage; slow the probe down before
  reading anything else into the results
- **Auth problems** - 401/403, or the `<AUTH-FAIL>` marker, when testing
  protected endpoints with `-H "Authorization: ..."`
- **A 3xx here means redirects were followed** - the code shown is the _final_
  response; check the `REDIRECT` column for what happened on the way
- **Assert on it** - `--assert-status 200` fails the run on anything else

### `[TOTAL_BYTES]` - Response size & content drift

- **Inconsistent content size** - `TOTAL_BYTES` varies across `-c N` runs,
  revealing A/B tests, CDN inconsistencies, partial or truncated responses, or
  outright payload bugs
- **Suspiciously small 200s** - a successful status with a tiny body is often a
  soft error page or an empty JSON envelope; `--expect-body` or `--expect-regex`
  turn that into a real failure
- **Truncated transfers** - a byte count well below the rest of the run,
  especially alongside `<RECV-FAIL>`, means the response was cut short
- **Compression state** - see the `BODY_DL` note above; byte counts are for the
  encoding actually received

### `[PROTO]` - HTTP version

- **Verify HTTP/2 is actually active** - `--http2` with the `PROTO` column
  confirms whether the server is serving `h2` or falling back to `h1`. Useful to
  verify CDN or load balancer HTTP/2 configuration. libcurl 7.62+ built with
  nghttp2 already negotiates `h2` over HTTPS by default, so `PROTO` often shows
  `h2` without the flag
- **Detect HTTP/2 connection issues** - if `PROTO` shows `h1` despite `--http2`,
  the server or an intermediate proxy is downgrading the connection
- **Values you may see** - `h1` (HTTP/1.1), `h1.0` (HTTP/1.0), `h2` (HTTP/2),
  `h3` (HTTP/3). An `h1.0` is worth investigating on its own: it usually means
  an old proxy in the path, and HTTP/1.0 disables keep-alive by default
- **`h3` only with `--http3-only`** - libcurl doesn't try HTTP/3 by default, so
  an HTTP/3-capable endpoint shows `h2` without the flag. The flag needs a
  libcurl built with HTTP/3 (ngtcp2 + nghttp3): Homebrew's curl has it, many
  distribution packages don't
- **HTTP/3 advertised but not used** - when an `https://` response carries an
  `h3` entry in its `Alt-Svc` header and the run used `h1` or `h2`, a note on
  stderr after the table says so and shows the header, for example
  `note: the server advertises HTTP/3 (alt-svc: h3=":443"; ma=86400); add
  --http3-only to measure it`. On a libcurl without HTTP/3, such as PyPI's
  pycurl wheel and the container image, it says `--http3-only` cannot measure it
  there instead of suggesting a flag that would exit `2`. An entry naming a
  different host or port means the h3 endpoint is elsewhere, so `--http3-only`
  against the same URL may still fail

### `[CHUNKS]` `[AVG_GAP]` `[MAX_GAP]` - Streaming responses (SSE / chunked transfer)

Only present with `-S`/`--stream`.

Without `-S`, a streaming response is still measured meaningfully: `1ST_BYTE` is
the time until the first chunk/token arrives, and `BODY_DL` is the total
duration of the whole stream. What's missing without `-S` is the rhythm of the
stream, whether it arrives steadily or in bursts with stalls.

`AVG_GAP` and `MAX_GAP` measure the time strictly between chunks. The first
chunk's arrival is deliberately excluded, since that span is already the DNS +
TCP + TLS + PRE-TRANSFER + 1ST_BYTE columns; counting it again here would
misreport ordinary connection setup as if it were an in-stream stall. With fewer
than 2 chunks there's no inter-chunk gap to measure, so both columns correctly
show `n/a` rather than a misleading number.

This makes `AVG_GAP` close to the metric LLM serving benchmarks call
**Inter-Token Latency (ITL)**, the average time between successive tokens.
Measuring it over the wire, rather than trusting server-side logs, captures what
the client actually experiences: network jitter, reverse-proxy buffering, and
load-balancer hops are all included, not just model-side generation time.

One caveat on reading it as literal ITL: a chunk is one libcurl write-callback
invocation - one TCP read - not one token. A buffering proxy, or simply a fast
stream, coalesces several SSE events into a single chunk, which lowers `CHUNKS`
and widens each gap. Add `--stats` and the tool counts SSE frames as it goes, so
it can report both readings separately - see
[Streaming gap percentiles](#streaming-gap-percentiles--s---stats) below.

Note also that `AVG_GAP` is one number per request, which is a weak summary of
something as spiky as a token stream: a response that ticks along at 5ms and
stalls once for 1.2s reports `AVG_GAP 13ms`, a value it never actually
exhibited. `--stats` is what turns that into a distribution.

- **Token stutter / uneven generation** - a large gap between `AVG_GAP` and
  `MAX_GAP` means the stream paused somewhere in the middle, even though
  `BODY_DL` and `TOTAL_TIME` look fine in aggregate. This is exactly the kind of
  thing that makes a chat UI feel like it "hangs then dumps text."
- **Buffering misconfigurations** - if a reverse proxy is accidentally buffering
  the whole response before forwarding it (a common `nginx proxy_buffering`
  misconfiguration), `CHUNKS` collapses to 1 or 2, `AVG_GAP`/ `MAX_GAP` show
  `n/a`, and `1ST_BYTE` balloons to roughly equal `TOTAL_TIME`, so the "stream"
  isn't actually streaming.
- **Inconsistency across backend replicas** - combine with `IP_ADDRESS` to see
  whether one particular backend produces the stutter (uneven load, resource
  pressure) while others stream smoothly.
- **ITL benchmarking without server-side instrumentation** - if you don't have
  access to your model server's internal metrics (or you're testing someone
  else's API), `-S --stats` gives you a client-side ITL measurement for free:
  the `CHUNK_GAP` p50 is your typical inter-token latency, p99 and max are your
  tail, and the spread between them tells you whether the stream is uniformly
  slow or mostly fast with occasional stalls - a distinction `AVG_GAP` alone
  cannot make. Because it samples gaps rather than requests, one request is
  already enough to get a reading.
- **Works with auth and POST bodies** - `-S` composes with `-H`/`-d`/`-X`, so
  you can test real chat-completion or SSE endpoints directly:
  `-X POST -d '{"stream": true, ...}' -H "Authorization: Bearer ..." -S`

---

### Beyond the columns

These two aren't tied to a single column. They're driven by flags, and read from
the response headers or from what you send.

#### `--server-hints` / `--capture-header` - CDN, edge & backend provenance

When a single IP hides many backends (a CDN or a reverse proxy in front of a
pool), the `IP_ADDRESS` column alone cannot tell them apart. `--server-hints`
reads the response headers that do, one row per request, then rolls each header
up as **constant** (same every run), **varied** (a few distinct values, the real
"which backend served it" signal), or **per-request** (a different value every
run, typically a trace or request id).

- **Which edge/PoP served each request** - `x-served-by`, `x-amz-cf-pop`, and
  `cf-ray` reveal CDN point-of-presence and cache-node rotation across `-c N`
  runs, even though every request hit the same anycast IP
- **Cache hit ratio over the wire** - `x-cache` / `cf-cache-status` varying
  `HIT` vs `MISS` across runs shows how often you are actually served from cache
- **Which backend pod answered** - track your own routing headers with
  `--capture-header x-backend --capture-header x-pod-name`; a header that varies
  between a handful of values maps directly to the pods in rotation
- **Confirm a header is present at all** - a `--capture-header` value that shows
  `-` on every run tells you the server never sent it
- **Readable multi-hop chains** - Fastly/Varnish chains like
  `x-served-by = shield-IAD, shield-IAD, edge-PAO` collapse by default to just
  `x-served-by(final) = edge-PAO   [3 hops in chain]`; add `--full-cdn` when you
  want the whole chain
- **Find a request in the load balancer's logs** - every row starts with
  `local-port=`, the source port of that request's connection. ALB access logs,
  VPC flow logs and `tcpdump` all record the client port, so
  `IP_ADDRESS` plus `local-port` picks out the exact entry for a slow or failed
  run

#### `-H` / `-d` / `-X` - Authentication & specific endpoints

- **Authenticated APIs** - use `-H "Authorization: Bearer token"` to test
  protected endpoints; `<AUTH-FAIL>` or 401/403 reveals auth configuration
  problems
- **POST/PUT/PATCH endpoints** - use
  `-d @payload.json -H "Content-Type: application/json" -X PUT` to test write
  endpoints with real payloads
- **Token expiry under load** - combine auth headers with `-c 20` to observe if
  validation degrades or fails on repeated calls
- **Header-conditional behavior** - send routing or feature-flag headers
  (`-H "X-Feature: beta"`) to test conditional server logic
- **Content negotiation** - the probe sends `Accept: */*` unless you override
  it; `-H "Accept: application/json"` reveals endpoints that serve HTML to
  generic clients and JSON to specific ones
- **406 Not Acceptable** - compare `-a curl` with `-a curl-browser`; a 200 on
  the second means the server wants an HTML `Accept` header, not a browser

---

## Requirements

- **Python 3.9+** - the only hard floor in the code is 3.8 (`statistics.fmean`),
  but 3.8 is end-of-life, so 3.9 or newer is recommended.
- **[pycurl](https://pypi.org/project/pycurl/)** - the only Python dependency;
  everything else the script uses is in the standard library.
- **A C toolchain and Python headers** - only when pip builds pycurl from
  source. PyPI publishes prebuilt wheels for CPython 3.10+ on Windows, macOS and
  Linux (glibc 2.28+, x86_64 and aarch64), with libcurl and OpenSSL bundled
  inside, so the libcurl and TLS backend items below only apply elsewhere
  (Python 3.9, Alpine, BSD, older glibc, other architectures) or when you build
  from source on purpose, for example to get HTTP/3.
- **For a source build: system libcurl _and_ its development headers** - pycurl
  links against libcurl at build time and needs `curl-config` on `PATH` to find it. Having the
  `curl` binary installed is not sufficient; the `-dev` / `-devel` package is
  what provides `curl-config`.
- **For a source build: a matching TLS backend** - see the warning below.
- **libcurl built with nghttp2** - only needed for `--http2`. The Linux wheels
  include it. Look for `nghttp2` in `python3 -c 'import pycurl;
  print(pycurl.version)'`; without it, `--http2` exits with code `2` and prints
  how to rebuild.
- **libcurl built with HTTP/3** - only needed for `--http3-only`. Look for
  `nghttp3` in the same output. Homebrew's curl has it; PyPI's prebuilt pycurl
  wheels (which the container images use) and many distribution packages don't,
  so it takes a source build. Without it, `--http3-only` exits with code `2`.
- **A CA certificate bundle** - present by default on most distributions, but
  absent from FreeBSD base and from minimal container images. Without one every
  `https://` target fails at the handshake. See
  [Platform Notes](#platform-notes).

> **The TLS backend must match at compile time and link time.** pycurl has to be
> built against the same TLS library that the libcurl it loads at runtime was
> built with. Get it wrong and the build succeeds, then the script dies on
> import with:
>
> ```
> ImportError: pycurl: libcurl link-time ssl backend (openssl) is different
> from compile-time ssl backend (none/other)
> ```
>
> Every platform documented below ships an OpenSSL-linked libcurl, so set
> `PYCURL_SSL_LIBRARY=openssl` when installing from source.

If you package this (for example a `pyproject.toml`), set
`requires-python = ">=3.9"` so the badge, these docs, and tooling such as ruff
all agree on the minimum version.

---

## Installation

On Python 3.10+ with Linux (x86_64 or aarch64), macOS or Windows,
`pip install pycurl` installs a prebuilt wheel and there's nothing to build.
Everywhere else pip compiles it, so install your platform's build dependencies
from [Platform Notes](#platform-notes) first. `PYCURL_SSL_LIBRARY=openssl` below
pins the TLS backend for a source build and is ignored for a wheel.

> **Or skip the build entirely.** `docker run --rm -it
> ghcr.io/bytebeast/check-endpoint:3 https://example.com` needs nothing installed
> beyond Docker. See [Running in a container](#running-in-a-container).

```bash
git clone https://github.com/bytebeast/check-endpoint.git
cd check-endpoint

# Recommended: install pycurl in a pyenv virtualenv
pyenv virtualenv 3.12.0 check-endpoint-env
pyenv activate check-endpoint-env
PYCURL_SSL_LIBRARY=openssl pip install pycurl

# Or a plain venv
python3 -m venv ~/.venvs/check-endpoint
source ~/.venvs/check-endpoint/bin/activate
PYCURL_SSL_LIBRARY=openssl pip install pycurl

# Or install into the system Python directly
PYCURL_SSL_LIBRARY=openssl pip install pycurl --break-system-packages

chmod +x check-endpoint.py
```

> **On `--break-system-packages`:** recent Debian, Ubuntu, Fedora, RHEL, Amazon
> Linux 2023 and Alpine mark the system Python as externally managed (PEP 668),
> so a bare `pip install` refuses to run. The flag works, but it drops a
> compiled extension into a directory the package manager owns. A virtualenv
> sidesteps the conflict entirely, and most of these platforms also ship a
> packaged pycurl (see below) if you'd rather not use pip at all.

Verify the install on any platform:

```bash
python3 -c 'import pycurl; print(pycurl.version)'
```

That prints the libcurl version **and** its TLS backend on one line. If it
prints without error, the backends matched and the script will run. The same
line lists `nghttp2` when `--http2` will work and `nghttp3` when `--http3-only`
will. Check here rather than with `curl --version`: a wheel brings its own
libcurl, so the system curl can differ from the one the script loads.

---

## Platform Notes

The build deps only matter when pip compiles pycurl: Python 3.9, Alpine,
FreeBSD, or a deliberate source build (for HTTP/3, say). With Python 3.10+ on
x86_64 or aarch64 Linux, a venv and `pip install pycurl` are enough. If a wheel
install then reports `<TLS-FAIL>` against every endpoint, point `--cacert` at
your platform's bundle from [CA bundle locations](#ca-bundle-locations).

| Platform | Packaged pycurl | Build deps | Platform-specific gotcha |
| --- | --- | --- | --- |
| macOS | prebuilt wheel on PyPI | none (`brew install curl` for a source build) | - |
| Ubuntu / Debian | `python3-pycurl` | `libcurl4-openssl-dev` | Must not use the gnutls `-dev` variant |
| RHEL / Rocky / AlmaLinux | `python3-pycurl` | `libcurl-devel` | FIPS mode restricts ciphers; RHEL 8 needs a newer Python |
| CentOS Stream 9/10 | `python3-pycurl` | `libcurl-devel` | CentOS Linux 7 is EOL - see below |
| Amazon Linux 2023 | - | `libcurl-devel` | Conflicts with `libcurl-minimal`; needs a swap first |
| Alpine | `py3-pycurl` | `curl-dev`, `musl-dev` | No CA bundle by default; musl resolver differs |
| FreeBSD | `py311-pycurl` | `curl` package | No CA bundle **and** no curl in base |

### macOS

```bash
pip install pycurl
```

pip installs a prebuilt wheel that carries its own libcurl and OpenSSL, so
there's nothing to compile and Homebrew's curl isn't needed. That also means
`curl --version` describes the system curl, not the one pycurl uses; check
`python3 -c 'import pycurl; print(pycurl.version)'` instead, including for
`nghttp2` before using `--http2`.

The wheel's libcurl has no HTTP/3. For `--http3-only`, or if pip falls back to
a source build (no wheel yet for your Python version), build against Homebrew's
curl, which has it. It's keg-only, so prepend it to `PATH` for the build:

```bash
brew install curl
PATH="$(brew --prefix curl)/bin:$PATH" PYCURL_SSL_LIBRARY=openssl \
    pip install --no-binary pycurl pycurl
```

### Ubuntu / Debian

```bash
# Prebuilt wheel (Python 3.10+, which Ubuntu 22.04+ and Debian 12+ ship),
# then pip install pycurl in a venv as in Installation
sudo apt install -y python3-venv ca-certificates

# Zero-compile path (system Python only)
sudo apt install -y python3-pycurl ca-certificates

# Or build it yourself
sudo apt install -y python3-venv python3-dev build-essential \
                    libcurl4-openssl-dev libssl-dev ca-certificates
```

**Gotcha (source builds):** Debian and Ubuntu ship three competing `-dev` packages -
`libcurl4-openssl-dev`, `libcurl4-gnutls-dev` and `libcurl4-nss-dev`. The
runtime `libcurl4` is linked against OpenSSL, so installing the gnutls or nss
variant produces a build that compiles cleanly and then fails at import with a
backend mismatch. If one of the others is already present, `apt install
libcurl4-openssl-dev` will offer to remove it - let it.

### RHEL / Rocky Linux / AlmaLinux / CentOS Stream

```bash
# Prebuilt wheel: needs Python 3.10+, and the default python3 is 3.9 on RHEL 9
# and 3.6 on RHEL 8, so install a newer one and build the venv from it
sudo dnf install -y python3.12
python3.12 -m venv ~/.venvs/check-endpoint

# Zero-compile path, if python3-pycurl is in your enabled repos
sudo dnf install -y python3-pycurl

# Or build it yourself
sudo dnf install -y python3-devel gcc libcurl-devel openssl-devel
```

**RHEL 8 and clones:** the default `python3` is 3.6, below this script's floor,
so use the `python3.12` route above (add `python3.12-devel` for a source build).

**CentOS Linux 7:** end-of-life since June 2024. Its libcurl (7.29) predates
HTTP/2, so `--http2` is refused and `PROTO` will never show `h2`. Its TLS stack also predates TLS 1.3, which makes `TLS_HANDSHAKE`
timings unrepresentative of what a modern client sees. Run the probe from a
container or a newer host instead - measuring through a stack that much older
than your users' defeats the point.

**FIPS mode:** `fips-mode-setup --enabled` restricts libcurl to FIPS-approved
cipher suites. Endpoints negotiating anything outside that set return
`<TLS-FAIL>`. That is the host's policy working correctly, not a fault at the
endpoint - cross-check from a non-FIPS host before escalating to the endpoint
owner.

**SELinux:** running the probe interactively is unconfined and needs nothing.
Running it from a confined systemd service or cron job can have outbound
connections denied, which surfaces as `<CONN-FAIL>` on every request. Check
`ausearch -m avc -ts recent` before assuming the target is down.

### Amazon Linux 2023

AL2023 splits curl into minimal and full packages, and the minimal ones are the
default in every AMI and container image. `libcurl-devel` conflicts with
`libcurl-minimal`, so a plain install fails on a stock instance:

```bash
# Swap to the full libcurl first
sudo dnf swap libcurl-minimal libcurl-full
sudo dnf swap curl-minimal curl-full        # optional, for the curl CLI itself

sudo dnf install -y python3-devel gcc libcurl-devel openssl-devel
```

`sudo dnf install --allowerasing libcurl-devel` resolves the same conflict in
one step if you'd rather not swap explicitly.

- The default `python3` is 3.9, which satisfies the floor but has no prebuilt
  wheel, hence the build above. With `python3.11` pip installs the wheel, and
  the swap and `-devel` packages aren't needed.
- Both the minimal and full libcurl are built against OpenSSL 3 with nghttp2,
  so `--http2` works either way.
- **Amazon Linux 2** (the older one) ships Python 3.7 and a much older curl.
  Treat it like CentOS 7 above.

### Alpine Linux

```bash
# Zero-compile path
apk add --no-cache python3 py3-pycurl ca-certificates
update-ca-certificates

# Or build it yourself
apk add --no-cache python3 python3-dev py3-pip gcc musl-dev \
                   curl-dev openssl-dev ca-certificates
update-ca-certificates
```

PyPI has no musl wheels for pycurl, so pip always compiles it here.

**The CA bundle is the one that bites.** Alpine base images ship without
`ca-certificates`. Without it libcurl has no trust store, and **every**
`https://` target returns `<TLS-FAIL>` at the handshake phase - identical to
what a genuinely broken certificate looks like. If a fresh Alpine container
reports `<TLS-FAIL>` against every endpoint including known-good ones, install
the package before investigating anything else. `--tls-info` is unusable until
this is fixed.

**musl changes what the `DNS` column measures.** Alpine uses musl libc, not
glibc, and its resolver behaves differently: it queries all configured
nameservers in parallel rather than sequentially, and has historically had
weaker EDNS0 handling, so large DNS responses can fail over UDP and surface as
`<DNS-FAIL>` where a glibc host succeeds. Don't compare DNS timings between an
Alpine box and a glibc box - you're measuring two different resolvers.

### FreeBSD

```bash
# Zero-compile path
pkg install -y python311 py311-pycurl ca_root_nss

# Or build it yourself
pkg install -y python311 py311-pip curl ca_root_nss
```

Two things are missing from the base system:

1. **No CA bundle.** FreeBSD base ships no trust store, so without
   `ca_root_nss` every HTTPS request fails verification. The bundle lands at
   `/usr/local/etc/ssl/cert.pem`.
2. **No curl.** Base has `fetch`, not curl. Both `curl-config` (needed to build
   pycurl) and the runtime libcurl come from the `curl` package - FreeBSD
   doesn't split out a separate `-devel` package.

**Shebang:** the script uses `#!/usr/bin/env python3`, but FreeBSD installs
interpreters to `/usr/local/bin` as versioned binaries, and `pkg install
python311` alone does not create a plain `python3`. Either `pkg install python3`
(the meta port that provides the symlink), or invoke it explicitly as
`python3.11 ./check-endpoint.py`.

### CA bundle locations

Useful when a `<TLS-FAIL>` needs to be traced to the client rather than the
endpoint:

| Platform | Path | Package |
| --- | --- | --- |
| Debian / Ubuntu | `/etc/ssl/certs/ca-certificates.crt` | `ca-certificates` |
| RHEL / Rocky / Alma / AL2023 | `/etc/pki/tls/certs/ca-bundle.crt` | `ca-certificates` |
| Alpine | `/etc/ssl/certs/ca-certificates.crt` | `ca-certificates` |
| FreeBSD | `/usr/local/etc/ssl/cert.pem` | `ca_root_nss` |

If the endpoint uses a private CA rather than a public one, installing the
system bundle won't help - point `--cacert` at your own CA file instead. That
keeps verification on, unlike `-k`.

### Running from cron or a systemd timer

Colors auto-disable when output isn't a TTY (or `NO_COLOR` is set, or
`--no-color` is passed), so nothing extra is needed there. Exit codes pass
through normally: `1` for a breached assertion, `3` for a request that failed
outright. Give
the unit an absolute path to the venv's Python rather than relying on `PATH`.

---

## Running in a container

If you'd rather not build pycurl at all, or you need to probe from inside a
cluster rather than from your laptop, there's a prebuilt CLI image:

```bash
# From anywhere
docker run --rm -it ghcr.io/bytebeast/check-endpoint:3 -c 10 --stats https://example.com

# One-shot from inside a Kubernetes cluster. The sleep lets kubectl attach
# before output starts, otherwise a row gets clipped.
kubectl run check-endpoint --rm -it -q --restart=Never \
    --image=ghcr.io/bytebeast/check-endpoint:3 \
    --command -- sh -c 'sleep 2; exec check-endpoint "$@"' \
    -- -c 10 --stats https://my-svc.my-ns.svc.cluster.local/health
```

The image is the same script with PyPI's prebuilt pycurl wheel, which bundles
its own libcurl and OpenSSL, so every platform caveat above is handled for you.
The one thing it can't do is HTTP/3: that bundled libcurl is built without it,
so `--http3-only` needs a local install against a libcurl that has it.

Probing from inside a cluster measures a genuinely different path, which is the
point, but two Kubernetes defaults will distort the numbers if you don't know
about them:

- **`ndots:5` inflates the `DNS` column.** Kubernetes appends cluster search
  domains to any name with fewer than five dots, so resolving `example.com`
  fires three NXDOMAIN round trips to CoreDNS before the real query, and all of
  that time lands in `DNS`. The supplied debug pod sets `ndots:1`; a trailing
  dot (`example.com.`) also bypasses it.
- **A CPU limit throttles the prober.** A container that hits its CFS quota is
  descheduled mid-probe, and that stall is indistinguishable from network
  latency in the output. check-endpoint reads the cgroup's throttle counter
  around every run and prints a warning on stderr when it moved.

A long-lived debug pod manifest, a Helm-free `kubectl` recipe, and notes on
service-mesh sidecars are in
**[contrib/check-endpoint-cli](contrib/check-endpoint-cli/README.md)**.

For scraping metrics continuously rather than running ad-hoc probes, use the
exporter image instead; see
[contrib/check-endpoint-exporter](contrib/check-endpoint-exporter/README.md).

---

## Standalone executable (PyInstaller)

For a host with no Python, no compiler and no Docker, build a single binary
with [PyInstaller](https://pyinstaller.org/) on a machine where the script
already runs. It bundles the interpreter, pycurl, and the libcurl and OpenSSL
that pycurl was linked against.

```bash
# In the same venv pycurl is installed in
pip install pyinstaller
pyinstaller --onefile --name check-endpoint check-endpoint.py

./dist/check-endpoint -c 10 --stats https://example.com
```

Copy `dist/check-endpoint` anywhere on the target's `PATH`. Intermediate files
go to `build/` and `check-endpoint.spec`, both safe to delete.

Things to know before you ship it around:

- **Build on the platform you'll run on.** PyInstaller doesn't cross-compile. A
  macOS arm64 build only runs on macOS arm64, and a Linux build needs to be made
  on Linux for the same architecture.
- **Linux binaries only run on the same or newer glibc.** Build on the oldest
  distribution you need to support, or inside a container of it. For Alpine,
  build on Alpine; a glibc build won't run on musl.
- **The TLS stack is the build host's, not the target's.** libcurl and OpenSSL
  come from the build machine, so `TLS_HANDSHAKE` and `PROTO` reflect those
  versions rather than whatever is installed on the target.
- **The CA bundle is the target's.** libcurl looks for the trust store at the
  path it was compiled with on the build host. If that path doesn't exist on the
  target (a Debian build on RHEL, say), every `https://` probe shows
  `<TLS-FAIL>`. Pass `--cacert` with the target's bundle from
  [CA bundle locations](#ca-bundle-locations).
- **`--onefile` unpacks itself to a temp directory on every run.** That costs
  some startup time before the first request (the timings themselves aren't
  affected) and needs a writable temp directory (`$TMPDIR`, else `/tmp`). Use
  `--onedir` instead to get a directory you copy as a whole, which starts
  faster.

---

## Usage

```
./check-endpoint.py <url>
./check-endpoint.py [options] <url>
```

### Examples

```bash
# Single request
./check-endpoint.py https://example.com

# 10 requests with a 5-second timeout
./check-endpoint.py -c 10 -t 5 https://example.com

# Force IPv6, use Chrome's User-Agent
./check-endpoint.py -6 -a chrome https://example.com

# Custom auth header
./check-endpoint.py -H "Authorization: Bearer xyz123" https://api.example.com/v1/data

# Multiple headers
./check-endpoint.py -H "X-Trace-Id: 42" -H "Accept: application/json" https://example.com

# POST a JSON body (implies POST automatically)
./check-endpoint.py -d '{"foo":"bar"}' -H "Content-Type: application/json" https://example.com/api

# POST from a file (curl-style @file)
./check-endpoint.py -d @payload.json -H "Content-Type: application/json" https://example.com/api

# Force a specific method
./check-endpoint.py -X PUT https://example.com/api/resource/1

# Pin all repeats to the first resolved IP (avoids round-robin drift)
./check-endpoint.py -c 10 -P https://example.com

# Pin to a specific known IP
./check-endpoint.py -c 10 -p 93.184.216.34 https://example.com

# Test an SSE / chunked-streaming endpoint and see per-chunk cadence
./check-endpoint.py -c 10 -S -H "Accept: text/event-stream" https://example.com/stream

# Streaming cadence as a distribution: p50/p95/p99 over every inter-chunk gap
./check-endpoint.py -S --stats https://example.com/v1/events

# Stream mode against a real chat-completion endpoint (auth + POST body)
./check-endpoint.py -X POST -d '{"stream": true, "prompt": "hi"}' \
    -H "Content-Type: application/json" -H "Authorization: Bearer xyz123" \
    -S https://api.example.com/v1/chat

# Verify against a private CA instead of the system trust store
./check-endpoint.py --cacert /etc/ssl/certs/internal-ca.pem https://internal.corp.example/health

# Skip certificate verification (curl -k); prints a warning to stderr
./check-endpoint.py -k https://staging.example.com

# Diagnose a TLS failure - the cause and the certificate print on their own
./check-endpoint.py https://expired.example.com

# Inspect the certificate chain of an endpoint you can't validate
./check-endpoint.py -k --tls-info https://staging.example.com

# Percentile summary across 20 runs
./check-endpoint.py -c 20 --stats https://example.com

# Cold vs warm: run 1 opens the connection, runs 2-10 reuse it
./check-endpoint.py -c 10 --reuse --stats https://example.com

# CI health check: exit non-zero if not 200, or slower than the thresholds
./check-endpoint.py --assert-status 200 --max-ttfb 300ms --max-total 1s https://example.com/health

# Validate the response body contains a substring, and inspect the TLS certificate
./check-endpoint.py --expect-body '"status":"ok"' --tls-info https://example.com/health

# Validate the body against a regex (Python re syntax, searched anywhere in the body)
./check-endpoint.py --expect-regex '"status"\s*:\s*"(ok|healthy)"' https://example.com/health

# Case-insensitive match using an inline flag at the start of the pattern
./check-endpoint.py --expect-regex '(?i)service is up' https://example.com/status

# Anchor to the whole body (^ and $ are body start/end unless you add (?m))
./check-endpoint.py --expect-regex '^\s*OK\s*$' https://example.com/ping

# Show selected response headers and the cache HIT/MISS verdict
./check-endpoint.py --show-headers https://example.com

# See which server/edge/backend answered each of 10 requests
./check-endpoint.py -c 10 --server-hints https://example.com

# Track specific headers per request (repeatable, case-insensitive)
./check-endpoint.py -c 10 --capture-header x-backend --capture-header x-pod-name https://example.com

# Show the full multi-hop CDN chain (final hop only is the default)
./check-endpoint.py -c 10 --server-hints --full-cdn https://example.com

# Every run opens a new connection, so each one can land on a different backend
./check-endpoint.py -c 10 --server-hints https://example.com

# Capture the full response of any run that fails an assertion
./check-endpoint.py -c 20 --assert-status 200 --capture-on failed https://example.com/health

# Capture every run into a chosen directory
./check-endpoint.py -c 5 --capture-on all --capture-dir /tmp/probes https://example.com

# Capture transport failures only, without the response body
./check-endpoint.py -c 50 --capture-on error --capture-no-body https://example.com

# Run as a Prometheus exporter that re-probes on every scrape
./check-endpoint.py --prometheus --prometheus-port 9109 https://example.com

# Run from a container, no local pycurl needed
docker run --rm -it ghcr.io/bytebeast/check-endpoint:3 -c 10 --stats https://example.com

# Probe from inside a Kubernetes cluster
kubectl run check-endpoint --rm -it -q --restart=Never \
    --image=ghcr.io/bytebeast/check-endpoint:3 \
    --command -- sh -c 'sleep 2; exec check-endpoint "$@"' -- --tls-info https://example.com

# Send a literal cookie (curl -b style)
./check-endpoint.py -b "session=abc123; theme=dark" https://example.com

# Send cookies read from a Netscape-format jar file
./check-endpoint.py -b cookies.txt https://example.com

# Save whatever cookies the server sets to a jar file (curl's -c, renamed -j here)
./check-endpoint.py -j cookies.txt https://example.com

# Round-trip a session: load a jar, reuse it across 5 requests, save it back
./check-endpoint.py -b cookies.txt -j cookies.txt -c 5 https://example.com

# See exactly what cookies were sent/received across all -c N runs
./check-endpoint.py -c 5 --show-cookies https://example.com

# Test a login endpoint, then confirm the session cookie carries into the next request
./check-endpoint.py -c 2 -X POST -d '{"user":"me","pass":"x"}' \
    -H "Content-Type: application/json" -b cookies.txt -j cookies.txt \
    --show-cookies https://example.com/login
```

---

## Options

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-c N` / `--count N`                            | Number of requests to perform (default: 1)                                                                                                                                                            |
| `-t N` / `--timeout N`                          | Per-request timeout in seconds (default: 10)                                                                                                                                                          |
| `-4` / `--ipv4`                                 | Force IPv4 resolution (default)                                                                                                                                                                       |
| `-6` / `--ipv6`                                 | Force IPv6 resolution                                                                                                                                                                                 |
| `-a ALIAS` / `--user-agent ALIAS`               | Use a baked-in UA string: `chrome`, `firefox`, `edge`, `safari`, `googlebot`, `curl`, `pycurl`, `curl-browser`. Browser aliases and `curl-browser` also send browser `Accept`/`Accept-Language` unless `-H` sets them |
| `-H 'K: V'` / `--header`                        | Custom request header, repeatable                                                                                                                                                                     |
| `-d DATA` / `--data`                            | Request body (POST); prefix with `@` to read from a file. Adds the `UPLOAD` column                                                                                                                    |
| `-X METHOD` / `--request`                       | Force an HTTP method (e.g. `PUT`, `DELETE`)                                                                                                                                                           |
| `-F` / `--force-dns`                            | Re-resolve DNS and open a new connection on every redirect hop; without `--reuse`, separate runs never share either                                                                                   |
| `--reuse`                                       | Keep the connection open between `-c` runs: run 1 is cold, later runs show `reused` for DNS/TCP/TLS and warm-connection timings. `--stats` splits cold and warm. Not with `-F`                        |
| `-P` / `--auto-pin`                             | Resolve once, then pin all repeats to that IP                                                                                                                                                         |
| `-p IP` / `--pin-ip IP`                         | Pin all repeats to a specific IP address                                                                                                                                                              |
| `-k` / `--insecure`                             | Skip TLS certificate verification (curl's `-k`). Timings stay accurate, but the whole `<TLS-FAIL>` family stops being reported - see the warning under [Failure Markers](#failure-markers)             |
| `--cacert FILE`                                 | Verify against `FILE` instead of the system trust store. Keeps verification **on**, so use this rather than `-k` for endpoints behind a private CA. Mutually exclusive with `-k`                       |
| `-S` / `--stream`                               | Time the gaps between chunks as they arrive and report `CHUNKS`/`AVG_GAP`/`MAX_GAP` - for testing SSE or chunked-transfer streaming responses. Combine with `--stats` for gap percentiles (ITL)        |
| `-b DATA\|FILE` / `--cookie`                    | curl-style: literal cookie data (`"name=value"`) if it contains `=`, otherwise a filename to read cookies from. Also turns the cookie engine on, so `Set-Cookie` responses persist across `-c N` runs |
| `-j FILE` / `--cookie-jar`                      | Write all cookies accumulated across every `-c N` run to `FILE` in Netscape jar format (curl's `-c`/`--cookie-jar`, renamed here since `-c` means `--count`)                                          |
| `--show-cookies`                                | After the run, print every cookie sent or received (name, value, domain/path, flags, expiry) across all `-c N` runs                                                                                   |
| `--http2`                                       | Request HTTP/2 via ALPN (HTTPS); falls back to HTTP/1.1 if unsupported                                                                                                                                |
| `--http2-prior-knowledge`                       | Send HTTP/2 over cleartext `http://` (h2c); only when the server is known to speak it                                                                                                                 |
| `--http3-only`                                  | Request HTTP/3 over QUIC with no TCP fallback (`https://` only); `TCP_CONNECT` shows `n/a` and `TLS_HANDSHAKE` covers the whole QUIC handshake                                                        |
| `--no-color`                                    | Disable colors (they are already off when output is not a terminal or `NO_COLOR` is set)
| `--stats`                                       | Print a percentile summary (min/p50/p90/p95/p99/max/mean/stdev) per phase; needs `-c 2` or more. With `-S`, adds a `STREAM GAPS` footer over inter-chunk gaps, which works from `-c 1`                 |
| `--assert-status CODE`                          | Fail (exit 1) if the HTTP status is not `CODE`                                                                                                                                                        |
| `--max-total DUR`                               | Fail if `TOTAL_TIME` exceeds `DUR` (`500ms`, `1s`, `1.5s`)                                                                                                                                            |
| `--max-ttfb DUR`                                | Fail if `1ST_BYTE` (time to first byte) exceeds `DUR`                                                                                                                                                 |
| `--max-dns` / `-tcp` / `-tls` / `-download DUR` | Fail if that individual phase exceeds `DUR`                                                                                                                                                           |
| `--expect-body STR`                             | Fail if the response body does not contain `STR`                                                                                                                                                      |
| `--expect-regex RE`                             | Fail if the response body does not match regex `RE`                                                                                                                                                   |
| `--tls-info`                                    | After the run, print TLS certificate details (issuer, expiry with days left, SANs) and the negotiated TLS version, cipher and key exchange group. A `<TLS-FAIL>` prints the certificate on its own    |
| `--show-headers`                                | After the run, print selected response headers and the cache `HIT`/`MISS` verdict                                                                                                                     |
| `--server-hints`                                | After the run, print a per-request summary of server/edge/CDN/backend-identifying headers, flagging which values stay constant, vary, or change every request                                         |
| `--capture-header NAME`                         | Capture a specific response header by name and show its value per request in that summary (repeatable, case-insensitive)                                                                              |
| `--full-cdn`                                    | Show the full comma-chained CDN/cache headers (`x-served-by`, `x-cache`, `x-cache-hits`, `via`); by default these collapse to just the final serving hop with the chain depth noted                   |
| `--capture-on WHEN`                             | Record full responses to disk. `WHEN` is `never` (default), `all`, `failed`, `assert`, or `error`; bare `--capture-on` means `failed`                                                                 |
| `--capture-dir DIR`                             | Parent directory for the capture directory (default: `./ce-capture`)                                                                                                                                 |
| `--capture-body-limit SIZE`                     | Max response body bytes recorded per run (default: `256K`; accepts `512`, `256K`, `1M`, `2MB`)                                                                                                       |
| `--capture-no-body`                             | Record timings, status and headers but not the response body                                                                                                                                         |
| `--capture-secrets`                             | Record the command statement verbatim; by default `Authorization`-style header values and literal `-b` cookie data are written as `<redacted>`                                                        |
| `--prometheus`                                  | Run as a Prometheus exporter daemon; re-probes on every scrape (see [contrib](contrib/check-endpoint-exporter/README.md))                                                                             |
| `--prometheus-port PORT`                        | Port for the `--prometheus` exporter (default: 9109)                                                                                                                                                  |
| `--prometheus-bind ADDR`                        | Bind address for the `--prometheus` exporter (default: all interfaces)                                                                                                                                |

---

## Checks, Analysis & Export

### Percentile summary (`--stats`)

With `-c N`, add `--stats` to print a footer with min / p50 / p90 / p95 / p99 /
max / mean / stdev for every phase (plus total bytes). It appears only with 2 or
more successful requests, since percentiles are meaningless below that; p95 and
p99 get useful once you have roughly 20+ runs.

With `-S` it also prints a `STREAM GAPS` footer over inter-chunk timings, which
follows different rules - see
[Streaming gap percentiles](#streaming-gap-percentiles--s---stats).

### Cold vs warm connections (`--reuse --stats`)

By default every run opens its own connection, so every row is a cold request.
`--reuse` keeps the connection open between runs instead: run 1 pays for DNS,
TCP and TLS as usual, and later runs send their request on the connection it
left open. Those rows show a dim `reused` in `DNS`, `TCP_CONNECT` and
`TLS_HANDSHAKE`, and their `PRE-TRANSFER`, `1ST_BYTE` and `TOTAL_TIME` are what
a browser or a pooled HTTP client sees after its first request.

```
#   IP_ADDRESS      DNS         TCP_CONNECT  TLS_HANDSHAKE  PRE-TRANSFER  1ST_BYTE    REDIRECT     BODY_DL     TOTAL_TIME  HTTP_CODE  TOTAL_BYTES  PROTO
1   104.16.132.229  1ms         17ms         33ms           <1ms          22ms        n/a          3ms         76ms        200        220B         h2
2   104.16.132.229  reused      reused       reused         <1ms          28ms        n/a          83ms        111ms       200        225B         h2
3   104.16.132.229  reused      reused       reused         <1ms          22ms        n/a          2ms         24ms        200        225B         h2
4   104.16.132.229  reused      reused       reused         <1ms          17ms        n/a          <1ms        17ms        200        225B         h2
```

With `--stats`, the summary splits into two groups under one header:

```
SUMMARY  (4 ok, 0 failed)
PHASE               min      p50      p90      p95      p99      max     mean    stdev
new connection, 1 run (every column is that run's value)
DNS                 1ms      1ms      1ms      1ms      1ms      1ms      1ms     <1ms
TCP_CONNECT        17ms     17ms     17ms     17ms     17ms     17ms     17ms     <1ms
TLS_HANDSHAKE      33ms     33ms     33ms     33ms     33ms     33ms     33ms     <1ms
PRE-TRANSFER       <1ms     <1ms     <1ms     <1ms     <1ms     <1ms     <1ms     <1ms
1ST_BYTE           22ms     22ms     22ms     22ms     22ms     22ms     22ms     <1ms
BODY_DL             3ms      3ms      3ms      3ms      3ms      3ms      3ms     <1ms
TOTAL_TIME         76ms     76ms     76ms     76ms     76ms     76ms     76ms     <1ms
TOTAL_BYTES        220B     220B     220B     220B     220B     220B     220B       0B
reused connection, 3 runs
PRE-TRANSFER       <1ms     <1ms     <1ms     <1ms     <1ms     <1ms     <1ms     <1ms
1ST_BYTE           17ms     22ms     28ms     28ms     28ms     28ms     22ms      4ms
BODY_DL            <1ms      2ms     83ms     83ms     83ms     83ms     28ms     39ms
TOTAL_TIME         17ms     24ms    111ms    111ms    111ms    111ms     51ms     43ms
TOTAL_BYTES        225B     225B     225B     225B     225B     225B     225B       0B
```

Warm runs are not automatically faster on every row: run 2 here spent 83ms in
`BODY_DL`, which is the server or network, not connection setup. Compare the
p50s (76ms cold, 24ms warm) rather than single rows.

- **new connection** is the cold group: runs that opened their own connection,
  so DNS, TCP and TLS all happened. Normally that is just run 1.
- **reused connection** is the warm group: runs sent on an already-open
  connection. It has no `DNS`, `TCP_CONNECT` or `TLS_HANDSHAKE` rows because
  those phases never ran.

They are kept apart because pooled together, the one cold run becomes every
phase's max and drags mean and stdev with it, and the p50 of a mix describes
neither. Failed runs are left out of both groups and counted in the header.

**The run count in each heading matters.** With 1 run the heading says *every
column is that run's value*: min, p50 and max are the same number and stdev is
0, so read it as a single measurement, not a distribution. More than one cold
run means connections were closed mid-series and had to be reopened, which is
a finding in itself. The usual causes are the server's keep-alive timeout, a
max-requests-per-connection limit (nginx `keepalive_requests`), a load balancer
idle timeout, or a failed run, which always closes its connection.

Reading the two side by side:

- cold `TOTAL_TIME` minus warm `TOTAL_TIME` is roughly what connection setup
  costs every new client
- warm `1ST_BYTE` is the closest this tool gets to server processing time plus
  one network round trip
- if warm and cold `1ST_BYTE` are close, the server dominates; if the gap is
  mostly in TCP and TLS, connection reuse, keep-alive, TLS session tickets or
  HTTP/3 will help more than server tuning

`--reuse` works over h1, h2 and h3. `--tls-info` and the TLS FAILURE block read
the certificate from the run that did the handshake. It cannot be combined with
`-F`/`--force-dns`, and it has no effect with `-c 1`. Without `--reuse` there is
a single summary group, as before. In exporter mode it works per scrape, with
labelled metrics; see [Prometheus exporter](#prometheus-exporter---prometheus).

### Streaming gap percentiles (`-S --stats`)

With `-S`, `--stats` prints a second `STREAM GAPS` footer below the phase
summary, with the same columns computed over the gaps between chunks:

```
STREAM GAPS  (597 gaps from 3 streams, 200 chunks, 600 SSE events)
MEASURE             min      p50      p90      p95      p99      max     mean    stdev
CHUNK_GAP           5ms      5ms      5ms      5ms    300ms    1.20s     13ms     87ms
  worst single gap 1.20s in run 2
```

That is the argument for the section in one row. The per-request `AVG_GAP`
column for those same runs reads `13ms` - a value the stream never produced.
The p50 says tokens normally arrive every 5ms, the p95 says the stalls are rare
rather than systemic, and the max says the worst one cost 1.2 seconds.

**It samples gaps, not requests.** The phase summary above it has one sample
per request, so at `-c 10` its p99 is just its max. Here the unit is one gap, so
a single 400-chunk response already carries 399 samples and the percentiles are
meaningful at `-c 1`. Two consequences worth knowing:

- Percentiles saturate on small samples. Below 100 gaps the p99 cell is
  literally the same observation as the max (below 20, so is p95; below 10, so
  is p90). The footer says so rather than letting three identical cells read as
  a plateau.
- Pooling weights each stream by its length, so a 900-chunk response
  contributes 45x the samples of a 20-chunk one. That is the right default for
  a fixed prompt; when responses differ in length the header shows the chunk
  range so you can see it.

A single stall in a long response never reaches the p99 cell at all: one bad gap
out of 597 is 0.17% of the samples, and p99 reports the 592nd-ranked value. So
the footer separately names the run that owned the single worst gap. That also tells you *which* request stalled, which pooling otherwise
hides: one pathological run among nine clean ones looks the same in the pooled
tail as ten mediocre ones.

**`EVENT_GAP` and batching.** A chunk is one TCP read, not one token. The tool
counts SSE frame terminators as chunks arrive, and when some chunk carried more
than one frame it adds a second row spreading each chunk's gap across the frames
that chunk delivered:

```
STREAM GAPS  (117 gaps from 3 streams, 40 chunks, 600 SSE events)
MEASURE             min      p50      p90      p95      p99      max     mean    stdev
CHUNK_GAP          50ms     50ms     50ms     50ms    600ms    600ms     64ms     87ms
EVENT_GAP          10ms     10ms     10ms     10ms    120ms    120ms     13ms     17ms
  worst single gap 600ms in run 3
```

Tokens are being generated every 10ms, but the client sees them five at a time
every 50ms - something between you and the model is batching frames.
`CHUNK_GAP` is what the UI feels, `EVENT_GAP` is what the model is doing. When
the server flushes one frame per write the two rows are identical, so only
`CHUNK_GAP` prints; **the appearance of `EVENT_GAP` at all is itself the
finding.**

Frame counting is skipped entirely on responses that are not
`Content-Type: text/event-stream`, so a chunked HTML page full of blank lines is
never miscounted as a stream of events.

### Assertions and exit codes (CI, cron, alerting)

Set any assertion and `check-endpoint` becomes a pass/fail check: if any single
request breaches, the process exits non-zero, so it slots straight into CI
pipelines and cron-driven monitoring.

- `--assert-status CODE` requires an exact HTTP status
- `--max-total`, `--max-ttfb`, `--max-dns`, `--max-tcp`, `--max-tls`,
  `--max-download` set per-phase time ceilings (`DUR` is `500ms`, `1s`, `1.5s`,
  and so on)
- `--expect-body STR` matches a literal substring; `--expect-regex RE` matches a
  regular expression (both validate the response body)

Exit codes: `0` all good, `1` an assertion breached, `2` bad arguments, `3` a
request got no HTTP response (DNS, connect, TLS, timeout, ...) and no assertion
was set. Before 3.0.0 that last case exited `0`.

```bash
./check-endpoint.py --assert-status 200 --max-ttfb 300ms --max-total 1s \
    --expect-body '"status":"ok"' https://example.com/health
echo $?   # 0 = healthy, 1 = something breached
```

**Regex flavor (`--expect-regex`):** patterns use Python's
[`re`](https://docs.python.org/3/library/re.html) syntax and are evaluated with
`re.search`, so the pattern matches anywhere in the body (it is not anchored).
By default it is case-sensitive and `.` does not cross newlines. Change that
with an inline flag placed at the **start** of the pattern: `(?i)`
case-insensitive, `(?s)` dotall (`.` also matches newlines), `(?m)` multiline
(`^` and `$` match at each line rather than only the whole-body start/end). The
body is read as UTF-8 (invalid bytes replaced) up to a 5 MiB cap, and an invalid
pattern exits with code `2` before any request is sent. `--expect-body`, by
contrast, is a plain substring check with no regex interpretation.

### TLS certificate inspection (`--tls-info`)

Prints the server certificate's subject, issuer, expiry date with days remaining
(yellow under 30 days, orange under 15, red once expired), and its Subject
Alternative Names. Useful for catching a certificate that is about to lapse
before your users do.

The last line shows what the handshake negotiated, over TCP or QUIC alike:

```
  tls:      TLSv1.3 / TLS_AES_256_GCM_SHA384 / X25519MLKEM768 / id-ecPublicKey
```

That is TLS version, cipher, key exchange group and the server's key type. A
group like `X25519MLKEM768` means the connection used a post-quantum hybrid key
exchange. The text is libcurl's own `-v` line, printed as is, so its layout
depends on the TLS library libcurl was built with. It is absent when the
handshake never completed. A `<TLS-FAIL>` from certificate verification may
still show it, on builds that verify after the handshake (macOS with Apple
SecTrust does).

You do not need this flag to diagnose a *failure* - the same block prints
automatically whenever a run ends in `<TLS-FAIL>`, along with libcurl's
description of what went wrong. See
[Automatic TLS failure diagnosis](#automatic-tls-failure-diagnosis). Use
`--tls-info` when the handshake **succeeds** and you want to see the chain
anyway, typically to check an expiry date before it becomes an outage.

Certificate details are collected independently of verification, so `-k
--tls-info` works and is often the fastest way to find out *why* an endpoint
fails: you get to read the chain it is actually serving even though you cannot
validate it. Check the SANs first - a certificate with no `subjectAltName`, or
one that omits the hostname you requested, is the most common cause of a
`<TLS-FAIL>` that survives pointing `--cacert` at the correct CA.

### Automatic TLS failure diagnosis

`<TLS-FAIL>` in the table says the handshake did not complete. It does not say
why - and the three usual causes (an expired certificate, a name the
certificate does not cover, an untrusted CA) share one libcurl error number and
one marker between them. So when a run fails that way, the details print on
their own, with no flag:

```
TLS FAILURE
  SSL certificate OpenSSL verify result: certificate has expired (10)  (runs 1, 2)

TLS CERTIFICATE
  subject:  CN = 127.0.0.1
  issuer:   CN = 127.0.0.1
  expires:  Jul 30 18:34:58 2026 GMT  (EXPIRED 36 days ago)
  san:      IP Address:127.0.0.1
```

**No second request is made.** libcurl records the peer's certificate chain
from inside the verification callback, *before* it aborts the connection, so
the certificate shown is the one served on the run that actually failed. That
matters for an intermittent fault: a diagnostic re-fetch would be diagnosing a
different connection, and might well succeed and tell you nothing.

Messages are grouped by text, not printed once per run - ten runs against one
broken endpoint is one line. Distinct messages stay separate, though, and that
is worth watching for: a host alternating between "certificate has expired" and
"self-signed certificate" is load-balancing across replicas whose certificates
differ, which nothing in the table can show you.

If the handshake failed before any certificate was presented - a protocol or
cipher mismatch, SNI rejected, the connection closed early - the block says so
instead of printing an empty certificate. Passing `--tls-info` as well does not
print the certificate twice.

### TLS verification (`-k`/`--insecure`, `--cacert`)

Verification is on by default (`SSL_VERIFYPEER` and `SSL_VERIFYHOST` both set),
matching curl. Two flags change that:

```bash
# verify against a private CA - verification stays ON
./check-endpoint.py --cacert /etc/pki/ca-trust/source/anchors/internal.pem \
    https://internal.corp.example/health

# skip verification entirely - only when the cert is knowingly broken
./check-endpoint.py -k https://staging.example.com/

# read the chain of an endpoint you cannot validate
./check-endpoint.py -k --tls-info https://staging.example.com/
```

Reach for `--cacert` first. It covers the common internal-endpoint case - a
private CA the host doesn't trust - without giving up the tool's ability to
report certificate faults. `-k` is for the narrower case where the certificate
is known to be broken (self-signed with no SAN, expired on purpose, hostname
deliberately mismatched) and you need the timings regardless.

The two are mutually exclusive: passing both is an error rather than a silent
preference for one, since `-k` would make a CA bundle you deliberately supplied
do nothing. A `--cacert` path that doesn't exist is also an error, rather than
falling back to the system store and quietly verifying against something else.

See the warning under [Failure Markers](#failure-markers) for what `-k` does to
the output.

### Response headers (`--show-headers`)

Prints a curated set of response headers (server, content type, caching headers,
and so on) from the final response, plus a detected cache `HIT`/`MISS` verdict.
Handy when you suspect a CDN or proxy is the difference between "works on their
end" and "broken from here."

### Cookies (`-b`/`--cookie`, `-j`/`--cookie-jar`, `--show-cookies`)

`-b` is curl-compatible, and told apart the same way curl does it: if the
argument contains a `=`, it's treated as literal cookie data to send
(`-b "session=abc123; theme=dark"`); otherwise it's treated as a filename to
read cookies from (Netscape jar format, or raw `Set-Cookie` lines). Either form
also turns the cookie engine **on**, so `Set-Cookie` responses are captured and
sent back automatically on later requests - not just parsed and discarded.

`-j FILE` writes every cookie accumulated across the whole run to `FILE` in
Netscape jar format once it finishes. This is curl's `-c`/`--cookie-jar` -
renamed to `-j` here since `-c` is already `--count`.

`--show-cookies` prints everything the cookie engine is holding after the run:
name, value, domain/path, `secure`/`httponly`/subdomain flags, and expiry
(colored the same way `--tls-info`'s certificate countdown is - green healthy,
yellow close, peach near, red expired; session cookies just show "session" since
they have no fixed expiry). It works with or without `-b`/ `-j` - by itself it
just turns the engine on so you can see what a server sets.

**Cookies persist across `-c N` runs.** Every run in a single invocation
normally starts from a completely fresh libcurl handle with nothing carried
over - cookie handling is the one deliberate exception. All runs share one
cookie engine, the same way two separate `curl -b jar -c jar` invocations share
state through a jar file on disk. That means a `Set-Cookie` from run 1 is
automatically sent back on run 2 and beyond, so you can test login flows and
session-affinity behavior across a sequence of requests instead of just one.

```bash
# send a literal cookie
./check-endpoint.py -b "session=abc123" https://example.com

# round-trip a session: load a jar, reuse it for 5 requests, save it back
./check-endpoint.py -b cookies.txt -j cookies.txt -c 5 https://example.com

# confirm a login endpoint sets a session cookie that carries into request 2
./check-endpoint.py -c 2 -X POST -d '{"user":"me","pass":"x"}' \
    -H "Content-Type: application/json" -b cookies.txt -j cookies.txt \
    --show-cookies https://example.com/login
```

> **Note on literal `-b "name=value"` cookies:** they're sent correctly, but
> won't themselves show up in `--show-cookies` or a `-j` jar - libcurl sends
> literal cookie data directly as the `Cookie` header without adding it to the
> cookie engine's store. They only appear there if the server also sends them
> back via `Set-Cookie`. Cookies loaded from a **file** (`-b cookies.txt`) or
> received via `Set-Cookie` always go through the store, so those do show up.

### Request provenance (`--server-hints`, `--capture-header`, `--full-cdn`)

Where `--show-headers` shows only the final response, `--server-hints` walks
**every** request and prints the headers that reveal which server, edge, CDN, or
backend produced each one. Each successful run gets a row (number, IP, the
connection's local port, and the headers as `key=value`), followed by a rollup
that classifies each header:

- **constant** - the same value on every run (for example `server=nginx`)
- **varied** - a few distinct values with per-value counts (the real signal for
  which backend or PoP served each request, for example
  `x-cache = HIT x6, MISS x4`)
- **per-request** - a different value every run, which usually means a request
  or trace id such as `cf-ray` rather than a backend hint

Add `--capture-header NAME` (repeatable, case-insensitive) to also track your
own headers, for example a backend or pod id; a header that is absent shows `-`.
Pair with `-c N` (every run opens a new connection) to expose
load-balancer rotation and CDN point-of-presence selection.

Some CDN/cache headers are a comma-separated chain of hops (Fastly/Varnish
`x-served-by`, `x-cache`, `x-cache-hits`, `via`), oldest shield first and the
edge that actually served you last. By default the summary collapses those to
just the final hop and appends the chain depth, so a noisy value like
`x-served-by = cache-iad-...-IAD, cache-iad-...-IAD, cache-pao-kpao1770024-PAO`
reads as `x-served-by(final) = cache-pao-kpao1770024-PAO   [3 hops in chain]`,
and `x-cache = MISS, HIT, HIT` collapses to the edge verdict `HIT`. Only those
known chained headers are collapsed; pass `--full-cdn` to see every hop in the
raw chain instead.

```bash
# who served each of 10 requests, plus your own backend id (final hop only)
./check-endpoint.py -c 10 --server-hints \
    --capture-header x-backend https://example.com

# same, but show the full CDN hop chain instead of just the final hop
./check-endpoint.py -c 10 --server-hints --full-cdn \
    --capture-header x-backend https://example.com
```

### Output capture (`--capture-on`)

The table tells you a run failed. It doesn't tell you what came back. `--capture-on`
writes the full response to disk - status, headers, body, and every phase timing -
so a failure you saw once can be opened and read later instead of reproduced and
hoped for. That matters most for the failures worth catching: the intermittent 502
in run 14 of 20, the response that was a `200` with an error page in the body, the
run where `TTFB` tripled.

> Not to be confused with `--capture-header`, which is unrelated - it only tracks a
> named header in the end-of-run provenance summary and writes nothing to disk.

**When to record:**

| `--capture-on` | Records                                                     |
| -------------- | ----------------------------------------------------------- |
| `never`        | Nothing. The default                                        |
| `all`          | Every run                                                    |
| `failed`       | Any request failure **or** assertion breach - the usual pick |
| `assert`       | Assertion breaches only                                      |
| `error`        | Transport/network failures only (`<TO>`, `<DNS-FAIL>`, ...)  |

Bare `--capture-on` with no value means `failed`. With no assertions set, `failed`
and `error` mean the same thing, since a transport failure is the only kind of
failure there is to detect.

**Layout.** Each invocation creates one directory under `./ce-capture/` (change the
parent with `--capture-dir`), named for when the command was kicked off plus the
pid, so repeat runs never overwrite each other and concurrent probes never collide:

```
ce-capture/
└── 20260812142305-48213/
    ├── command-statement.out   # the command used, plus run metadata
    ├── 3.out                   # run 3
    └── 7.out                   # run 7
```

Run files are named for the run number exactly as it appears in the table's `#`
column, so a failing row maps straight to its file with no arithmetic. Each one
holds the outcome, every phase timing in both human units and raw seconds (the
raw value is the one to feed a script), status, IP and local port, protocol,
assertion results,
cookies, response headers, and the response body written as **raw bytes** - so a
binary or oddly-encoded payload survives byte-for-byte rather than being mangled
into replacement characters.

```
# check-endpoint capture

run:             2
outcome:         ASSERTION-FAILED
captured-at:     2026-08-12T14:23:06.417293Z
url:             https://example.com/health
ip:              93.184.216.34
local-port:      51874
http-code:       503
proto:           h2
bytes:           280
tls-verified:    yes

[timings]
dns:             4ms       (0.003902s)
tcp-connect:     2ms       (0.001908s)
tls-handshake:   41ms      (0.040798s)
pre-transfer:    1ms       (0.001377s)
1st-byte:        812ms     (0.812004s)
body-dl:         <1ms      (0.000427s)
total:           862ms     (0.861624s)
redirects:       none

[assertions]
FAIL: status 503 != 200
FAIL: ttfb 812ms > 300ms

[response-headers]
HTTP/2 503
content-type: application/json
...

[response-body] (280 bytes shown)
{"error":"upstream unavailable"}
```

```bash
# capture whatever fails, across 20 runs
./check-endpoint.py -c 20 --assert-status 200 --max-ttfb 300ms \
    --capture-on failed https://example.com/health

# capture everything into a chosen directory
./check-endpoint.py -c 5 --capture-on all --capture-dir /tmp/probes https://example.com

# transport failures only, no body (large downloads, or sensitive payloads)
./check-endpoint.py -c 50 --capture-on error --capture-no-body https://example.com
```

#### Capture does not affect the timings

The tool exists for the numbers in the table, so capture is built so it cannot
move them:

- **Nothing is written to disk during a transfer.** The only work done while a
  request is in flight is appending bytes to an in-memory buffer - the same thing
  `--expect-body` already did. No `mkdir`, no `open`, no formatting, no syscalls.
- **The directory is created before the first request.** An unwritable
  `--capture-dir`, a bad `--capture-body-limit`, or `--capture-on` combined with
  `--prometheus` all fail immediately with exit code `2`, rather than 500 runs in.
- **Run files are written between requests**, after `libcurl` has stopped the clock
  and every phase timer has been read off the handle. By then the timings are
  frozen numbers in memory; no amount of subsequent I/O can change them.
- **Body buffering is capped** (`--capture-body-limit`, default 256 KiB). Past the
  cap the buffer does one integer comparison and returns, so capturing a 16 MB
  download doesn't become a 16 MB memcpy inside the transfer that would show up as
  inflated `BODY_DL`. Measured on a 16.9 MB response, `BODY_DL` with and without
  capture differs by less than run-to-run noise.

Writing a file does delay the *next* request by the cost of that write. That shifts
when run N+1 starts; it does not touch what run N+1 measures, since every run's
phases are timed by libcurl internally from its own start. This is deliberately
preferred over buffering every response in memory and flushing at the end, which
would make `-c 10000` a memory problem - and it means captures already on disk
survive a `Ctrl+C` partway through a long run.

One consequence worth knowing: because a run's fate isn't known until it finishes,
responses are buffered for **every** run once capture is on, whatever the mode.
You cannot retroactively capture a body you chose to throw away. Only the write is
conditional. Use `--capture-no-body` if that buffering isn't worth it to you.

#### Secrets

`command-statement.out` records the invocation as a copy-pasteable, correctly
shell-quoted command. Since these files get attached to tickets and handed to
other people - the same way this tool's table output already is - the values of
`Authorization`-style headers (`authorization`, `x-api-key`, `x-auth-token`,
`cookie`, and similar) and literal `-b` cookie data are written as `<redacted>` by
default. A `-b` *filename* is left visible, since the path is useful and the secret
lives in the file rather than the argument. Pass `--capture-secrets` to record the
command verbatim when the capture is staying local and exact reproduction matters
more.

### Prometheus exporter (`--prometheus`)

`--prometheus` turns the tool into a small pull-based Prometheus exporter
instead of printing the table. It serves metrics over HTTP and **re-probes the
target on every scrape**, so Prometheus always pulls fresh per-phase timing,
HTTP status, response size, and TLS certificate expiry. It runs in the
foreground until `Ctrl+C`. Use `--prometheus-port` (default 9109) and
`--prometheus-bind` (default all interfaces) to control the listener.

```bash
# serve metrics on :9109, probing example.com on each scrape
./check-endpoint.py --prometheus --prometheus-port 9109 https://example.com
# then, from anywhere that can reach it:
curl localhost:9109/metrics
```

Each scrape runs `-c` probes (default 1), so `-c > 1` also exposes per-scrape
total-time percentiles (each one only once there are enough samples: p90 needs
`-c 10`, p95 `-c 20`, p99 `-c 100`; below that they would just repeat the max).
Exposed series include `check_endpoint_up` (the most recent probe), the
per-phase `*_seconds` gauges (plus `check_endpoint_upload_seconds` when probing
with `-d`), `check_endpoint_http_response_code`,
`check_endpoint_response_bytes`, (over HTTPS) `check_endpoint_tls_expiry_days`,
`check_endpoint_tls_verification_disabled`, and (when a cgroup CPU quota is
readable) `check_endpoint_scrape_cpu_throttled_periods`.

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
**[contrib/check-endpoint-exporter](contrib/check-endpoint-exporter/README.md)**,
together with instructions for wiring it into Prometheus (via a ServiceMonitor
or scrape annotations) and example alert rules.

---

## Columns

| Column          | Description                                                                                                                                                                             |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `#`             | Request number                                                                                                                                                                          |
| `IP_ADDRESS`    | IP from a lookup made before curl connects; if curl used another, the row ends with `(connected: IP)`                                                                                   |
| `DNS`           | Duration of DNS lookup (phase only)                                                                                                                                                     |
| `TCP_CONNECT`   | Duration of TCP handshake (phase only); `n/a` with `--http3-only`                                                                                                                       |
| `TLS_HANDSHAKE` | Duration of TLS negotiation; `n/a` for plain `http://`; the whole QUIC handshake with `--http3-only`                                                                                    |
| `PRE-TRANSFER`  | Time from connect-ready to request-send-ready; typically ~0ms on direct HTTPS                                                                                                           |
| `UPLOAD`        | _(only with `-d`, libcurl 8.10+)_ Time to send the request body; `-` if the server answered before the body went out                                                                    |
| `1ST_BYTE`      | Time from request sent to first byte of response - the clearest indicator of server-side processing time. With `UPLOAD` shown, it counts from the end of the upload                     |
| `REDIRECT`      | Count and total time of any redirects followed; `n/a` when none. This is why `TOTAL_TIME` can exceed the sum of other columns.                                                          |
| `BODY_DL`       | Time to receive the complete response body after the first byte                                                                                                                         |
| `TOTAL_TIME`    | End-to-end wall-clock time including all redirects (the only cumulative column)                                                                                                         |
| `HTTP_CODE`     | HTTP response status code                                                                                                                                                               |
| `TOTAL_BYTES`   | Response body size received                                                                                                                                                             |
| `PROTO`         | HTTP version actually used - `h1` (HTTP/1.1), `h1.0` (HTTP/1.0), `h2` (HTTP/2), or `h3` (HTTP/3). Teal for h2 and h3, dim for h1.                                                       |
| `CHUNKS`        | _(only with `-S`)_ Number of chunks the response body arrived in                                                                                                                        |
| `AVG_GAP`       | _(only with `-S`)_ Average time between consecutive chunks, excluding the first chunk's arrival (already covered by 1ST_BYTE and the columns before it); `n/a` with fewer than 2 chunks |
| `MAX_GAP`       | _(only with `-S`)_ Longest of those inter-chunk gaps - a high `MAX_GAP` relative to `AVG_GAP` reveals a mid-stream stall; `n/a` with fewer than 2 chunks                                |

`CHUNKS`, `AVG_GAP`, and `MAX_GAP` only appear when `-S`/`--stream` is passed;
without it, the columns end at `PROTO` and the rest of the table is unaffected.
`UPLOAD` likewise only appears with `-d`, so a plain GET keeps the same layout.

> **Note on `PRE-TRANSFER = 0ms`:** This is correct behavior for direct HTTPS
> connections. Once TLS completes, libcurl is immediately ready to transfer -
> the gap between those two timers is genuinely near zero.
>
> **Note on `TLS_HANDSHAKE` appearing on `http://` URLs:** This is correct when
> the URL redirected to `https://`. The TLS column shows the handshake for the
> final connection; the redirect itself appears in the `REDIRECT` column.
>
> **Note on empty cells:** a dim `n/a` means the phase structurally doesn't
> apply to this request (e.g. `TLS_HANDSHAKE` on plain `http://`, or `REDIRECT`
> when none were followed). A dim `-` means the field is empty for any other
> reason (e.g. truncated by a failure mid-transfer). A dim `reused` in `DNS`,
> `TCP_CONNECT` and `TLS_HANDSHAKE` means `--reuse` sent the request on a
> connection an earlier run opened, so those phases did not happen on it.
>
> **Note on `-S` and request bodies:** `-S` only changes how the _response_ is
> measured - it has no effect on what you send. Combine it with `-X`/`-d` as
> usual to test POST/PUT streaming endpoints with a body.
>
> **Note on `AVG_GAP`/`MAX_GAP` excluding the first chunk:** these two columns
> intentionally start counting from the _second_ chunk onward. Including the
> first chunk's arrival would double-count the same span already shown by
> DNS/TCP/TLS/PRE-TRANSFER/1ST_BYTE, which would misreport ordinary connection
> setup time as an in-stream stall. With fewer than 2 chunks there's nothing to
> measure a gap between, so both columns show `n/a`.
>
> **Note on `AVG_GAP` being a weak summary:** one number per request flattens
> exactly the behavior `-S` exists to expose - a stream that ticks at 5ms and
> stalls once for 1.2s reports `AVG_GAP 13ms`, a gap it never produced. Add
> `--stats` for the full distribution over every gap; see
> [Streaming gap percentiles](#streaming-gap-percentiles--s---stats).

---

## Mapping to curl `-w` variables

check-endpoint reads the same libcurl timers that `curl -w` prints, so every
column can be reproduced from curl output. The difference is that curl's
`time_*` variables are cumulative from the start of the request, and the
columns here are per-phase deltas.

<p align="center">
  <img src="images/curl-timeline.png" alt="curl -w timers on an HTTPS request, each labelled with the check-endpoint column for the phase that ends there">
</p>

| check-endpoint                                         | curl `-w`                                     | How the column is derived                                                                                   |
| ------------------------------------------------------ | --------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `IP_ADDRESS`                                           | `remote_ip`                                   | Printed from a separate lookup before curl connects; `(connected: IP)` from `remote_ip` when they differ    |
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
| Failure markers                                        | `exitcode`, `errormsg`                        | The marker comes from the exit code; the TLS FAILURE block prints `errormsg`. Captures record the exit code |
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
stamped on the `100`; see [`[UPLOAD]`](#upload---request-body-upload-only-with--d).

### Not shown, and why

| curl `-w`                                                                                         | Why check-endpoint doesn't show it                                                                                                |
| ------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `time_queue`                                                                                      | Time spent queued in a multi handle before starting (curl 8.12.0). check-endpoint drives one handle at a time, so it is always ~0 |
| `remote_port`                                                                                     | The port from the URL, or the proxy's port. Nothing the URL doesn't already say                                                   |
| `local_ip`                                                                                        | The address of the machine running the probe. The same on every row                                                               |
| `conn_id`, `xfer_id`                                                                              | Not printed. With `--reuse`, consecutive runs share a `conn_id`; `num_connects` is what marks it (above)                          |
| `ssl_verify_result`, `proxy_ssl_verify_result`                                                    | A verification failure already shows as `<TLS-FAIL>` and the TLS FAILURE block names the cause in words                           |
| `tls_earlydata`                                                                                   | Only non-zero when TLS early data (0-RTT) is turned on, which check-endpoint never does                                           |
| `proxy_used`, `http_connect`                                                                      | No proxy reporting. A proxy picked up from `https_proxy` still works, and its `CONNECT` time lands in `PRE-TRANSFER`              |
| `size_upload`, `size_request`, `size_header`                                                      | Used internally to gate `UPLOAD` but not printed; the body you sent is the size of `-d`                                           |
| `speed_download`, `speed_upload`                                                                  | Derivable: `TOTAL_BYTES / BODY_DL`                                                                                                |
| `redirect_url`                                                                                    | Redirects are always followed, so the last response has nowhere left to go                                                        |
| `url_effective`, `method`, `scheme`, `url`, `url.*`, `urle.*`                                     | What you typed. Redirects show up in the `REDIRECT` column, but the final URL isn't printed                                       |
| `referer`                                                                                         | Only set by `--referer` or auto-referer, neither of which exists here                                                             |
| `num_headers`                                                                                     | Header values are what matter, and `--show-headers` prints those                                                                  |
| `num_retries`                                                                                     | There is no retry option; every run is one attempt                                                                                |
| `size_delivered`                                                                                  | Bytes written out after decoding. check-endpoint never asks for compression, so it equals `TOTAL_BYTES`                           |
| `filename_effective`, `ftp_entry_path`, `output`, `stdout`, `stderr`, `onerror`, `urlnum`, `json` | curl command-line plumbing (output files, FTP, `--next` sequences), not something measured about the request                      |

### HTTP/2 and HTTP/3

The diagram above is HTTP/1.1. The timers are the same for the other two
protocols, but what happens between them differs.

**HTTP/2** agrees on `h2` through ALPN inside the TLS handshake, so it costs no
extra round trip and every timer lands where it does for HTTP/1.1. The request
is a `HEADERS` frame on a stream, and `1ST_BYTE` ends at the response `HEADERS`
frame. With `--reuse`, the next run sends its request as a new stream on the
same connection, which is why its `DNS`, `TCP_CONNECT` and `TLS_HANDSHAKE` read
`reused`.

<p align="center">
  <img src="images/http2-timeline.png" alt="curl -w timers on an HTTP/2 request: DNS, TCP and TLS handshakes as for HTTP/1.1 with ALPN choosing h2, then preface, SETTINGS and HEADERS on stream 1, the response HEADERS ending 1ST_BYTE and DATA frames ending TOTAL_TIME, and a --reuse run sending stream 3 on the same connection">
</p>

**HTTP/3** (`--http3-only`) runs over QUIC on UDP. QUIC carries TLS 1.3 inside
its own handshake, so the transport and TLS handshakes are one round trip:
`TCP_CONNECT` is `n/a` and `TLS_HANDSHAKE` covers the whole QUIC handshake from
the end of DNS. Compare it with `TCP_CONNECT` + `TLS_HANDSHAKE` from an `h2` run,
not with `TLS_HANDSHAKE` alone.

<p align="center">
  <img src="images/http3-timeline.png" alt="curl -w timers on an HTTP/3 request: DNS, then a single QUIC and TLS 1.3 handshake over UDP ending time_appconnect, so TCP_CONNECT is n/a, then SETTINGS and HEADERS on stream 0, the response HEADERS ending 1ST_BYTE and DATA ending TOTAL_TIME, and a --reuse run sending stream 4 on the same QUIC connection">
</p>

---

## Failure Markers

| Marker        | Meaning                                           |
| ------------- | ------------------------------------------------- |
| `<TO>`        | Request timed out (`-t`/`--timeout` exceeded)     |
| `<DNS-FAIL>`  | DNS resolution failed                             |
| `<CONN-FAIL>` | TCP connection refused or failed                  |
| `<QUIC-FAIL>` | QUIC handshake failed (`--http3-only`)            |
| `<TLS-FAIL>`  | TLS handshake or certificate verification failed. A `TLS FAILURE` block after the table names the specific cause and prints the offending certificate - no re-run needed |
| `<NO-DATA>`   | Connection succeeded but server sent nothing back |
| `<SEND-FAIL>` | Failed to send the request mid-transfer           |
| `<RECV-FAIL>` | Failed to receive the response mid-transfer       |
| `<RDR-FAIL>`  | Too many redirects                                |
| `<BAD-URL>`   | Malformed URL                                     |
| `<AUTH-FAIL>` | Authentication denied                             |
| `<DENIED>`    | Remote access denied                              |
| `<ERR>`       | Any other libcurl error                           |

Markers are printed at the phase where failure occurred. All subsequent columns
for that row are left blank (`-`), and the next request (if `-c N > 1`) still
runs.

> **Rule out the client first.** Four host conditions produce markers that are
> indistinguishable from a genuine remote fault, and all four will have you
> reporting a problem that isn't there:
>
> - **No CA bundle** (Alpine, FreeBSD, minimal container images) - `<TLS-FAIL>`
>   on every `https://` target, including known-good ones
> - **RHEL in FIPS mode** - `<TLS-FAIL>` on endpoints negotiating a cipher
>   outside the approved set
> - **`-6` on a single-stack host** - `<CONN-FAIL>` on every request; IPv6 is
>   off by default on many VPC subnets and container runtimes
> - **UDP/443 blocked** (common on corporate networks) - `<TO>` or `<QUIC-FAIL>`
>   in `TLS_HANDSHAKE` on every `--http3-only` request
>
> If a marker appears on *every* row against *every* endpoint, suspect the host
> before the network. See [Platform Notes](#platform-notes).

> **`-k` removes `<TLS-FAIL>` entirely.** With verification off, the three
> libcurl errors behind that marker - untrusted CA, certificate problem, and
> hostname/peer verification failure - can no longer be raised, so a run against
> an endpoint with a genuinely broken certificate produces a table that looks
> exactly like a healthy one. A clean `-k` run has **not** shown the certificate
> is good; it has shown nothing about the certificate at all.
>
> The script prints a warning to stderr on every `-k` run, sets `"insecure":
> true` in `--json` output, and exports
> `check_endpoint_tls_verification_disabled 1` in `--prometheus` mode, so the
> flag is always recoverable from the artefact rather than only from the command
> line that produced it. If you paste a `-k` table into a ticket, say so.
>
> Where the endpoint uses a private CA, `--cacert` is the better tool: it keeps
> verification on, so real certificate faults are still reported.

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

---

## Last Note

If you find this useful, please consider starring the repo ⭐, it helps others
find it.

---

## License

MIT
