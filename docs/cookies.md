# Cookies

[Back to README](../README.md)

## Cookies (`-b`/`--cookie`, `-j`/`--cookie-jar`, `--show-cookies`)

`-b` is curl-compatible, and told apart the same way curl does it: if the
argument contains a `=`, it's treated as literal cookie data to send
(`-b "session=abc123; theme=dark"`); otherwise it's treated as a filename to
read cookies from (Netscape jar format, or raw `Set-Cookie` lines). Either form
also turns the cookie engine **on**, so `Set-Cookie` responses are captured and
sent back automatically on later requests - not just parsed and discarded.

`-j FILE` writes every cookie accumulated across the whole run to `FILE` in
Netscape jar format once it finishes. This is curl's `-c`/`--cookie-jar` -
renamed to `-j` here since `-c` is already `--count`.

`--show-cookies` prints everything the cookie engine is holding after the run:
name, value, domain/path, `secure`/`httponly`/subdomain flags, and expiry
(colored the same way `--tls-info`'s certificate countdown is - green healthy,
yellow close, peach near, red expired; session cookies just show "session" since
they have no fixed expiry). It works with or without `-b`/ `-j` - by itself it
just turns the engine on so you can see what a server sets.

**Cookies persist across `-c N` runs.** Every run in a single invocation
normally starts from a completely fresh libcurl handle with nothing carried
over - cookie handling is the one deliberate exception. All runs share one
cookie engine, the same way two separate `curl -b jar -c jar` invocations share
state through a jar file on disk. That means a `Set-Cookie` from run 1 is
automatically sent back on run 2 and beyond, so you can test login flows and
session-affinity behavior across a sequence of requests instead of just one.

```bash
# send a literal cookie
./check-endpoint.py -b "session=abc123" https://example.com

# round-trip a session: load a jar, reuse it for 5 requests, save it back
./check-endpoint.py -b cookies.txt -j cookies.txt -c 5 https://example.com

# confirm a login endpoint sets a session cookie that carries into request 2
./check-endpoint.py -c 2 -X POST -d '{"user":"me","pass":"x"}' \
    -H "Content-Type: application/json" -b cookies.txt -j cookies.txt \
    --show-cookies https://example.com/login

# Send cookies read from a Netscape-format jar file
./check-endpoint.py -b cookies.txt https://example.com

# Save whatever cookies the server sets to a jar file (curl's -c, renamed -j here)
./check-endpoint.py -j cookies.txt https://example.com

# See exactly what cookies were sent/received across all -c N runs
./check-endpoint.py -c 5 --show-cookies https://example.com
```

![check-endpoint -c 2 --show-cookies](../images/show-cookies.png)

> **Note on literal `-b "name=value"` cookies:** they're sent correctly, but
> won't themselves show up in `--show-cookies` or a `-j` jar - libcurl sends
> literal cookie data directly as the `Cookie` header without adding it to the
> cookie engine's store. They only appear there if the server also sends them
> back via `Set-Cookie`. Cookies loaded from a **file** (`-b cookies.txt`) or
> received via `Set-Cookie` always go through the store, so those do show up.

