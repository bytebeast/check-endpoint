# TLS

[Back to README](../README.md)

Certificate details, automatic diagnosis of a failed handshake, and the two
flags that change verification. What the `TLS_HANDSHAKE` column itself can point
at is under
[`[TLS_HANDSHAKE]`](what-can-it-find.md#tls_handshake---tls--security).

```bash
# Verify against a private CA instead of the system trust store
./check-endpoint --cacert /etc/ssl/certs/internal-ca.pem https://internal.corp.example/health

# Skip certificate verification (curl -k); prints a warning to stderr
./check-endpoint -k https://staging.example.com

# Diagnose a TLS failure - the cause and the certificate print on their own
./check-endpoint https://expired.example.com

# Inspect the certificate chain of an endpoint you can't validate
./check-endpoint -k --tls-info https://staging.example.com
```

## TLS certificate inspection (`--tls-info`)

Prints the server certificate's subject, issuer, expiry date with days remaining
(yellow under 30 days, orange under 15, red once expired), and its Subject
Alternative Names. Useful for catching a certificate that is about to lapse
before your users do.

![check-endpoint --tls-info](../images/tls-info.png)

The last line shows what the handshake negotiated, over TCP or QUIC alike:

```
  tls:      TLSv1.3 / TLS_AES_256_GCM_SHA384 / X25519MLKEM768 / id-ecPublicKey
```

That is TLS version, cipher, key exchange group and the server's key type. A
group like `X25519MLKEM768` means the connection used a post-quantum hybrid key
exchange. The text is libcurl's own `-v` line, printed as is, so its layout
depends on the TLS library libcurl was built with. It is absent when the
handshake never completed. A `<TLS-FAIL>` from certificate verification may
still show it, on builds that verify after the handshake (macOS with Apple
SecTrust does).

You do not need this flag to diagnose a *failure* - the same block prints
automatically whenever a run ends in `<TLS-FAIL>`, along with libcurl's
description of what went wrong. See
[Automatic TLS failure diagnosis](#automatic-tls-failure-diagnosis). Use
`--tls-info` when the handshake **succeeds** and you want to see the chain
anyway, typically to check an expiry date before it becomes an outage.

Certificate details are collected independently of verification, so `-k
--tls-info` works and is often the fastest way to find out *why* an endpoint
fails: you get to read the chain it is actually serving even though you cannot
validate it. Check the SANs first - a certificate with no `subjectAltName`, or
one that omits the hostname you requested, is the most common cause of a
`<TLS-FAIL>` that survives pointing `--cacert` at the correct CA.

## Automatic TLS failure diagnosis

`<TLS-FAIL>` in the table says the handshake did not complete. It does not say
why - and the three usual causes (an expired certificate, a name the
certificate does not cover, an untrusted CA) share one libcurl error number and
one marker between them. So when a run fails that way, the details print on
their own, with no flag: libcurl's verify result ("certificate has expired",
"self-signed certificate", "no alternative certificate subject name
matches...") followed by the offending certificate.

![check-endpoint against an expired certificate](../images/tls-fail.png)

Or as text:

```
TLS FAILURE
  SSL certificate OpenSSL verify result: certificate has expired (10)  (runs 1, 2)

TLS CERTIFICATE
  subject:  CN = 127.0.0.1
  issuer:   CN = 127.0.0.1
  expires:  Jul 30 18:34:58 2026 GMT  (EXPIRED 36 days ago)
  san:      IP Address:127.0.0.1
```

**No second request is made.** libcurl records the peer's certificate chain
from inside the verification callback, *before* it aborts the connection, so
the certificate shown is the one served on the run that actually failed. That
matters for an intermittent fault: a diagnostic re-fetch would be diagnosing a
different connection, and might well succeed and tell you nothing.

Messages are grouped by text, not printed once per run - ten runs against one
broken endpoint is one line. Distinct messages stay separate, though, and that
is worth watching for: a host alternating between "certificate has expired" and
"self-signed certificate" is load-balancing across replicas whose certificates
differ, which nothing in the table can show you.

If the handshake failed before any certificate was presented - a protocol or
cipher mismatch, SNI rejected, the connection closed early - the block says so
instead of printing an empty certificate. Passing `--tls-info` as well does not
print the certificate twice.

## TLS verification (`-k`/`--insecure`, `--cacert`)

Verification is on by default (`SSL_VERIFYPEER` and `SSL_VERIFYHOST` both set),
matching curl. Two flags change that:

```bash
# verify against a private CA - verification stays ON
./check-endpoint --cacert /etc/pki/ca-trust/source/anchors/internal.pem \
    https://internal.corp.example/health

# skip verification entirely - only when the cert is knowingly broken
./check-endpoint -k https://staging.example.com/

# read the chain of an endpoint you cannot validate
./check-endpoint -k --tls-info https://staging.example.com/
```

Reach for `--cacert` first. It covers the common internal-endpoint case - a
private CA the host doesn't trust - without giving up the tool's ability to
report certificate faults. `-k` is for the narrower case where the certificate
is known to be broken (self-signed with no SAN, expired on purpose, hostname
deliberately mismatched) and you need the timings regardless.

![check-endpoint -k --tls-info against a self-signed certificate](../images/tls-insecure.png)

The two are mutually exclusive: passing both is an error rather than a silent
preference for one, since `-k` would make a CA bundle you deliberately supplied
do nothing. A `--cacert` path that doesn't exist is also an error, rather than
falling back to the system store and quietly verifying against something else.

See the warning under [Failure Markers](output.md#failure-markers) for what `-k` does to
the output.

## Key-exchange groups (`--curves`)

`--curves` sets which key-exchange groups the client offers, as a
colon-separated list in the TLS backend's names, the same as curl's `--curves`.
With OpenSSL 3.5 the default offers a post-quantum `X25519MLKEM768` key share
(1216 bytes) alongside `x25519`, which pushes the ClientHello past one QUIC
packet and one TCP segment. When a handshake is slow or fails in a way the
server's other clients don't see, compare the default against a classic group:

```bash
./check-endpoint -c 10 --http3-only https://example.com/
./check-endpoint -c 10 --http3-only --curves X25519 https://example.com/
```

If the bimodal or failing `TLS_HANDSHAKE` goes away with `X25519`, something on
the path is losing the second packet of the larger ClientHello. Offering only
`X25519MLKEM768` tells you whether the server supports it. `--tls-info` shows
the group that was actually negotiated.

A name the backend does not know fails each run, not the command, with
libcurl's reason in the `FAILURE` block under the table. A backend that cannot
choose groups at all, such as Schannel in PyPI's Windows wheel, is an argument
error (exit 2) before any request is made.

