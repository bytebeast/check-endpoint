# HTTP/2 and HTTP/3

[Back to README](../README.md)

Three flags pick the protocol. They are mutually exclusive, and the `PROTO`
column (printed last, after `TOTAL_BYTES`) shows what was actually used: `h1`
(HTTP/1.1), `h1.0` (HTTP/1.0), `h2` (HTTP/2) or `h3` (HTTP/3).

| Flag                      | What it does                                                                                                                                   |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `--http2`                 | Request HTTP/2 via ALPN (HTTPS); falls back to HTTP/1.1 if unsupported                                                                         |
| `--http2-prior-knowledge` | Send HTTP/2 over cleartext `http://` (h2c); only when the server is known to speak it                                                          |
| `--http3-only`            | Request HTTP/3 over QUIC with no TCP fallback (`https://` only); `TCP_CONNECT` shows `n/a` and `TLS_HANDSHAKE` covers the whole QUIC handshake |

## `--http2`

libcurl sends the `h2` ALPN token during the TLS handshake, and the server
answers `h2` or falls back to `http/1.1`. libcurl 7.62+ built with nghttp2
already negotiates `h2` over HTTPS by default, so `PROTO` often shows `h2`
without the flag. `--http2` makes the request explicit and fails fast (exit
`2`, with rebuild instructions) when nghttp2 is missing.

```bash
./check-endpoint -c 5 --http2 https://www.cloudflare.com
```

![check-endpoint --http2](../images/http2.png)

If `PROTO` shows `h1` despite `--http2`, the server or a proxy in the path is
downgrading the connection. An `h1.0` is worth investigating on its own: it
usually means an old proxy, and HTTP/1.0 disables keep-alive by default.

## `--http2-prior-knowledge`

Sends HTTP/2 frames straight onto a plain `http://` connection with no TLS (h2c,
RFC 7540 Section 3.4). Only useful when you control both ends and know the
server accepts h2c; most public servers reject it. For HTTPS use `--http2`.

```bash
./check-endpoint --http2-prior-knowledge http://my-svc.my-ns.svc.cluster.local:8080/health
```

## `--http3-only`

Requests HTTP/3 over QUIC (UDP) with no fallback to TCP, like curl's flag of the
same name. There is no fallback mode because which transport wins is only known
at the first byte, too late for the live `TCP_CONNECT` and `TLS_HANDSHAKE`
cells. It needs an `https://` URL; `http://` exits `2`.

```bash
./check-endpoint -c 5 --http3-only https://www.cloudflare.com
```

![check-endpoint --http3-only](../images/http3.png)

- **`TCP_CONNECT` is `n/a`** - QUIC runs over UDP and has no TCP handshake
- **`TLS_HANDSHAKE` is the whole QUIC handshake**, transport included, measured
  from the end of DNS. Compare it with `TCP_CONNECT` + `TLS_HANDSHAKE` from an
  `h2` run, not with `TLS_HANDSHAKE` alone
- **`<TO>` or `<QUIC-FAIL>` in `TLS_HANDSHAKE` on every row** - the server does
  not speak HTTP/3, or the network blocks UDP/443 (common on corporate
  networks). Try a known HTTP/3 endpoint before blaming the target
- **`h3` only appears with this flag** - libcurl doesn't try HTTP/3 by default,
  so an HTTP/3-capable endpoint shows `h2` without it

### HTTP/3 advertised but not used

You do not have to guess which endpoints speak HTTP/3. When an `https://`
response carries an `h3` entry in its `Alt-Svc` header and the run used `h1` or
`h2`, a note on stderr after the table says so and shows the header, for example
`note: the server advertises HTTP/3 (alt-svc: h3=":443"; ma=86400); add
--http3-only to measure it`. On a libcurl without HTTP/3 it says `--http3-only`
cannot measure it there instead. An entry naming a different host or port means
the h3 endpoint is elsewhere, so `--http3-only` against the same URL may still
fail.

## Requirements

Check the libcurl pycurl actually loads, which may not be the system curl's:

```bash
python3 -c 'import pycurl; print(pycurl.version)'
```

- **`nghttp2`** in that output is needed for `--http2` and
  `--http2-prior-knowledge`. PyPI's Linux wheels include it
- **`nghttp3`** is needed for `--http3-only`. Homebrew's curl and the container
  images have it; PyPI's prebuilt pycurl wheels and many distribution packages
  don't, so it takes a source build. See
  [macOS](installation.md#macos) for building against Homebrew's curl
- **CentOS Linux 7** ships a libcurl (7.29) that predates HTTP/2, so `--http2`
  is refused there. See [Platform Notes](installation.md#platform-notes)

## Connection reuse (`--reuse`)

`--reuse` keeps the connection open between `-c` runs and works over h1, h2 and
h3. Over HTTP/2 each later run is a new stream on the same TCP connection; over
HTTP/3 it is a new stream on the same QUIC connection. Either way `DNS`,
`TCP_CONNECT` and `TLS_HANDSHAKE` read `reused` after run 1. The diagrams below
show where those streams go. How to read cold vs warm numbers is in
[Cold vs warm connections](stats-and-reuse.md#cold-vs-warm-connections---reuse---stats).

```bash
./check-endpoint -c 5 --reuse --http2 https://www.cloudflare.com
```

## How the timers line up

The [curl `-w` timeline](../README.md#mapping-to-curl--w-variables) on the
README is HTTP/1.1. The timers are the same for the other two
protocols, but what happens between them differs. What each column does and
doesn't include is in [Reading the timings](output.md#reading-the-timings).

**HTTP/2** agrees on `h2` through ALPN inside the TLS handshake, so it costs no
extra round trip and every timer lands where it does for HTTP/1.1. The request
is a `HEADERS` frame on a stream, and `1ST_BYTE` ends at the response `HEADERS`
frame. With `--reuse`, the next run sends its request as a new stream on the
same connection, which is why its `DNS`, `TCP_CONNECT` and `TLS_HANDSHAKE` read
`reused`.

<p align="center">
  <img src="../images/http2-timeline.png" alt="curl -w timers on an HTTP/2 request: DNS, TCP and TLS handshakes as for HTTP/1.1 with ALPN choosing h2, then preface, SETTINGS and HEADERS on stream 1, the response HEADERS ending 1ST_BYTE and DATA frames ending TOTAL_TIME, and a --reuse run sending stream 3 on the same connection">
</p>

**HTTP/3** (`--http3-only`) runs over QUIC on UDP. QUIC carries TLS 1.3 inside
its own handshake, so the transport and TLS handshakes are one round trip:
`TCP_CONNECT` is `n/a` and `TLS_HANDSHAKE` covers the whole QUIC handshake from
the end of DNS. Compare it with `TCP_CONNECT` + `TLS_HANDSHAKE` from an `h2` run,
not with `TLS_HANDSHAKE` alone.

<p align="center">
  <img src="../images/http3-timeline.png" alt="curl -w timers on an HTTP/3 request: DNS, then a single QUIC and TLS 1.3 handshake over UDP ending time_appconnect, so TCP_CONNECT is n/a, then SETTINGS and HEADERS on stream 0, the response HEADERS ending 1ST_BYTE and DATA ending TOTAL_TIME, and a --reuse run sending stream 4 on the same QUIC connection">
</p>

