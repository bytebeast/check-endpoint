# Percentiles and connection reuse

[Back to README](../README.md)

## Percentile summary (`--stats`)

With `-c N`, add `--stats` to print a footer with min / p50 / p90 / p95 / p99 /
max / mean / stdev for every phase (plus total bytes). It appears only with 2 or
more successful requests, since percentiles are meaningless below that; p95 and
p99 get useful once you have roughly 20+ runs.

```bash
# Percentile summary across 20 runs
./check-endpoint.py -c 20 --stats https://example.com
```

![check-endpoint -c 20 --stats](../images/stats.png)

With `-S` it also prints a `STREAM GAPS` footer over inter-chunk timings, which
follows different rules - see
[Streaming gap percentiles](streaming.md#streaming-gap-percentiles--s---stats).

## Cold vs warm connections (`--reuse --stats`)

By default every run opens its own connection, so every row is a cold request.
`--reuse` keeps the connection open between runs instead: run 1 pays for DNS,
TCP and TLS as usual, and later runs send their request on the connection it
left open. Those rows show a dim `reused` in `DNS`, `TCP_CONNECT` and
`TLS_HANDSHAKE`, and their `PRE-TRANSFER`, `1ST_BYTE` and `TOTAL_TIME` are what
a browser or a pooled HTTP client sees after its first request.

```bash
# Cold vs warm: run 1 opens the connection, runs 2-10 reuse it
./check-endpoint.py -c 10 --reuse --stats https://example.com
```

![check-endpoint -c 5 --reuse --stats](../images/reuse.png)

Plain text of a similar run, for reference:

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

`--reuse` works over h1, h2 and h3 (see
[HTTP/2 and HTTP/3](http2-http3.md#connection-reuse---reuse)). `--tls-info` and the TLS FAILURE block read
the certificate from the run that did the handshake. It cannot be combined with
`-F`/`--force-dns`, and it has no effect with `-c 1`. Without `--reuse` there is
a single summary group, as before. In exporter mode it works per scrape, with
labelled metrics; see [Prometheus exporter](prometheus.md).

