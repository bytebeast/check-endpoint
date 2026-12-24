# Installing check-endpoint

[Back to README](../README.md)

## Requirements

- **Python 3.9+** - the only hard floor in the code is 3.8 (`statistics.fmean`),
  but 3.8 is end-of-life, so 3.9 or newer is recommended.
- **[pycurl](https://pypi.org/project/pycurl/)** - the only Python dependency;
  everything else the script uses is in the standard library.
- **A C toolchain and Python headers** - only when pip builds pycurl from
  source. PyPI publishes prebuilt wheels for CPython 3.10+ on Windows, macOS and
  Linux (glibc 2.28+, x86_64 and aarch64), with libcurl and OpenSSL bundled
  inside, so the libcurl and TLS backend items below only apply elsewhere
  (Python 3.9, Alpine, BSD, older glibc, other architectures) or when you build
  from source on purpose, for example to get HTTP/3.
- **For a source build: system libcurl _and_ its development headers** - pycurl
  links against libcurl at build time and needs `curl-config` on `PATH` to find it. Having the
  `curl` binary installed is not sufficient; the `-dev` / `-devel` package is
  what provides `curl-config`.
- **For a source build: a matching TLS backend** - see the warning below.
- **libcurl built with nghttp2** - only needed for `--http2`. The Linux wheels
  include it. Look for `nghttp2` in `python3 -c 'import pycurl;
  print(pycurl.version)'`; without it, `--http2` exits with code `2` and prints
  how to rebuild.
- **libcurl built with HTTP/3** - only needed for `--http3-only`. Look for
  `nghttp3` in the same output. Homebrew's curl and the container images have it;
  PyPI's prebuilt pycurl wheels and many distribution packages don't, so it
  takes a source build. Without it, `--http3-only` exits with code `2`.
- **A CA certificate bundle** - present by default on most distributions, but
  absent from FreeBSD base and from minimal container images. Without one every
  `https://` target fails at the handshake. See
  [Platform Notes](#platform-notes).

> **The TLS backend must match at compile time and link time.** pycurl has to be
> built against the same TLS library that the libcurl it loads at runtime was
> built with. Get it wrong and the build succeeds, then the script dies on
> import with:
>
> ```
> ImportError: pycurl: libcurl link-time ssl backend (openssl) is different
> from compile-time ssl backend (none/other)
> ```
>
> Every platform documented below ships an OpenSSL-linked libcurl, so set
> `PYCURL_SSL_LIBRARY=openssl` when installing from source.

If you package this (for example a `pyproject.toml`), set
`requires-python = ">=3.9"` so the badge, these docs, and tooling such as ruff
all agree on the minimum version.

---

## Installation

On Python 3.10+ with Linux (x86_64 or aarch64), macOS or Windows,
`pip install pycurl` installs a prebuilt wheel and there's nothing to build.
Everywhere else pip compiles it, so install your platform's build dependencies
from [Platform Notes](#platform-notes) first. `PYCURL_SSL_LIBRARY=openssl` below
pins the TLS backend for a source build and is ignored for a wheel.

> **Homebrew, on macOS or Linux.** `brew install
> bytebeast/check-endpoint/check-endpoint` puts `check-endpoint` on `PATH`, with
> pycurl built against Homebrew's curl, so `--http3-only` works too. The
> formula lives in
> [bytebeast/homebrew-check-endpoint](https://github.com/bytebeast/homebrew-check-endpoint).

> **Or skip the build entirely.** `docker run --rm -it
> ghcr.io/bytebeast/check-endpoint:4 https://example.com` needs nothing installed
> beyond Docker. See [Running in a container](#running-in-a-container).

```bash
git clone https://github.com/bytebeast/check-endpoint.git
cd check-endpoint

# Recommended: install pycurl in a pyenv virtualenv
pyenv virtualenv 3.12.0 check-endpoint-env
pyenv activate check-endpoint-env
PYCURL_SSL_LIBRARY=openssl pip install pycurl

# Or a plain venv
python3 -m venv ~/.venvs/check-endpoint
source ~/.venvs/check-endpoint/bin/activate
PYCURL_SSL_LIBRARY=openssl pip install pycurl

# Or install into the system Python directly
PYCURL_SSL_LIBRARY=openssl pip install pycurl --break-system-packages

chmod +x check-endpoint
```

> **On `--break-system-packages`:** recent Debian, Ubuntu, Fedora, RHEL, Amazon
> Linux 2023 and Alpine mark the system Python as externally managed (PEP 668),
> so a bare `pip install` refuses to run. The flag works, but it drops a
> compiled extension into a directory the package manager owns. A virtualenv
> sidesteps the conflict entirely, and most of these platforms also ship a
> packaged pycurl (see below) if you'd rather not use pip at all.

Verify the install on any platform:

```bash
python3 -c 'import pycurl; print(pycurl.version)'
```

That prints the libcurl version **and** its TLS backend on one line. If it
prints without error, the backends matched and the script will run. The same
line lists `nghttp2` when `--http2` will work and `nghttp3` when `--http3-only`
will. Check here rather than with `curl --version`: a wheel brings its own
libcurl, so the system curl can differ from the one the script loads.

### Shell completion

Bash and zsh completion scripts live in
[`contrib/completions/`](https://github.com/bytebeast/check-endpoint/tree/main/contrib/completions).
They complete every flag, the `-a`, `--capture-on` and `--capture-format`
choices, and filenames for `--cacert`, `-b` and `-j`. Homebrew installs both for
you; from a clone:

```bash
# bash: needs the bash-completion package for the per-user directory,
# otherwise source the file from ~/.bashrc instead
mkdir -p ~/.local/share/bash-completion/completions
cp contrib/completions/check-endpoint.bash \
  ~/.local/share/bash-completion/completions/check-endpoint

# zsh: any directory on $fpath, added before compinit runs in ~/.zshrc
mkdir -p ~/.zsh/completions
cp contrib/completions/_check-endpoint ~/.zsh/completions/
# then in ~/.zshrc: fpath=(~/.zsh/completions $fpath)
```

With Homebrew and zsh, Homebrew's `share/zsh/site-functions` has to be on
`$fpath` before `compinit`. Homebrew's own zsh does that already; for the zsh
macOS ships, see
[Homebrew's shell completion docs](https://docs.brew.sh/Shell-Completion).

---

## Platform Notes

The build deps only matter when pip compiles pycurl: Python 3.9, Alpine,
FreeBSD, or a deliberate source build (for HTTP/3, say). With Python 3.10+ on
x86_64 or aarch64 Linux, a venv and `pip install pycurl` are enough. If a wheel
install then reports `<TLS-FAIL>` against every endpoint, point `--cacert` at
your platform's bundle from [CA bundle locations](#ca-bundle-locations).

| Platform | Packaged pycurl | Build deps | Platform-specific gotcha |
| --- | --- | --- | --- |
| macOS | prebuilt wheel on PyPI | none (`brew install curl` for a source build) | - |
| Ubuntu / Debian | `python3-pycurl` | `libcurl4-openssl-dev` | Must not use the gnutls `-dev` variant |
| RHEL / Rocky / AlmaLinux | `python3-pycurl` | `libcurl-devel` | FIPS mode restricts ciphers; RHEL 8 needs a newer Python |
| CentOS Stream 9/10 | `python3-pycurl` | `libcurl-devel` | CentOS Linux 7 is EOL - see below |
| Amazon Linux 2023 | - | `libcurl-devel` | Conflicts with `libcurl-minimal`; needs a swap first |
| Alpine | `py3-pycurl` | `curl-dev`, `musl-dev` | No CA bundle by default; musl resolver differs |
| FreeBSD | `py311-pycurl` | `curl` package | No CA bundle **and** no curl in base |
| Windows | prebuilt wheel on PyPI | none | Schannel, not OpenSSL, does the TLS |

### macOS

```bash
pip install pycurl
```

pip installs a prebuilt wheel that carries its own libcurl and OpenSSL, so
there's nothing to compile and Homebrew's curl isn't needed. That also means
`curl --version` describes the system curl, not the one pycurl uses; check
`python3 -c 'import pycurl; print(pycurl.version)'` instead, including for
`nghttp2` before using `--http2`.

The wheel's libcurl has no HTTP/3. The Homebrew formula
(`brew install bytebeast/check-endpoint/check-endpoint`) already builds against
Homebrew's curl, which has it. To do the same by hand for `--http3-only`, or if
pip falls back to a source build (no wheel yet for your Python version), note
that Homebrew's curl is keg-only, so prepend it to `PATH` for the build:

```bash
brew install curl
PATH="$(brew --prefix curl)/bin:$PATH" PYCURL_SSL_LIBRARY=openssl \
    pip install --no-binary pycurl pycurl
```

### Ubuntu / Debian

```bash
# Prebuilt wheel (Python 3.10+, which Ubuntu 22.04+ and Debian 12+ ship),
# then pip install pycurl in a venv as in Installation
sudo apt install -y python3-venv ca-certificates

# Zero-compile path (system Python only)
sudo apt install -y python3-pycurl ca-certificates

# Or build it yourself
sudo apt install -y python3-venv python3-dev build-essential \
                    libcurl4-openssl-dev libssl-dev ca-certificates
```

**Gotcha (source builds):** Debian and Ubuntu ship three competing `-dev` packages -
`libcurl4-openssl-dev`, `libcurl4-gnutls-dev` and `libcurl4-nss-dev`. The
runtime `libcurl4` is linked against OpenSSL, so installing the gnutls or nss
variant produces a build that compiles cleanly and then fails at import with a
backend mismatch. If one of the others is already present, `apt install
libcurl4-openssl-dev` will offer to remove it - let it.

### RHEL / Rocky Linux / AlmaLinux / CentOS Stream

```bash
# Prebuilt wheel: needs Python 3.10+, and the default python3 is 3.9 on RHEL 9
# and 3.6 on RHEL 8, so install a newer one and build the venv from it
sudo dnf install -y python3.12
python3.12 -m venv ~/.venvs/check-endpoint

# Zero-compile path, if python3-pycurl is in your enabled repos
sudo dnf install -y python3-pycurl

# Or build it yourself
sudo dnf install -y python3-devel gcc libcurl-devel openssl-devel
```

**RHEL 8 and clones:** the default `python3` is 3.6, below this script's floor,
so use the `python3.12` route above (add `python3.12-devel` for a source build).

**CentOS Linux 7:** end-of-life since June 2024. Its libcurl (7.29) predates
HTTP/2, so `--http2` is refused and `PROTO` will never show `h2`. Its TLS stack also predates TLS 1.3, which makes `TLS_HANDSHAKE`
timings unrepresentative of what a modern client sees. Run the probe from a
container or a newer host instead - measuring through a stack that much older
than your users' defeats the point.

**FIPS mode:** `fips-mode-setup --enabled` restricts libcurl to FIPS-approved
cipher suites. Endpoints negotiating anything outside that set return
`<TLS-FAIL>`. That is the host's policy working correctly, not a fault at the
endpoint - cross-check from a non-FIPS host before escalating to the endpoint
owner.

**SELinux:** running the probe interactively is unconfined and needs nothing.
Running it from a confined systemd service or cron job can have outbound
connections denied, which surfaces as `<CONN-FAIL>` on every request. Check
`ausearch -m avc -ts recent` before assuming the target is down.

### Amazon Linux 2023

AL2023 splits curl into minimal and full packages, and the minimal ones are the
default in every AMI and container image. `libcurl-devel` conflicts with
`libcurl-minimal`, so a plain install fails on a stock instance:

```bash
# Swap to the full libcurl first
sudo dnf swap libcurl-minimal libcurl-full
sudo dnf swap curl-minimal curl-full        # optional, for the curl CLI itself

sudo dnf install -y python3-devel gcc libcurl-devel openssl-devel
```

`sudo dnf install --allowerasing libcurl-devel` resolves the same conflict in
one step if you'd rather not swap explicitly.

- The default `python3` is 3.9, which satisfies the floor but has no prebuilt
  wheel, hence the build above. With `python3.11` pip installs the wheel, and
  the swap and `-devel` packages aren't needed.
- Both the minimal and full libcurl are built against OpenSSL 3 with nghttp2,
  so `--http2` works either way.
- **Amazon Linux 2** (the older one) ships Python 3.7 and a much older curl.
  Treat it like CentOS 7 above.

### Alpine Linux

```bash
# Zero-compile path
apk add --no-cache python3 py3-pycurl ca-certificates
update-ca-certificates

# Or build it yourself
apk add --no-cache python3 python3-dev py3-pip gcc musl-dev \
                   curl-dev openssl-dev ca-certificates
update-ca-certificates
```

PyPI has no musl wheels for pycurl, so pip always compiles it here.

**The CA bundle is the one that bites.** Alpine base images ship without
`ca-certificates`. Without it libcurl has no trust store, and **every**
`https://` target returns `<TLS-FAIL>` at the handshake phase - identical to
what a genuinely broken certificate looks like. If a fresh Alpine container
reports `<TLS-FAIL>` against every endpoint including known-good ones, install
the package before investigating anything else. `--tls-info` is unusable until
this is fixed.

**musl changes what the `DNS` column measures.** Alpine uses musl libc, not
glibc, and its resolver behaves differently: it queries all configured
nameservers in parallel rather than sequentially, and has historically had
weaker EDNS0 handling, so large DNS responses can fail over UDP and surface as
`<DNS-FAIL>` where a glibc host succeeds. Don't compare DNS timings between an
Alpine box and a glibc box - you're measuring two different resolvers.

### FreeBSD

```bash
# Zero-compile path
pkg install -y python311 py311-pycurl ca_root_nss

# Or build it yourself
pkg install -y python311 py311-pip curl ca_root_nss
```

Two things are missing from the base system:

1. **No CA bundle.** FreeBSD base ships no trust store, so without
   `ca_root_nss` every HTTPS request fails verification. The bundle lands at
   `/usr/local/etc/ssl/cert.pem`.
2. **No curl.** Base has `fetch`, not curl. Both `curl-config` (needed to build
   pycurl) and the runtime libcurl come from the `curl` package - FreeBSD
   doesn't split out a separate `-devel` package.

**Shebang:** the script uses `#!/usr/bin/env python3`, but FreeBSD installs
interpreters to `/usr/local/bin` as versioned binaries, and `pkg install
python311` alone does not create a plain `python3`. Either `pkg install python3`
(the meta port that provides the symlink), or invoke it explicitly as
`python3.11 ./check-endpoint`.

### Windows

Python 3.10+ from [python.org](https://www.python.org/downloads/windows/) or
`winget install Python.Python.3.12`, then in PowerShell:

```powershell
py -m venv $HOME\.venvs\check-endpoint
& $HOME\.venvs\check-endpoint\Scripts\python -m pip install pycurl

& $HOME\.venvs\check-endpoint\Scripts\python check-endpoint https://example.com
```

pip installs a prebuilt wheel, so there's nothing to compile. The shebang and
`chmod +x` mean nothing on Windows, so always run the script through Python as
above. Things that differ from the other platforms:

- **The TLS backend is Schannel.** The wheel's libcurl carries both Schannel
  and OpenSSL and uses Schannel, which shows as `(OpenSSL/...) Schannel` in
  `pycurl.version`. It trusts the Windows certificate store, so there's no CA
  bundle to install and corporate roots pushed by Group Policy just work.
  `--cacert` still takes a PEM file.
- **`TLS_HANDSHAKE` measures Schannel.** Don't compare it with numbers taken on
  Linux, macOS or the container, which all use OpenSSL. For comparable numbers,
  run the container below.
- **`--tls-info` can't show the `tls:` line.** Schannel doesn't report the
  negotiated version and cipher, so the line reads `(not reported by this
  libcurl's TLS backend)`. The certificate details above it are unaffected.
- **`--http2` works, `--http3-only` doesn't.** Same as the wheels elsewhere.
- **Colours need a modern terminal.** Windows Terminal renders them. The
  classic console window can print the raw escape codes instead; pass
  `--no-color` or set `$env:NO_COLOR = "1"` there.
- **Redirected output uses the ANSI code page.** If `> out.txt` fails with
  `UnicodeEncodeError` on a non-Western locale, set `$env:PYTHONUTF8 = "1"`.

#### Running it with Docker

With [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
there's nothing else to install, and the same command works in PowerShell and
`cmd`:

```powershell
docker run --rm -it ghcr.io/bytebeast/check-endpoint:4 -c 10 --stats https://example.com
```

- **Git Bash:** `-it` fails there with `the input device is not a TTY`. Prefix
  the command with `winpty`, or drop `-t` and lose the colours.
- **Probing something on your own machine:** inside the container `localhost`
  is the container itself. Use `host.docker.internal` instead, for example
  `http://host.docker.internal:8080/health`. An HTTPS certificate issued for
  `localhost` won't match that name, so expect `<TLS-FAIL>` unless you pass
  `-k`.
- **Files in and out:** `--cacert` and `--capture-dir` see the container's
  filesystem, not yours. Mount the current directory and point them into it:

  ```powershell
  docker run --rm -v "${PWD}:/work" ghcr.io/bytebeast/check-endpoint:4 --capture-on all --capture-dir /work/captures https://example.com
  ```

  In `cmd`, use `-v "%cd%:/work"` instead.
- **What it measures:** TLS through OpenSSL, comparable with Linux and macOS,
  but every request also crosses the NAT of Docker Desktop's WSL 2 VM, and DNS
  goes through Docker's resolver. So `DNS` and `TCP` read a little higher than
  a native run. Run natively to see what this machine sees, and in the container
  to compare TLS with other platforms.

### CA bundle locations

Useful when a `<TLS-FAIL>` needs to be traced to the client rather than the
endpoint:

| Platform | Path | Package |
| --- | --- | --- |
| Debian / Ubuntu | `/etc/ssl/certs/ca-certificates.crt` | `ca-certificates` |
| RHEL / Rocky / Alma / AL2023 | `/etc/pki/tls/certs/ca-bundle.crt` | `ca-certificates` |
| Alpine | `/etc/ssl/certs/ca-certificates.crt` | `ca-certificates` |
| FreeBSD | `/usr/local/etc/ssl/cert.pem` | `ca_root_nss` |
| Windows (Schannel) | Windows certificate store | built in |

If the endpoint uses a private CA rather than a public one, installing the
system bundle won't help - point `--cacert` at your own CA file instead. That
keeps verification on, unlike `-k`.

### Running from cron or a systemd timer

Colors auto-disable when output isn't a TTY (or `NO_COLOR` is set, or
`--no-color` is passed), so nothing extra is needed there. Exit codes pass
through normally: `1` for a breached assertion, `3` for a request that failed
outright. Give
the unit an absolute path to the venv's Python rather than relying on `PATH`.

---

## Running in a container

If you'd rather not build pycurl at all, or you need to probe from inside a
cluster rather than from your laptop, there's a prebuilt CLI image:

```bash
# From anywhere
docker run --rm -it ghcr.io/bytebeast/check-endpoint:4 -c 10 --stats https://example.com

# One-shot from inside a Kubernetes cluster. The sleep lets kubectl attach
# before output starts, otherwise a row gets clipped.
kubectl run check-endpoint --rm -it -q --restart=Never \
    --image=ghcr.io/bytebeast/check-endpoint:4 \
    --command -- sh -c 'sleep 2; exec check-endpoint "$@"' \
    -- -c 10 --stats https://my-svc.my-ns.svc.cluster.local/health
```

The image is the same script with pycurl built against Debian's libcurl and
OpenSSL, so every platform caveat above is handled for you, and `--http3-only`
works too.

Probing from inside a cluster measures a genuinely different path, which is the
point, but two Kubernetes defaults will distort the numbers if you don't know
about them:

- **`ndots:5` inflates the `DNS` column.** Kubernetes appends cluster search
  domains to any name with fewer than five dots, so resolving `example.com`
  fires three NXDOMAIN round trips to CoreDNS before the real query, and all of
  that time lands in `DNS`. The supplied debug pod sets `ndots:1`; a trailing
  dot (`example.com.`) also bypasses it.
- **A CPU limit throttles the prober.** A container that hits its CFS quota is
  descheduled mid-probe, and that stall is indistinguishable from network
  latency in the output. check-endpoint reads the cgroup's throttle counter
  around every run and prints a warning on stderr when it moved.

A long-lived debug pod manifest, a Helm-free `kubectl` recipe, and notes on
service-mesh sidecars are in
**[contrib/check-endpoint-cli](../contrib/check-endpoint-cli/README.md)**.

For scraping metrics continuously rather than running ad-hoc probes, use the
exporter image instead; see
[contrib/check-endpoint-exporter](../contrib/check-endpoint-exporter/README.md).

---

## Standalone executable (PyInstaller)

For a host with no Python, no compiler and no Docker, build a single binary
with [PyInstaller](https://pyinstaller.org/) on a machine where the script
already runs. It bundles the interpreter, pycurl, and the libcurl and OpenSSL
that pycurl was linked against.

```bash
# In the same venv pycurl is installed in
pip install pyinstaller
pyinstaller --onefile --name check-endpoint check-endpoint

./dist/check-endpoint -c 10 --stats https://example.com
```

Copy `dist/check-endpoint` anywhere on the target's `PATH`. Intermediate files
go to `build/` and `check-endpoint.spec`, both safe to delete.

Things to know before you ship it around:

- **Build on the platform you'll run on.** PyInstaller doesn't cross-compile. A
  macOS arm64 build only runs on macOS arm64, and a Linux build needs to be made
  on Linux for the same architecture.
- **Linux binaries only run on the same or newer glibc.** Build on the oldest
  distribution you need to support, or inside a container of it. For Alpine,
  build on Alpine; a glibc build won't run on musl.
- **The TLS stack is the build host's, not the target's.** libcurl and OpenSSL
  come from the build machine, so `TLS_HANDSHAKE` and `PROTO` reflect those
  versions rather than whatever is installed on the target.
- **The CA bundle is the target's.** libcurl looks for the trust store at the
  path it was compiled with on the build host. If that path doesn't exist on the
  target (a Debian build on RHEL, say), every `https://` probe shows
  `<TLS-FAIL>`. Pass `--cacert` with the target's bundle from
  [CA bundle locations](#ca-bundle-locations).
- **`--onefile` unpacks itself to a temp directory on every run.** That costs
  some startup time before the first request (the timings themselves aren't
  affected) and needs a writable temp directory (`$TMPDIR`, else `/tmp`). Use
  `--onedir` instead to get a directory you copy as a whole, which starts
  faster.

