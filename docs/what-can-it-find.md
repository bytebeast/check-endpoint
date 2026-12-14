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
Before reading a column as a cause, check what it does and doesn't include in
[Reading the timings](output.md#reading-the-timings). `1ST_BYTE`, for example,
always contains a network round trip, not just server time.

Sections below follow the **left-to-right order of the output columns**, so you
can read a row of output and jump straight to the section for whichever column
looks wrong. Every column has a section, and each one says what a failure
marker means when it lands there. After the columns, [Failure markers](#failure-markers)
covers every marker in one place, and two cross-column sections cover topics
driven by flags rather than by a single field.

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
- **`(connected: IP)` at the end of a row** - `IP_ADDRESS` comes from a lookup
  made just before curl connects. A different connected address means curl
  went somewhere else: another member of a round-robin pool, the other address
  family, or a proxy
- **A proxy in the environment** - with `https_proxy` or `http_proxy` set, curl
  connects to the proxy, so `(connected: IP)` is the proxy and `DNS` and
  `TCP_CONNECT` describe the trip to it (near zero for a local one). Unset the
  variable to measure the direct path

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
- **`<DNS-FAIL>` with a proxy set** - the same marker is raised when the
  _proxy's_ hostname won't resolve, so check `https_proxy` before blaming the
  target
- **`<TO>` in `DNS`** - the resolver never answered within `-t`: typically
  UDP/53 blocked, an unreachable nameserver, or an overloaded CoreDNS
- **DNS on a multiple of 5s** - typically a resolver timeout and retry (5s is
  glibc's default): the first nameserver in `resolv.conf` is down, or, in
  Kubernetes, the conntrack race that drops one of the parallel A/AAAA queries
- **High DNS inside Kubernetes** - `ndots:5` sends every short name through the
  cluster search domains first, and that time lands here; a trailing dot
  (`example.com.`) skips them. See
  [Running in a container](installation.md#running-in-a-container)
- **Alpine (musl)** - a different resolver, so its DNS timings don't compare
  with a glibc host's, and large responses can fail as `<DNS-FAIL>` where glibc
  succeeds. See [Alpine Linux](installation.md#alpine-linux)
- **`<BAD-URL>`** - also lands here, because nothing was attempted: the URL is
  malformed, usually a quoting problem in the shell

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
  rest steady, suggests a lost SYN being retransmitted. The retransmit
  typically adds about 1s (Linux's initial timeout; 3s on older stacks), so a
  row that is the median plus a round second is the tell
- **`<TO>` vs `<CONN-FAIL>`** - `<CONN-FAIL>` means something actively said no:
  nothing listening on that port, or a firewall that rejects. `<TO>` here means
  no answer at all: typically a firewall or cloud security group silently
  dropping packets, a host that is down, or an address that isn't routable from
  where you are (a private IP from outside its network)
- **`<CONN-FAIL>` on every row against every endpoint** - suspect the client:
  `-6` on an IPv4-only network, or SELinux blocking a confined service. See
  [Failure Markers](output.md#failure-markers) and
  [Platform Notes](installation.md#platform-notes)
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
- **`<TLS-FAIL>` is not always the certificate** - the marker also covers a
  handshake that broke before any certificate was checked: the peer resetting
  the connection (an IPS, SNI filtering, a server refusing the client's TLS
  versions or ciphers), or `https://` sent to a port that speaks plain HTTP,
  which OpenSSL typically reports as `wrong version number`. The `TLS FAILURE`
  block shows libcurl's message either way
- **`<TLS-FAIL>` on every endpoint, including known-good ones** - suspect the
  client: no CA bundle (Alpine, FreeBSD, minimal images), RHEL in FIPS mode, or
  a PyInstaller build looking for the build host's bundle. See
  [CA bundle locations](installation.md#ca-bundle-locations)
- **`<TO>` in `TLS_HANDSHAKE`** - TCP connected but the handshake never
  finished: typically an overloaded TLS terminator or a middlebox stalling the
  handshake. With `--http3-only`, UDP/443 being blocked
- **`<QUIC-FAIL>`** - the QUIC handshake failed with `--http3-only`: the server
  doesn't speak HTTP/3 at that host and port, or the network filters UDP. See
  [HTTP/2 and HTTP/3](http2-http3.md#--http3-only)

## `[PRE-TRANSFER]` - Client-side & proxy setup

- **Non-zero `PRE-TRANSFER`** - this phase is internal libcurl bookkeeping and
  is normally ~0ms; consistently high values indicate CPU pressure on the
  machine running the script
- **Proxy tunnel setup** - when connecting through an HTTP proxy, the `CONNECT`
  exchange lands in this column rather than in `TCP_CONNECT`
- **A useful control** - because it should be ~0ms on a direct connection, a
  non-zero value warns that the measurements themselves may be distorted by
  local load; treat the rest of that row with suspicion
- **A CPU throttling warning on stderr** - on Linux, when a container's CPU
  limit descheduled the process mid-request, a warning says how many runs were
  hit. Those rows include time spent waiting for CPU, not just the network.
  Remove the CPU limit (keep the request) to fix it. See
  [Running in a container](installation.md#running-in-a-container)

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
- **`<TO>` or `<SEND-FAIL>` in `UPLOAD`** - the body never finished sending:
  typically a server or proxy that stopped reading, or closed the connection
  over a size limit instead of answering `413`, or an uplink too slow for `-t`

## `[1ST_BYTE]` - Server processing

The most diagnostic column in the table. It is not pure server time, though: it
always contains one network round trip, plus anything between you and the
application. [Estimating server time from `1ST_BYTE`](output.md#estimating-server-time-from-1st_byte)
explains how to separate them and where that breaks down.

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
- **`<TO>` in `1ST_BYTE`** - the request reached the server and it never
  answered within `-t`: a hung or deadlocked backend, a long query, or a proxy
  still waiting on one. Raise `-t` once to tell slow from stuck
- **A `504` with `1ST_BYTE` on a round number** - 30s or 60s is typically a
  proxy or load balancer timeout firing (AWS ALB's idle timeout defaults to
  60s), so the number is the proxy's setting, not the backend's time
- **`<NO-DATA>`** - the connection and request went through, but the server
  closed the connection cleanly without sending a byte. Typically a backend process
  that crashed or was killed mid-request, or a proxy dropping the request
- **`<RECV-FAIL>` or `<SEND-FAIL>` here** - the connection was reset before
  any response: typically a WAF or IPS cutting it, a backend restarting, or a
  server that accepts the connection and closes it without reading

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
- **`<TO>` in `BODY_DL`** - the headers arrived but the body didn't finish
  within `-t`: a large download on a slow link, a server stalling mid-body, or
  an endless stream (SSE, long-poll) that will always outlast the timeout. Size
  `-t` to the response you expect
- **`<RECV-FAIL>` in `BODY_DL`** - the connection was cut mid-body: typically a
  backend restart, a proxy's response time limit, or a reset. `TOTAL_BYTES`
  shows how far it got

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
- **Auth problems** - 401/403 when testing protected endpoints with
  `-H "Authorization: ..."`. They show up here as the status code; a 401 or 403
  never becomes a failure marker
- **502, 503 and 504 mean different things** - typically `502` is the proxy
  getting a bad or closed reply from the backend (a crash, the wrong port, a
  protocol mismatch), `503` is no healthy backend or deliberate load shedding,
  and `504` is the proxy giving up waiting, so compare `1ST_BYTE` with its
  timeout
- **403 or 406 that a browser doesn't get** - a WAF or CDN rejecting generic
  clients. Try `-a curl-browser`, then a browser alias. If a browser alias is
  still blocked, the bot protection is fingerprinting TLS or HTTP/2, which still
  sees libcurl whatever `-a` says. See
  [User-Agent aliases](requests.md#user-agent-aliases--a)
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

## Failure markers

A marker replaces the value in the column of the first phase that didn't
complete, so **where** it lands says as much as **which** marker it is. A
failure after `1ST_BYTE` lands in `BODY_DL`, and too many redirects in
`REDIRECT`. Any run that ends in a marker, with no assertion set, makes the
process exit `3`. The columns above cover each marker where it lands; this is
the same information by marker. "Typically" means the usual cause, not the only
one.

| Marker        | Usually lands in                            | Typically means                                                                                                                                     |
| ------------- | ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<DNS-FAIL>`  | `DNS`                                       | The hostname, or the proxy's hostname, doesn't resolve                                                                                              |
| `<BAD-URL>`   | `DNS`                                       | The URL is malformed; nothing was attempted                                                                                                         |
| `<CONN-FAIL>` | `TCP_CONNECT`                               | Actively refused: nothing listening, or a firewall that rejects. On every endpoint, suspect `-6` or SELinux on the client                           |
| `<TLS-FAIL>`  | `TLS_HANDSHAKE`                             | A certificate fault (expired, wrong name, untrusted CA) or a handshake the peer broke off. The `TLS FAILURE` block says which                        |
| `<QUIC-FAIL>` | `TLS_HANDSHAKE`                             | `--http3-only` and the server doesn't speak HTTP/3 there, or UDP is filtered                                                                       |
| `<TO>`        | wherever it was stuck                       | Nothing came back within `-t`. The column is the diagnosis: see `DNS`, `TCP_CONNECT`, `TLS_HANDSHAKE`, `UPLOAD`, `1ST_BYTE` and `BODY_DL` above       |
| `<SEND-FAIL>` | `UPLOAD` with `-d`, otherwise `1ST_BYTE`    | The connection broke while the request was going out: the server or a proxy closed it                                                                |
| `<NO-DATA>`   | `1ST_BYTE`                                  | Connected and sent, then the server closed the connection cleanly without a byte: a backend crash, or a proxy dropping the request                 |
| `<RECV-FAIL>` | `1ST_BYTE` or `BODY_DL`                     | The connection was reset while reading: before the response (a WAF, a restart, a server that accepts and closes at once) or mid-body (`TOTAL_BYTES` shows how far it got) |
| `<RDR-FAIL>`  | `REDIRECT`                                  | A redirect loop, or a chain longer than libcurl will follow                                                                                         |
| `<AUTH-FAIL>` | -                                           | Not expected over HTTP(S). libcurl raises it for FTP-style logins and Kerberos/Negotiate auth, which this tool doesn't use. A 401/403 is an `HTTP_CODE` |
| `<DENIED>`    | -                                           | Not expected over HTTP(S), for the same reason. A 403 is an `HTTP_CODE`                                                                             |
| `<ERR>`       | wherever it was stuck                       | Any other libcurl error. `--capture-on error` records its `curl-errno`; look it up in [libcurl's error list](https://curl.se/libcurl/c/libcurl-errors.html) |

**The same marker on every row against every endpoint** usually means the
problem is on the client, not the network: a missing CA bundle or FIPS mode
(`<TLS-FAIL>`), `-6` on an IPv4-only host (`<CONN-FAIL>`), UDP/443 blocked
(`<TO>` or `<QUIC-FAIL>` with `--http3-only`). See
[Rule out the client first](output.md#failure-markers).

To read what came back on a failed run instead of re-running it, add
[`--capture-on failed`](capture.md).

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
  protected endpoints; a 401/403 in `HTTP_CODE` reveals auth configuration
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
  generic clients and JSON to specific ones. `-H "Accept:"` sends no `Accept`
  header at all
- **406 Not Acceptable** - compare `-a curl` with `-a curl-browser`; a 200 on
  the second means the server wants an HTML `Accept` header, not a browser

