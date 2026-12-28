# Changelog

## v4.4.0 (2026-12-28)

### Features

- **exporter**: add info and start-time metrics and Grafana dashboard

### Bug Fixes

- redact -d bodies and URL credentials in shared output

## v4.3.0 (2026-12-24)

### Features

- **completions**: add bash and zsh shell completion

### Documentation

- list --curves and failure reasons in the features
- regenerate failure-markers screenshot with FAILURE block
- reword README intro to mention AI assistance

<!-- also in this release: build -->

## v4.2.0 (2026-12-15)

### Features

- **output**: print libcurl's reason for non-TLS failures
- **tls**: add --curves to pick key-exchange groups

## v4.1.0 (2026-12-14)

### Features

- **image**: build pycurl against Debian libcurl for HTTP/3

### Documentation

- link the docs site from the README header

## v4.0.3 (2026-12-14)

### Bug Fixes

- take IP_ADDRESS from curl so DNS times a cold lookup

### Documentation

- explain what each timing column does and doesn't measure

## v4.0.2 (2026-12-13)

### Bug Fixes

- handle Windows' Schannel wheel and code page

### Documentation

- **contributing**: add test coverage instructions
- **readme**: label the options link Command Line Options
- point docs/ folder readers at the docs site
- **capture**: add JSON capture sample

<!-- also in this release: build, ci, test -->

## v4.0.1 (2026-12-13)

### Bug Fixes

- **output**: set the HTTP/3 note apart and colour it

### Documentation

- add Homebrew install and point image refs at :4
- **site**: add a Homebrew install card

<!-- also in this release: ci -->

## v4.0.0 (2026-12-13)

### Refactoring

- drop the .py extension from the script

### Breaking Changes

- drop the .py extension from the script

## v3.9.0 (2026-12-13)

### Features

- **capture**: add --capture-format json

### Documentation

- add security policy and contributing guide
- **readme**: add OpenSSF Best Practices badge
- **readme**: add test badge, drop stars and status badges
- **site**: mention JSON in the output capture card

<!-- also in this release: chore -->

## v3.8.2 (2026-12-13)

### Bug Fixes

- **help**: stop claiming a 401/403 produces <AUTH-FAIL>

### Documentation

- split README into docs/ pages with per-feature screenshots
- **what-can-it-find**: explain each failure marker by column

## v3.8.1 (2026-12-12)

### Bug Fixes

- **cli**: only suggest --http3-only when this libcurl has HTTP/3

### Documentation

- add HTTP/2 and HTTP/3 timelines and refresh for --reuse
- **images**: regenerate sample output with tls: and --reuse

<!-- also in this release: chore, ci -->

## v3.8.0 (2026-12-12)

### Features

- **cli**: note when a server advertises HTTP/3 that was not used

## v3.7.0 (2026-12-12)

### Features

- **tls-info**: show negotiated TLS version, cipher and group
- **cli**: add --reuse to measure warm connections across runs
- **exporter**: support --reuse with cold and warm metric series

### Documentation

- **images**: fit the social preview inside GitHub's banner crop

## v3.6.2 (2026-12-12)

### Bug Fixes

- **cli**: make the HTTP/2 and HTTP/3 rebuild advice force a source build

### Documentation

- lead install docs with pycurl wheels and refresh images

<!-- also in this release: build -->

## v3.6.1 (2026-12-12)

### Bug Fixes

- **cli**: colour h3 like h2 in the PROTO column

### Documentation

- note the container images have no HTTP/3

## v3.6.0 (2026-12-12)

### Features

- add --http3-only for HTTP/3 over QUIC

### Documentation

- cover --http3-only, <QUIC-FAIL> and CPU throttling

## v3.5.0 (2026-12-12)

### Features

- warn when cgroup CPU throttling skews timings

### Bug Fixes

- **exporter**: drop CPU limit so throttling doesn't skew timings

<!-- also in this release: ci, test -->

## v3.4.1 (2026-12-09)

### Bug Fixes

- **cli**: resolve IP for URLs without a scheme

### Documentation

