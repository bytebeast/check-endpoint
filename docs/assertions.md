# Assertions and exit codes

[Back to README](../README.md)

## Assertions and exit codes (CI, cron, alerting)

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

![check-endpoint with --assert-status and --max-ttfb breaching](../images/assertions.png)

More examples:

```bash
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
```

![check-endpoint --expect-body](../images/expect-body.png)

Running it on a schedule? See
[Running from cron or a systemd timer](installation.md#running-from-cron-or-a-systemd-timer).
To capture the full response of a run that breaches, add
[`--capture-on failed`](capture.md).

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

