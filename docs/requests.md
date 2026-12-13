# Shaping the request

[Back to README](../README.md)

Flags that decide what gets sent, how many times, and where to. Most are
curl-compatible: `-H`, `-d`, `-X`, `-4`/`-6`, `-F`, `-a`, `-p`/`-P`.

## Repeat count and timeout (`-c`, `-t`)

`-c N` runs the request `N` times (default 1). Run with `-c 10` or `-c 20` to
surface patterns invisible in a single request: round-robin backends, an
occasional `<TO>`, a 502 mixed in with the 200s. `-t N` is the per-request
timeout in seconds (default 10); a request that exceeds it shows `<TO>` in the
phase it was stuck in.

```bash
# Single request
./check-endpoint.py https://example.com

# 10 requests with a 5-second timeout
./check-endpoint.py -c 10 -t 5 https://example.com
```

![check-endpoint -c 10](../images/basic.png)

By default every run is a cold request with its own DNS lookup, TCP connection
and TLS handshake. To keep the connection open between runs, see
[`--reuse`](stats-and-reuse.md#cold-vs-warm-connections---reuse---stats).

## Headers, body and method (`-H`, `-d`, `-X`)

- `-H 'K: V'` adds a request header, repeatable
- `-d DATA` sends a request body and implies POST; prefix with `@` to read it
  from a file. A body adds the `UPLOAD` column (libcurl 8.10+), which splits
  sending the body out of `1ST_BYTE`
- `-X METHOD` forces a method (`PUT`, `DELETE`, ...)

```bash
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
```

![check-endpoint -d with the UPLOAD column](../images/post-upload.png)

What the `UPLOAD` column can reveal (the one-second `Expect: 100-continue`
stall, among others) is under
[`[UPLOAD]`](what-can-it-find.md#upload---request-body-upload-only-with--d).
Testing authenticated and write endpoints is covered under
[`-H` / `-d` / `-X`](what-can-it-find.md#-h---d---x---authentication--specific-endpoints).

## User-Agent aliases (`-a`)

`-a ALIAS` sends a baked-in User-Agent: `chrome`, `firefox`, `edge`, `safari`,
`googlebot`, `curl`, `pycurl`, `curl-browser`. Browser aliases and
`curl-browser` also send browser `Accept`/`Accept-Language` headers unless `-H`
sets them. A `406 Not Acceptable` with `-a curl` that turns into a `200` with
`-a curl-browser` means the server wants an HTML `Accept` header, not a browser.

## IP version and pinning (`-4`, `-6`, `-P`, `-p`)

- `-4` forces IPv4 resolution (the default), `-6` forces IPv6. Run both against
  the same host to compare the two paths
- `-P` resolves once and pins every repeat to that IP, so a DNS round-robin
  doesn't spread `-c N` runs across different backends
- `-p IP` pins every repeat to an IP you choose, to isolate one backend

```bash
# Force IPv6, use Chrome's User-Agent
./check-endpoint.py -6 -a chrome https://example.com

# Pin all repeats to the first resolved IP (avoids round-robin drift)
./check-endpoint.py -c 10 -P https://example.com

# Pin to a specific known IP
./check-endpoint.py -c 10 -p 93.184.216.34 https://example.com
```

![check-endpoint -c 10 -P](../images/pin.png)

`-6` on a host without IPv6 gives `<CONN-FAIL>` on every row; see
[Failure Markers](output.md#failure-markers).

## Re-resolving on redirects (`-F`)

`-F`/`--force-dns` re-resolves DNS and opens a new connection on every redirect
hop. Without `--reuse`, separate runs never share either anyway. It cannot be
combined with `--reuse`.
