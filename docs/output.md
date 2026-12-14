# Output: columns and failure markers

[Back to README](../README.md)

What each column measures, what the empty-cell conventions mean, and the
markers that replace a value when a phase fails. For what a column can *point
at* when it looks wrong, see [What Can It Find?](what-can-it-find.md).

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
| `<AUTH-FAIL>` | Authentication denied. libcurl raises this for FTP-style logins and Kerberos/Negotiate auth, not HTTP; a 401/403 shows in `HTTP_CODE` instead |
| `<DENIED>`    | Remote access denied. Not expected over HTTP(S) either; a 403 shows in `HTTP_CODE` |
| `<ERR>`       | Any other libcurl error                           |

Markers are printed at the phase where failure occurred. All subsequent columns
for that row are left blank (`-`), and the next request (if `-c N > 1`) still
runs. What each marker typically means in the column it lands in is under
[Failure markers](what-can-it-find.md#failure-markers).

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

