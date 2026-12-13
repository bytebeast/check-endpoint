# What Can It Find?

[Back to README](../README.md)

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
| --- | --- |
| `#` | [Run count, warm-up & outliers](#---run-count-warm-up--outliers) |
| `IP_ADDRESS` | [Load balancing & round-robin](#ip_address---load-balancing--round-robin) |
| `DNS` | [DNS & resolution](#dns---dns--resolution) |
| `TCP_CONNECT` | [TCP & network](#tcp_connect---tcp--network) |
| `TLS_HANDSHAKE` | [TLS & security](#tls_handshake---tls--security) |
| `PRE-TRANSFER` | [Client-side & proxy setup](#pre-transfer---client-side--proxy-setup) |
| `UPLOAD` | [Request body upload (`-d`)](#upload---request-body-upload-only-with--d) |
| `1ST_BYTE` | [Server processing](#1st_byte---server-processing) |
| `REDIRECT` | [Redirect chains](#redirect---redirect-chains) |
| `BODY_DL` | [Body transfer & server-side IO](#body_dl---body-transfer--server-side-io) |
| `TOTAL_TIME` | [End-to-end budget](#total_time---end-to-end-budget) |
| `HTTP_CODE` | [Status codes & flakiness](#http_code---status-codes--flakiness) |
| `TOTAL_BYTES` | [Response size & content drift](#total_bytes---response-size--content-drift) |
| `PROTO` | [HTTP version](#proto---http-version) |
| `CHUNKS` / `AVG_GAP` / `MAX_GAP` | [Streaming responses (`-S`), and gap percentiles / ITL with `--stats`](#chunks-avg_gap-max_gap---streaming-responses-sse--chunked-transfer) |

---

## `[#]` - Run count, warm-up & outliers

- **Every run is a cold request** - its own DNS lookup, a new TCP connection
  and a full TLS handshake. Nothing is reused between runs, so rows are directly
  comparable. DNS can still drop after run 1, but that is the operating system's
  resolver cache, not this tool (see the `DNS` section)
- **Warm connections with `--reuse`** - run 1 stays cold and later runs go out
  on its open connection, showing what a client with a warm connection gets.
  See [Cold vs warm connections](stats-and-reuse.md#cold-vs-warm-connections---reuse---stats)
- **Outlier requests** - a single request dramatically slower than the rest
  reveals cold cache misses, JVM garbage collection pauses, or lock contention
- **Intermittent timeouts** - one or two `<TO>` markers among otherwise
  successful requests indicate connection pool exhaustion, GC pauses, or health
  check races
- **How many runs you need** - `-c 10` is enough to spot round-robin and obvious
  flakiness; `--stats` p95/p99 only become meaningful around `-c 20` and up

## `[IP_ADDRESS]` - Load balancing & round-robin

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

## `[DNS]` - DNS & resolution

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

## `[TCP_CONNECT]` - TCP & network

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

## `[TLS_HANDSHAKE]` - TLS & security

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

## `[PRE-TRANSFER]` - Client-side & proxy setup

- **Non-zero `PRE-TRANSFER`** - this phase is internal libcurl bookkeeping and
  is normally ~0ms; consistently high values indicate CPU pressure on the
  machine running the script
- **Proxy tunnel setup** - when connecting through an HTTP proxy, the `CONNECT`
  exchange lands in this column rather than in `TCP_CONNECT`
- **A useful control** - because it should be ~0ms on a direct connection, a
  non-zero value warns that the measurements themselves may be distorted by
  local load; treat the rest of that row with suspicion

## `[UPLOAD]` - Request body upload (only with `-d`)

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

## `[1ST_BYTE]` - Server processing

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

## `[REDIRECT]` - Redirect chains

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

## `[BODY_DL]` - Body transfer & server-side IO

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

## `[TOTAL_TIME]` - End-to-end budget

- **The only cumulative column** - every other timing column is that phase
  alone. Use this one for SLOs and user-facing budgets
- **When it doesn't add up** - if `TOTAL_TIME` is much larger than the sum of
  the phases, the difference is almost always in `REDIRECT`
- **Tail latency, not averages** - `--stats` reports p50/p90/p95/p99; a healthy
  p50 alongside a p99 several times higher is the signature of an intermittent
  problem that averages hide
- **Turn it into a check** - `--max-total 1s` exits non-zero when breached, so
  the probe drops straight into CI or cron

## `[HTTP_CODE]` - Status codes & flakiness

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

## `[TOTAL_BYTES]` - Response size & content drift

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

## `[PROTO]` - HTTP version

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

## `[CHUNKS]` `[AVG_GAP]` `[MAX_GAP]` - Streaming responses (SSE / chunked transfer)

Only present with `-S`/`--stream`.

How `AVG_GAP` and `MAX_GAP` are measured, how close they come to
Inter-Token Latency (ITL), and where they mislead is covered in
[Streaming responses](streaming.md#how-the-columns-are-measured).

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

## Beyond the columns

These two aren't tied to a single column. They're driven by flags, and read from
the response headers or from what you send.

### `--server-hints` / `--capture-header` - CDN, edge & backend provenance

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

### `-H` / `-d` / `-X` - Authentication & specific endpoints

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

