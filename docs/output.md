# Output: columns and failure markers

[Back to README](../README.md)

What each column measures, what the empty-cell conventions mean, and the
markers that replace a value when a phase fails. For what a column can *point
at* when it looks wrong, see [What Can It Find?](what-can-it-find.md). For what
each timing column does and doesn't include, see
[Reading the timings](#reading-the-timings).

## Columns

| Column          | Description                                                                                                                                                                             |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `#`             | Request number                                                                                                                                                                          |
| `IP_ADDRESS`    | First address curl opens a socket to (the proxy's, with one set); if curl ends up on another, the row ends with `(connected: IP)`                                                       |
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
> [Streaming gap percentiles](streaming.md#streaming-gap-percentiles--s---stats).

## Reading the timings

Every timing column is measured by libcurl on the machine running the probe, so
it shows what the client saw. That is not always what the column name suggests,
and most misreadings come from that gap. The table below says what each column
covers and what it is easy to assume it covers but doesn't. For what to do when
a column looks wrong, see [What Can It Find?](what-can-it-find.md).

Two terms used below:

- A **round trip** (RTT) is one message from the client plus the reply coming
  back. It is the network latency between the two ends.
- The **origin** is the server running your application. A CDN, load balancer
  or proxy in front of it is the **edge**. When there is one, the client's
  connection ends at the edge, and the edge opens its own connection to the
  origin, which the client never sees.

| Column | What it measures | What it doesn't, and common misreads |
| --- | --- | --- |
| `DNS` | How long it took to turn the hostname into an IP address, as answered by the resolver your machine is configured to use. | It doesn't measure how fast the domain's DNS is for anyone else. Your resolver may answer from its cache, which is why runs after the first often read ~0ms. A low number means your resolver answered quickly, not that the domain's authoritative servers did. With `-p`, or on repeats with `-P`, curl is handed the address up front, so there is no real lookup to time. |
| `TCP_CONNECT` | The TCP handshake, which takes one round trip to whatever accepted the connection. On a direct connection it is the cleanest network latency number in the row. | Behind an edge it is latency to the edge, not to the origin. A fast value says nothing about how far away or how busy the origin is. Through an HTTP proxy it is the connection to the proxy. `n/a` with `--http3-only`, because QUIC has no separate TCP step. |
| `TLS_HANDSHAKE` | Negotiating encryption with that same endpoint, including the client checking the certificate chain. Without `--reuse`, no run keeps a TLS session from an earlier one, so every run pays for a full handshake. | It doesn't include the edge's TLS setup to the origin. If the edge has to open that connection, the time lands in `1ST_BYTE`. A full TLS 1.3 handshake takes one round trip and TLS 1.2 takes two, so a change in negotiated TLS version alone can halve or double this column with no change in network or load. `--tls-info` shows which version was used. With `--http3-only` it covers the whole QUIC handshake, transport and encryption together. |
| `PRE-TRANSFER` | The gap between "connection ready" and "ready to send the request". libcurl does almost nothing in between, so it is normally ~0ms. | It is not the time to send the request. That is counted in `1ST_BYTE`, or in `UPLOAD` when there is a body. A value consistently above ~0ms usually means the machine running the probe was short on CPU, which makes the rest of that row suspect too. See [`[PRE-TRANSFER]`](what-can-it-find.md#pre-transfer---client-side--proxy-setup). |
| `UPLOAD` (`-d` only) | Time to send the request, body included. Needs libcurl 8.10 or newer. | It doesn't tell you the server has received the body. The clock stops when the last byte is handed to the probe machine's operating system, so a body small enough to fit in the socket buffer reads `<1ms` even on a slow link. `-` means the server answered before the body went out, a `413` or `401` for example. |
| `1ST_BYTE` | From the moment the request is ready to go out until the first byte of the response arrives. When `UPLOAD` is shown, it starts once the upload finishes. | It is not pure server processing time. It always contains one round trip (the request travelling out, the first byte travelling back), plus anything between the client and your application, such as queueing at a load balancer, or the edge opening its own connection to the origin. On a CDN cache hit the origin may not have been involved at all. Without `UPLOAD` (no `-d`, or libcurl older than 8.10), the time to send a body is in here too. It is also not curl's `time_starttransfer`, which counts from the start of the whole request. When a server answers `Expect: 100-continue`, the first byte is the `100`, so this column reads `<1ms` and the processing time shows up in `BODY_DL` instead. |
| `REDIRECT` | How many redirects were followed and the total time spent on them, from the start of the first request to the start of the final one. Each hop's DNS, connecting, TLS and response all count here. | None of that time appears in any other column, because every other column describes the final request only. A hop to the same host can reuse the open connection, so it may skip DNS, TCP and TLS. With `-F`, every hop pays for a new lookup and connection. |
| `BODY_DL` | From the first byte of the response to the last. | It is not just your bandwidth. It also contains the server still generating or streaming the response, and TCP slow-start (a new connection starts by sending a little and ramps up, and every run opens a new connection unless `--reuse` is passed). The probe also doesn't ask for compression, so the body can be several times larger than what a browser downloads. Add `-H "Accept-Encoding: gzip"` to compare. |
| `TOTAL_TIME` | The whole request from start to finish, redirects included. The only cumulative column. | It won't equal the sum of the other columns when there were redirects, because that time is only in `REDIRECT`. It leaves out the probe's own startup, so it is the request's time, not the command's. |

### Estimating server time from `1ST_BYTE`

On a direct connection, `TCP_CONNECT` is about one round trip, and `1ST_BYTE`
contains one round trip plus the server's time. So `1ST_BYTE` minus
`TCP_CONNECT` estimates how long the server took to start answering. It is only
an estimate, for these reasons:

- **It doesn't isolate the origin.** Behind an edge, `TCP_CONNECT` is the round
  trip to the edge, so the difference is everything past the edge added
  together: queueing there, the edge's connection to the origin, and the
  origin's own work. On a CDN cache hit it is the edge's time alone.
- **One handshake is one sample.** Network jitter on either side moves the
  difference by the same amount, so for a fast server it can come out near zero
  or slightly negative. Compare medians over `-c 10` or more with `--stats`,
  not single rows.
- **Upload time can be inside it.** Without an `UPLOAD` column, the time to
  send a request body is part of `1ST_BYTE`, so the difference grows with body
  size even when the server doesn't slow down.

How these timers line up over HTTP/2 and HTTP/3 is in
[HTTP/2 and HTTP/3](http2-http3.md#how-the-timers-line-up).

## Failure Markers

| Marker        | Meaning                                           |
| ------------- | ------------------------------------------------- |
| `<TO>`        | Request timed out (`-t`/`--timeout` exceeded)     |
| `<DNS-FAIL>`  | DNS resolution failed                             |
| `<CONN-FAIL>` | TCP connection refused or failed. With `--http3-only`, also a host that does not answer QUIC on UDP at all |
| `<QUIC-FAIL>` | QUIC handshake failed (`--http3-only`)            |
| `<TLS-FAIL>`  | TLS handshake or certificate verification failed. A `TLS FAILURE` block after the table names the specific cause and prints the offending certificate - no re-run needed |
| `<NO-DATA>`   | Connection succeeded but server sent nothing back |
| `<SEND-FAIL>` | Failed to send the request mid-transfer           |
| `<RECV-FAIL>` | Failed to receive the response mid-transfer       |
| `<RDR-FAIL>`  | Too many redirects                                |
| `<BAD-URL>`   | Malformed URL                                     |
| `<AUTH-FAIL>` | Authentication denied. libcurl raises this for FTP-style logins and Kerberos/Negotiate auth, not HTTP; a 401/403 shows in `HTTP_CODE` instead |
| `<DENIED>`    | Remote access denied. Not expected over HTTP(S) either; a 403 shows in `HTTP_CODE` |
| `<ERR>`       | Any other libcurl error                           |

Markers are printed at the phase where failure occurred. All subsequent columns
for that row are left blank (`-`), and the next request (if `-c N > 1`) still
runs. What each marker typically means in the column it lands in is under
[Failure markers](what-can-it-find.md#failure-markers).

A `FAILURE` block after the table prints libcurl's own message for each failed
run, grouped when runs fail the same way, so a `<CONN-FAIL>` says whether the
port refused or nothing answered. `<TLS-FAIL>` runs go in the `TLS FAILURE`
block instead.

```text
FAILURE
  Failed to connect to browserleaks.com:443 after 385 ms: Could not connect to server  (runs 1, 2)
```

![check-endpoint showing <DNS-FAIL>, <CONN-FAIL> and <TO> markers](../images/failure-markers.png)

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
> before the network. See [Platform Notes](installation.md#platform-notes).

> **`-k` removes `<TLS-FAIL>` entirely.** With verification off, the three
> libcurl errors behind that marker - untrusted CA, certificate problem, and
> hostname/peer verification failure - can no longer be raised, so a run against
> an endpoint with a genuinely broken certificate produces a table that looks
> exactly like a healthy one. A clean `-k` run has **not** shown the certificate
> is good; it has shown nothing about the certificate at all.
>
> The script prints a warning to stderr on every `-k` run, records
> `tls-verified: no` in capture files (`"tls_verified": false` with
> `--capture-format json`), and exports
> `check_endpoint_tls_verification_disabled 1` in `--prometheus` mode, so the
> flag is always recoverable from the artefact rather than only from the command
> line that produced it. If you paste a `-k` table into a ticket, say so.
>
> Where the endpoint uses a private CA, `--cacert` is the better tool: it keeps
> verification on, so real certificate faults are still reported.

