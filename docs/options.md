# Options

[Back to README](../README.md)

Every flag, grouped by topic. Each heading links to the page that covers
those flags in full, with examples and screenshots. `./check-endpoint --help`
prints the same reference plus longer notes.

```
./check-endpoint <url>
./check-endpoint [options] <url>
```

## [Requests](requests.md)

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
| `-P` / `--auto-pin`                             | Resolve once, then pin all repeats to that IP                                                                                                                                                         |
| `-p IP` / `--pin-ip IP`                         | Pin all repeats to a specific IP address                                                                                                                                                              |

## [Percentiles and connection reuse](stats-and-reuse.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--reuse`                                       | Keep the connection open between `-c` runs: run 1 is cold, later runs show `reused` for DNS/TCP/TLS and warm-connection timings. `--stats` splits cold and warm. Not with `-F`                        |
| `--stats`                                       | Print a percentile summary (min/p50/p90/p95/p99/max/mean/stdev) per phase; needs `-c 2` or more. With `-S`, adds a `STREAM GAPS` footer over inter-chunk gaps, which works from `-c 1`                 |

## [HTTP/2 and HTTP/3](http2-http3.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--http2`                                       | Request HTTP/2 via ALPN (HTTPS); falls back to HTTP/1.1 if unsupported                                                                                                                                |
| `--http2-prior-knowledge`                       | Send HTTP/2 over cleartext `http://` (h2c); only when the server is known to speak it                                                                                                                 |
| `--http3-only`                                  | Request HTTP/3 over QUIC with no TCP fallback (`https://` only); `TCP_CONNECT` shows `n/a` and `TLS_HANDSHAKE` covers the whole QUIC handshake                                                        |

## [TLS](tls.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-k` / `--insecure`                             | Skip TLS certificate verification (curl's `-k`). Timings stay accurate, but the whole `<TLS-FAIL>` family stops being reported - see the warning under [Failure Markers](output.md#failure-markers)             |
| `--cacert FILE`                                 | Verify against `FILE` instead of the system trust store. Keeps verification **on**, so use this rather than `-k` for endpoints behind a private CA. Mutually exclusive with `-k`                       |
| `--curves LIST`                                 | Key-exchange groups to offer in the TLS or QUIC handshake, colon-separated, in the TLS backend's names (curl's `--curves`). See [Key-exchange groups](tls.md#key-exchange-groups---curves) |
| `--tls-info`                                    | After the run, print TLS certificate details (issuer, expiry with days left, SANs) and the negotiated TLS version, cipher and key exchange group. A `<TLS-FAIL>` prints the certificate on its own    |

## [Streaming](streaming.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-S` / `--stream`                               | Time the gaps between chunks as they arrive and report `CHUNKS`/`AVG_GAP`/`MAX_GAP` - for testing SSE or chunked-transfer streaming responses. Combine with `--stats` for gap percentiles (ITL)        |

## [Assertions and exit codes](assertions.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--assert-status CODE`                          | Fail (exit 1) if the HTTP status is not `CODE`                                                                                                                                                        |
| `--max-total DUR`                               | Fail if `TOTAL_TIME` exceeds `DUR` (`500ms`, `1s`, `1.5s`)                                                                                                                                            |
| `--max-ttfb DUR`                                | Fail if `1ST_BYTE` (time to first byte) exceeds `DUR`                                                                                                                                                 |
| `--max-dns` / `-tcp` / `-tls` / `-download DUR` | Fail if that individual phase exceeds `DUR`                                                                                                                                                           |
| `--expect-body STR`                             | Fail if the response body does not contain `STR`                                                                                                                                                      |
| `--expect-regex RE`                             | Fail if the response body does not match regex `RE`                                                                                                                                                   |

## [Response headers and provenance](headers.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--show-headers`                                | After the run, print selected response headers and the cache `HIT`/`MISS` verdict                                                                                                                     |
| `--server-hints`                                | After the run, print a per-request summary of server/edge/CDN/backend-identifying headers, flagging which values stay constant, vary, or change every request                                         |
| `--capture-header NAME`                         | Capture a specific response header by name and show its value per request in that summary (repeatable, case-insensitive)                                                                              |
| `--full-cdn`                                    | Show the full comma-chained CDN/cache headers (`x-served-by`, `x-cache`, `x-cache-hits`, `via`); by default these collapse to just the final serving hop with the chain depth noted                   |

## [Cookies](cookies.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `-b DATA\|FILE` / `--cookie`                    | curl-style: literal cookie data (`"name=value"`) if it contains `=`, otherwise a filename to read cookies from. Also turns the cookie engine on, so `Set-Cookie` responses persist across `-c N` runs |
| `-j FILE` / `--cookie-jar`                      | Write all cookies accumulated across every `-c N` run to `FILE` in Netscape jar format (curl's `-c`/`--cookie-jar`, renamed here since `-c` means `--count`)                                          |
| `--show-cookies`                                | After the run, print every cookie sent or received (name, value, domain/path, flags, expiry) across all `-c N` runs                                                                                   |

## [Output capture](capture.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--capture-on WHEN`                             | Record full responses to disk. `WHEN` is `never` (default), `all`, `failed`, `assert`, or `error`; bare `--capture-on` means `failed`                                                                 |
| `--capture-dir DIR`                             | Parent directory for the capture directory (default: `./ce-capture`)                                                                                                                                 |
| `--capture-format FMT`                          | File format for captured runs: `out` (default, plain text with the raw body) or `json` (one JSON object per run)                                                                                     |
| `--capture-body-limit SIZE`                     | Max response body bytes recorded per run (default: `256K`; accepts `512`, `256K`, `1M`, `2MB`)                                                                                                       |
| `--capture-no-body`                             | Record timings, status and headers but not the response body                                                                                                                                         |
| `--capture-secrets`                             | Record the command statement verbatim; by default `Authorization`-style header values, literal `-b` cookie data, `-d` bodies (not `@file`) and URL credentials are written as `<redacted>`                                                        |

## [Prometheus exporter](prometheus.md)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--prometheus`                                  | Run as a Prometheus exporter daemon; re-probes on every scrape (see [contrib](../contrib/check-endpoint-exporter/README.md))                                                                             |
| `--prometheus-port PORT`                        | Port for the `--prometheus` exporter (default: 9109)                                                                                                                                                  |
| `--prometheus-bind ADDR`                        | Bind address for the `--prometheus` exporter (default: all interfaces)                                                                                                                                |

## [Output](../README.md#color-scheme-catppuccin-mocha)

| Flag                                            | Description                                                                                                                                                                                           |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--no-color`                                    | Disable colors (they are already off when output is not a terminal or `NO_COLOR` is set)