- **images**: regenerate README screenshots
- **images**: label both body segments in the curl timeline
- **images**: mark the final body arrow as the last segment
- **site**: sync curl timeline diagram with images/
- **images**: use output column names in phases diagram

<!-- also in this release: chore, test -->

## v3.4.0 (2026-11-28)

### Features

- **cli**: add UPLOAD phase, local port and curl -w mapping

<!-- also in this release: ci -->

## v3.3.1 (2026-11-19)

### Bug Fixes

- **release**: bump from last tag, refuse drift and shallow clones

### Documentation

- show ce-capture/ parent in capture layout docs
- add PyInstaller standalone build and macOS wheel notes

## v3.3.0 (2026-11-18)

### Features

- **cli**: write captures under ./ce-capture by default

## v3.2.0 (2026-11-17)

### Features

- **cli**: send browser Accept headers with browser UA aliases

### Documentation

- **readme**: link the project site near the top
- **site**: fix install examples
- **cli**: replace latest image tags with :3 and :dev
- fix kubectl run attach race and pin image tags
- add CLAUDE.md for Claude Code
- **site**: make curl -w stand out in the features heading

<!-- also in this release: chore, ci -->

## v3.1.0 (2026-11-14)

### Features

- **site**: add project landing page and Pages deploy

## v3.0.1 (2026-11-14)

### Bug Fixes

- **check-endpoint**: fix probe bugs and correct reuse docs
- **exporter**: use /healthz for probes and point at real image

<!-- also in this release: build, ci -->

## v3.0.0 (2026-10-10)

### Breaking changes

- **exit codes**: a request that gets no HTTP response (DNS, connect, TLS,
  timeout) now exits `3` when no assertion is set. It used to exit `0`, so
  `check-endpoint URL && deploy` carried on against a dead endpoint.
- **exporter**: `check_endpoint_requests_total` / `check_endpoint_failures_total`
  are now real counters (cumulative since start). As per-scrape gauges they
  broke Prometheus naming rules and `promtool check metrics` rejected the
  output. The per-scrape values are `check_endpoint_scrape_probes` and
  `check_endpoint_scrape_probe_failures`.

### Bug Fixes

- **failure placement**: with newer libcurl (seen on 8.22), a refused
  connection or failed TLS handshake printed invented `<1ms` PRE-TRANSFER and
  1ST_BYTE times and put `<CONN-FAIL>` / `<TLS-FAIL>` under BODY_DL instead of
  TCP_CONNECT / TLS_HANDSHAKE. libcurl fills those timers in when a transfer
  ends, even a failed one; phases now only count once the phases before them
  really completed. The same fix applies to the timings in `--capture` files.
- **column overflow**: `<CONN-FAIL>`, `<RECV-FAIL>`, `<SEND-FAIL>`,
  `<AUTH-FAIL>` and `<DNS-FAIL>` were wider than the columns they land in and
  shifted the rest of the row. Marker columns are now sized from the marker
  table.
- **piped output**: an ANSI reset code was written at the end of every row and
  in the bytes column even when stdout was not a terminal.
- **exporter**: `check_endpoint_up` was `1` when any probe in the scrape
  succeeded, contradicting its help text; it now reflects the most recent
  probe.
- **exporter**: p90/p95/p99 were published from as few as 2 samples, where
  they are just the max. Each percentile now needs enough samples (p90: 10,
  p95: 20, p99: 100), matching `--stats`.

### Features

- `--no-color`, and the `NO_COLOR` environment variable is honoured
- exporter: `check_endpoint_last_error{reason="..."}` and
  `check_endpoint_total_seconds_samples`
- test suite (`tests/test_check_endpoint.py`, 23 tests, all against local
  servers)

## v2.10.0 (2026-09-03)

### Features

- **check-endpoint.py **: add streaming gap... (AH-2026090361314)

### Documentation

- **README**: update readme (AH-2026081480030)

<!-- also in this release: style -->

## v2.9.0 (2026-08-13)

### Features

- **check-endpoint.py**: add support for body capture (AH-202608128171)

### Bug Fixes

- **check-endpoint.py **: fix UP031 (AH-2026081213840)
- **release**: fix release workflow (AH-2026081216284)

### Documentation

