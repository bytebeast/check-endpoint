# Response headers and provenance

[Back to README](../README.md)

## Response headers (`--show-headers`)

Prints a curated set of response headers (server, content type, caching headers,
and so on) from the final response, plus a detected cache `HIT`/`MISS` verdict.
Handy when you suspect a CDN or proxy is the difference between "works on their
end" and "broken from here."

```bash
# Show selected response headers and the cache HIT/MISS verdict
./check-endpoint.py --show-headers https://example.com
```

![check-endpoint --show-headers](../images/show-headers.png)

## Request provenance (`--server-hints`, `--capture-header`, `--full-cdn`)

Where `--show-headers` shows only the final response, `--server-hints` walks
**every** request and prints the headers that reveal which server, edge, CDN, or
backend produced each one (`server`, `via`, `x-served-by`, `x-cache`, `cf-ray`,
`x-amz-cf-pop`, `x-backend`, and more). Each successful run gets a row (number, IP, the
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

```bash
# See which server/edge/backend answered each of 10 requests
./check-endpoint.py -c 10 --server-hints https://example.com

# Track specific headers per request (repeatable, case-insensitive)
./check-endpoint.py -c 10 --capture-header x-backend --capture-header x-pod-name https://example.com

# Every run opens a new connection, so each one can land on a different backend
./check-endpoint.py -c 10 --server-hints https://example.com
```

![check-endpoint -c 10 --server-hints](../images/server-hints.png)

Every row starts with `local-port=`, the source port of that request's
connection, so a slow or failed run can be found in load balancer access logs,
VPC flow logs or `tcpdump`. More on reading these headers is under
[Beyond the columns](what-can-it-find.md#--server-hints----capture-header---cdn-edge--backend-provenance).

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

# Show the full multi-hop CDN chain (final hop only is the default)
./check-endpoint.py -c 10 --server-hints --full-cdn https://example.com
```