- **cli/dockerfile**: update EXTRA_PACKAGES comment (AH-2026081169578)

<!-- also in this release: chore -->

## v2.7.2 (2026-08-11)

### Bug Fixes

- **$0 filename**: fix $0 filename in Dockerfile (AH-2026081034454)

<!-- also in this release: chore -->

## v2.7.1 (2026-08-10)

### Bug Fixes

- **release**: ensure image have semantic ver tag (AH-2026081080303)
- **release**: noop retrigger (AH-2026081091253)

<!-- also in this release: revert -->

## v2.7.0 (2026-08-10)

### Features

- **Dockerfile**: pip only need tmp, rm it (AH-2026081069166)

## v2.6.0 (2026-08-10)

### Features

- **check-endpoint-cli**: add check-endpoint-cli... (AH-2026081021585)
- **release.py **: add contrib cli to release (AH-2026081047341)

### Bug Fixes

- **image & contrib-checks**: pin actions and... (AH-2026081031648)
- **debug-pod **: add security context (AH-2026081039924)

### Documentation

- **README**: update readme with check-endpoint-cli... (AH-2026081054969)

## v2.5.1 (2026-08-07)

### Bug Fixes

- **check-endpoint.py **: chmod +x (AH-2026080799342)

## v2.5.0 (2026-08-07)

### Features

- **check-endpoint.py **: add insecure tls support (AH-2026080797082)

### Documentation

- **README.md**: update install/platform notes (AH-2026080683293)

<!-- also in this release: chore, ci -->

## v2.4.0 (2026-08-02)

### Features

- **cookies**: add cookie support (AH-2026080266299)

## v2.3.0 (2026-08-02)

### Features

- **sync**: ensure contrib is insync (AH-2026080129821)

### Bug Fixes

- **timeout**: fix timeout is being swallowed (AH-2026080128841)
- **release.py**: fix bug, and improve ver regex... (AH-2026080136108)

<!-- also in this release: chore -->

## v2.2.1 (2026-07-31)

### Bug Fixes

- **check-endpoint.py**: usage & utc (AH-2026073094305)

<!-- also in this release: chore -->

## v2.2.0 (2026-07-28)

### Features

- **contrib workflow**: add contrib checks workflow (AH-2026072726942)
- **contrib checks workflow**: aquasecurity/trivy-action@0.28.0 → @v0.36.0 (the old ref didn't exist) Added persist-credentials: false to all 6 checkouts (AH-2026072729950)

### Bug Fixes

- **version pinning**: commit hash pinning for actions, and version pinning for image (AH-2026072735164)

## v2.1.0 (2026-07-28)

### Features

- **readme**: update screenshots on readme (AH-2026072075080)
- **images**: add curl-timings.png (AH-2026072075773)
- **check-endpoint.py**: show addtitional headers (AH-2026072482228)
- **imports**: fix datetime import (AH-2026072597495)
- **return eval**: collapse short circuit eval (AH-2026072515102)
- **headers**: ensure "accept: */*" is sent by default & add curl, pycurl agent aliases (AH-2026072682263)
- **readme**: update readme, per column desc and ordering (AH-2026072690349)
- **readme**: small blurb about most common (AH-2026072691523)
- **workflow**: initial github workflow (aka learning) (AH-202607268842)
- **ruff applied**: ruff applied (AH-2026072616858)
- **sync-check**: ensure check-endpoint.py in contrib is same as the one in root of repo (AH-2026072619396)
- **pyproject**: update (AH-2026072625466)
- **ruff fmt**: ruff fmt changes (AH-2026072627502)
- **contrib**: update contrib copy of check-endpoint (AH-2026072627825)
- **workflows**: add python security workflow (AH-2026072785398)
- **workflow**: add zizmor cfg (AH-2026072789392)
- **workflows**: update sync-check for zizmor (AH-2026072793117)
- **workflows**: py-sec updates (AH-202607276265)
- **release workflow**: initial commit (AH-202607279473)
- **release workflow**: supress checkout (AH-2026072711621)
- **release workflow**: review workflow method (AH-2026072713800)

### Bug Fixes

- **ruff issues**: fixed ruff issues (AH-2026072632515)
