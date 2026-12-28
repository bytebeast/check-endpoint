"""Tests for check-endpoint. Run with:  python3 -m pytest -q tests

Needs pycurl (and openssl on PATH for the TLS test). Every network test talks
to a throwaway server on 127.0.0.1, so nothing leaves the machine.
"""

import argparse
import base64
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

import pycurl
import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-endpoint"
# No .py extension, so the loader has to be named explicitly; without it
# spec_from_file_location returns None.
_loader = importlib.machinery.SourceFileLoader("check_endpoint", str(SCRIPT))
_spec = importlib.util.spec_from_file_location("check_endpoint", SCRIPT, loader=_loader)
ce = importlib.util.module_from_spec(_spec)
sys.modules["check_endpoint"] = ce
_spec.loader.exec_module(ce)

COLS = [f[1] for f in ce.FIELDS]

# ----------------------------------------------------------- local servers


def _listener(handler):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", 0))
    s.listen(16)

    def loop():
        while True:
            try:
                conn, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=handler, args=(conn,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return s.getsockname()[1]


def _ok(conn):
    try:
        conn.recv(65536)
        conn.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
        )
    finally:
        conn.close()


def _silent(conn):
    time.sleep(30)


def _close_now(conn):
    conn.close()


def _stall_body(conn):
    conn.recv(65536)
    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nhello")
    time.sleep(30)


def _html_only(conn):
    # Mimics a WAF that answers 406 to clients that do not ask for HTML.
    try:
        req = conn.recv(65536).lower()
        status = b"200 OK" if b"\r\naccept: text/html" in req else b"406 No"
        conn.sendall(
            b"HTTP/1.1 "
            + status
            + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        )
    finally:
        conn.close()


def _read_head(conn):
    """Read up to the blank line; return (headers lowercased, Content-Length)."""
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += conn.recv(65536)
    head, rest = buf.split(b"\r\n\r\n", 1)
    head = head.lower()
    length = 0
    for line in head.split(b"\r\n"):
        if line.startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1])
    return head, length, rest


def _continue_then_slow(conn):
    # Honours Expect: 100-continue, reads the whole body, then takes 300ms.
    try:
        head, length, got = _read_head(conn)
        if b"\r\nexpect: 100-continue" in head:
            conn.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
        got = len(got)
        while got < length:
            got += len(conn.recv(1 << 20))
        time.sleep(0.3)
        conn.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
        )
    finally:
        conn.close()


def _reject_early(conn):
    # Answers 413 off the headers alone, the way a proxy enforcing a body
    # limit does, so the body is never sent.
    try:
        _read_head(conn)
        conn.sendall(
            b"HTTP/1.1 413 Too Large\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        )
    finally:
        conn.close()


def _stall_upload(conn):
    # Takes the headers, never reads the body: the upload stalls once the
    # socket buffers fill.
    _read_head(conn)
    time.sleep(30)


def _sse(frames_per_write):
    # Chunked text/event-stream with a pause between writes, so each write
    # reaches libcurl as its own chunk. A write with several frames is what a
    # batching proxy looks like.
    def handler(conn):
        try:
            conn.recv(65536)
            conn.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
            )
            for n in frames_per_write:
                data = b"data: x\n\n" * n
                conn.sendall(b"%x\r\n%s\r\n" % (len(data), data))
                time.sleep(0.05)
            conn.sendall(b"0\r\n\r\n")
        finally:
            conn.close()

    return handler


def _cdn():
    # Constant server, a two-hop x-served-by chain whose edge alternates per
    # request, and a request id that is new every time.
    seq = iter(range(1 << 30))

    def handler(conn):
        n = next(seq)
        try:
            conn.recv(65536)
            conn.sendall(
                b"HTTP/1.1 200 OK\r\nServer: ce-test\r\n"
                b"X-Served-By: cache-origin, cache-edge-%d\r\n"
                b"X-Cache: MISS, HIT\r\nX-Request-Id: req-%d\r\n"
                b"Content-Length: 2\r\nConnection: close\r\n\r\nok" % (n % 2, n)
            )
        finally:
            conn.close()

    return handler


def _keepalive(answers=None):
    # Serves every request on one connection until the client hangs up.
    # answers caps how many get a response; the rest are read and left
    # waiting, so a run on the reused connection times out at 1ST_BYTE.
    def handler(conn):
        served = 0
        try:
            while conn.recv(65536):
                if answers is not None and served >= answers:
                    time.sleep(30)
                    return
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
                served += 1
        except OSError:
            pass
        finally:
            conn.close()

    return handler


def _alt_svc(conn):
    try:
        conn.recv(65536)
        conn.sendall(
            b'HTTP/1.1 200 OK\r\nAlt-Svc: h3=":443"; ma=86400\r\n'
            b"Content-Length: 2\r\nConnection: close\r\n\r\nok"
        )
    finally:
        conn.close()


def _cookies(conn):
    # Sets a session cookie and a one-hour cookie, then answers 204 once the
    # session cookie comes back, so a second run shows whether it was sent.
    try:
        req = conn.recv(65536).lower()
        if b"\r\ncookie:" in req and b"sid=abc" in req:
            status, extra = b"204 No Content", b""
        else:
            status = b"200 OK"
            extra = (
                b"Set-Cookie: sid=abc; Path=/; HttpOnly\r\n"
                b"Set-Cookie: pref=dark; Path=/; Max-Age=3600\r\n"
            )
        conn.sendall(
            b"HTTP/1.1 "
            + status
            + b"\r\n"
            + extra
            + b"Content-Length: 0\r\nConnection: close\r\n\r\n"
        )
    finally:
        conn.close()


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="session")
def servers(tmp_path_factory):
    d = tmp_path_factory.mktemp("tls")
    key, crt = d / "k.pem", d / "c.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(crt),
            "-days",
            "2",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        capture_output=True,
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(crt), str(key))

    def tls(conn):
        try:
            _ok(ctx.wrap_socket(conn, server_side=True))
        except Exception:
            pass

    def tls_alt_svc(conn):
        try:
            _alt_svc(ctx.wrap_socket(conn, server_side=True))
        except Exception:
            pass

    def tls_keepalive(conn):
        try:
            _keepalive()(ctx.wrap_socket(conn, server_side=True))
        except Exception:
            pass

    return {
        "ok": f"http://127.0.0.1:{_listener(_ok)}/",
        "refused": f"http://127.0.0.1:{_free_port()}/",
        "silent": f"http://127.0.0.1:{_listener(_silent)}/",
        "closed": f"http://127.0.0.1:{_listener(_close_now)}/",
        "stall": f"http://127.0.0.1:{_listener(_stall_body)}/",
        "html_only": f"http://127.0.0.1:{_listener(_html_only)}/",
        "continue_slow": f"http://127.0.0.1:{_listener(_continue_then_slow)}/",
        "reject_early": f"http://127.0.0.1:{_listener(_reject_early)}/",
        "stall_upload": f"http://127.0.0.1:{_listener(_stall_upload)}/",
        "tls_bad_cert": f"https://127.0.0.1:{_listener(tls)}/",
        "sse": f"http://127.0.0.1:{_listener(_sse([1, 1, 1, 1]))}/",
        "sse_batched": f"http://127.0.0.1:{_listener(_sse([1, 2, 1]))}/",
        "cdn": f"http://127.0.0.1:{_listener(_cdn())}/",
        "cookies": f"http://127.0.0.1:{_listener(_cookies)}/",
        "keepalive": f"http://127.0.0.1:{_listener(_keepalive())}/",
        "keepalive_then_silent": f"http://127.0.0.1:{_listener(_keepalive(1))}/",
        "tls_keepalive": f"https://127.0.0.1:{_listener(tls_keepalive)}/",
        "alt_svc": f"http://127.0.0.1:{_listener(_alt_svc)}/",
        "tls_alt_svc": f"https://127.0.0.1:{_listener(tls_alt_svc)}/",
    }


def run_cli(*args, env=None):
    e = dict(os.environ)
    e.pop("NO_COLOR", None)
    e.update(env or {})
    return subprocess.run(
        [sys.executable, str(SCRIPT), "-t", "2", *args],
        capture_output=True,
        text=True,
        timeout=60,
        env=e,
    )


def row_cells(stdout, cols=COLS, run=1):
    """{column: cell text} for one data row, split at header offsets."""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    header = next(ln for ln in lines if ln.startswith("#"))
    row = next(ln for ln in lines if ln.startswith(f"{run} "))
    starts = [header.index(c) for c in cols]
    cells = {}
    for i, c in enumerate(cols):
        end = starts[i + 1] if i + 1 < len(cols) else len(row)
        cells[c] = row[starts[i] : end]
    return cells


def filled(cells):
    return {
        k: v.strip()
        for k, v in cells.items()
        if k not in ("#", "IP_ADDRESS") and v.strip() not in ("", "-", "n/a")
    }


# --------------------------------------------- failure placement (the bug)

EXPECTED = {
    # scenario: (column the marker must be in, marker, columns that must be empty)
    "refused": ("TCP_CONNECT", "<CONN-FAIL>", ["PRE-TRANSFER", "1ST_BYTE"]),
    "tls_bad_cert": ("TLS_HANDSHAKE", "<TLS-FAIL>", ["PRE-TRANSFER", "1ST_BYTE"]),
    "closed": ("1ST_BYTE", "<RECV-FAIL>", ["BODY_DL"]),
    "silent": ("1ST_BYTE", "<TO>", ["BODY_DL"]),
    "stall": ("BODY_DL", "<TO>", []),
}


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_failure_marker_lands_on_failed_phase(servers, scenario):
    column, marker, must_be_empty = EXPECTED[scenario]
    r = run_cli(servers[scenario])
    cells = row_cells(r.stdout)
    assert cells[column].strip() == marker, filled(cells)
    assert cells["IP_ADDRESS"].strip() == "127.0.0.1", cells
    for col in must_be_empty:
        assert cells[col].strip() in ("", "-", "n/a"), (col, filled(cells))
    # every cell keeps at least one trailing space: nothing overflows
    for col, text in cells.items():
        if col != COLS[-1]:
            assert text.endswith(" "), (col, text)


@pytest.mark.parametrize(
    "scenario,reason",
    [
        # libcurl 8.24 says "127.0.0.1:PORT", older ones "127.0.0.1 port PORT".
        ("refused", "Failed to connect to 127.0.0.1"),
        ("silent", "timed out"),
    ],
)
def test_failure_block_names_libcurl_reason(servers, scenario, reason):
    r = run_cli("-c", "2", servers[scenario], env={"NO_COLOR": "1"})
    block = r.stdout.split("\nFAILURE\n", 1)
    assert len(block) == 2, r.stdout
    lines = [ln for ln in block[1].splitlines() if ln.strip()]
    # Both runs fail the same way, so one line, not one per run.
    assert len(lines) == 1, lines
    assert reason in lines[0], lines
    assert lines[0].endswith("(runs 1, 2)"), lines


@pytest.mark.parametrize("scenario", ["ok", "tls_bad_cert"])
def test_no_failure_block(servers, scenario):
    # tls_bad_cert has its own TLS FAILURE block; printing it twice is noise.
    out = run_cli(servers[scenario], env={"NO_COLOR": "1"}).stdout
    assert "\nFAILURE\n" not in out, out


def test_failure_reasons_grouped_and_skip_tls(capsys, monkeypatch):
    monkeypatch.setattr(ce, "USE_COLOR", False)
    ok = {"run": 1, "failed": False, "errno": None, "errmsg": None}
    tls = {"run": 2, "failed": True, "errno": 60, "errmsg": "cert expired"}
    refused = {"run": 3, "failed": True, "errno": 7, "errmsg": "refused"}
    timeout = {"run": 4, "failed": True, "errno": 28, "errmsg": "timed out"}
    nomsg = {"run": 5, "failed": True, "errno": 7, "errmsg": None}
    # libcurl's elapsed time differs by a millisecond run to run; it must not
    # split one cause into a line per run.
    slow = {"run": 7, "failed": True, "errno": 28}
    slow1 = dict(slow, errmsg="Operation timed out after 2001 milliseconds with 0 B")
    slow2 = dict(slow1, run=8, errmsg=slow1["errmsg"].replace("2001", "2000"))
    conn = {"run": 9, "failed": True, "errno": 7}
    conn1 = dict(conn, errmsg="Failed to connect to h:443 after 385 ms: Could not")
    results = [ok, tls, refused, timeout, dict(refused, run=6), nomsg, slow1, slow2]
    ce.print_failure_reasons([*results, conn1])
    assert capsys.readouterr().out.splitlines() == [
        "",
        "FAILURE",
        "  refused  (runs 3, 6)",
        "  timed out  (run 4)",
        "  libcurl errno 7  (run 5)",
        "  Operation timed out after 2000-2001 milliseconds with 0 B  (runs 7, 8)",
        "  Failed to connect to h:443 after 385 ms: Could not  (run 9)",
    ]
    ce.print_failure_reasons([ok, tls])
    assert capsys.readouterr().out == ""


def test_success_row(servers):
    cells = filled(row_cells(run_cli(servers["ok"]).stdout))
    assert cells["HTTP_CODE"] == "200"
    assert "TLS_HANDSHAKE" not in cells  # plain http: n/a


def test_tls_info_shows_negotiated_parameters(servers):
    r = run_cli("-k", "--tls-info", servers["tls_bad_cert"], env={"NO_COLOR": "1"})
    tls = next((ln for ln in r.stdout.splitlines() if ln.startswith("  tls:")), "")
    # PyPI's Windows wheel runs Schannel, which does not log the parameters.
    expected = "not reported" if sys.platform == "win32" else "TLSv1."
    assert expected in tls, r.stdout


def _curves_supported():
    try:
        pycurl.Curl().setopt(pycurl.SSL_EC_CURVES, "X25519")
    except pycurl.error:
        return False
    return True


# Schannel (PyPI's Windows wheel) refuses SSL_EC_CURVES outright.
@pytest.mark.skipif(not _curves_supported(), reason="TLS backend cannot pick groups")
def test_curves_reaches_handshake(servers):
    ok = run_cli("-k", "--curves", "X25519", servers["tls_bad_cert"])
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert filled(row_cells(ok.stdout))["HTTP_CODE"] == "200"
    # A group no backend knows only fails once libcurl tries to use it, so a
    # failed run proves the list was handed to the handshake, not dropped.
    bad = run_cli("-k", "--curves", "no-such-group", servers["tls_bad_cert"])
    assert bad.returncode == 3, bad.stdout + bad.stderr
    assert "FAILURE\n" in bad.stdout, bad.stdout


@pytest.mark.parametrize(
    "negotiated,captured,expected",
    [
        ("TLSv1.3 / X", True, "  tls:      TLSv1.3 / X"),
        (None, True, "  tls:      (not reported by this libcurl's TLS backend)"),
        (None, False, None),  # handshake-failure diagnosis: nothing captured
    ],
)
def test_tls_info_tls_line(negotiated, captured, expected, capsys):
    ce.print_tls_info({"subject": "CN=x", "negotiated": negotiated}, captured)
    tls = [ln for ln in capsys.readouterr().out.splitlines() if "tls:" in ln]
    assert tls == ([expected] if expected else [])


# ------------------------------------------------------------- alt-svc hint


def test_alt_svc_h3_hint_when_https_ran_without_http3(servers):
    r = run_cli("-k", servers["tls_alt_svc"])
    assert r.returncode == 0, r.stderr
    assert 'advertises HTTP/3 (alt-svc: h3=":443"; ma=86400)' in r.stderr
    assert "--http3-only" in r.stderr
    # A blank line sets it off from what came before (here, the -k warning);
    # stderr is a pipe, so plain.
    assert "\n\nnote: " in r.stderr, r.stderr
    assert "\033[" not in r.stderr


class _TtyStderr(io.StringIO):
    def isatty(self):
        return True


@pytest.mark.parametrize("stderr_tty", [True, False])
def test_alt_svc_note_colour_follows_stderr_tty(monkeypatch, stderr_tty):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    monkeypatch.setattr(ce.sys, "stderr", _TtyStderr() if stderr_tty else io.StringIO())
    monkeypatch.setattr(ce, "_HAS_HTTP3", True)
    note = ce._alt_svc_note('h3=":443"')
    plain = re.sub(r"\033\[[0-9;]*m", "", note)
    assert plain == 'note: the server advertises HTTP/3 (alt-svc: h3=":443"); ' + (
        "add --http3-only to measure it\n"
    )
    if stderr_tty:
        assert ce._TEAL + "--http3-only" in note
        assert note.endswith(ce.RESET + "\n")
    else:
        # stdout on a terminal but stderr to a file (2>log): no escape codes
        assert note == plain


@pytest.mark.parametrize(
    "has_http3,expected",
    [
        (True, "add --http3-only to measure it"),
        (False, "this libcurl has no HTTP/3, so --http3-only cannot measure it here"),
    ],
)
def test_alt_svc_note_only_suggests_http3_only_when_it_can_work(
    monkeypatch, has_http3, expected
):
    monkeypatch.setattr(ce, "_HAS_HTTP3", has_http3)
    note = ce._alt_svc_note('h3=":443"')
    assert note.startswith('note: the server advertises HTTP/3 (alt-svc: h3=":443"); ')
    assert note.endswith(expected + "\n")


@pytest.mark.parametrize("scenario", ["alt_svc", "ok"])
def test_no_alt_svc_hint_on_plain_http_or_without_the_header(servers, scenario):
    assert "advertises HTTP/3" not in run_cli(servers[scenario]).stderr


# --------------------------------------------------------- connection reuse


def test_reuse_skips_the_handshake_phases_after_the_first_run(servers):
    r = run_cli("--reuse", "-c", "3", servers["keepalive"], env={"NO_COLOR": "1"})
    assert r.returncode == 0, r.stderr
    first = filled(row_cells(r.stdout, run=1))
    assert "DNS" in first and "TCP_CONNECT" in first, first
    for run in (2, 3):
        cells = {k: v.strip() for k, v in row_cells(r.stdout, run=run).items()}
        # No socket opened on a pooled connection, so no callback address.
        assert cells["IP_ADDRESS"] == "127.0.0.1", cells
        assert cells["DNS"] == "reused", cells
        assert cells["TCP_CONNECT"] == "reused", cells
        assert cells["TLS_HANDSHAKE"] == "n/a", cells  # plain http
        assert cells["1ST_BYTE"] not in ("", "-", "reused"), cells
        assert cells["HTTP_CODE"] == "200", cells


def test_reuse_over_tls_skips_the_handshake_and_keeps_the_certificate(servers):
    r = run_cli(
        "-k",
        "--reuse",
        "--tls-info",
        "-c",
        "2",
        servers["tls_keepalive"],
        env={"NO_COLOR": "1"},
    )
    assert r.returncode == 0, r.stderr
    assert "TLS_HANDSHAKE" in filled(row_cells(r.stdout, run=1))
    assert row_cells(r.stdout, run=2)["TLS_HANDSHAKE"].strip() == "reused"
    assert "subject:" in r.stdout


def test_reuse_failure_on_a_reused_connection_lands_on_first_byte(servers):
    r = run_cli(
        "--reuse", "-c", "2", servers["keepalive_then_silent"], env={"NO_COLOR": "1"}
    )
    assert r.returncode == 3, r.stderr
    cells = {k: v.strip() for k, v in row_cells(r.stdout, run=2).items()}
    assert cells["DNS"] == "reused", cells
    assert cells["1ST_BYTE"] == "<TO>", cells


def test_without_reuse_every_run_opens_its_own_connection(servers):
    r = run_cli("-c", "2", servers["keepalive"], env={"NO_COLOR": "1"})
    assert "reused" not in r.stdout
    assert "TCP_CONNECT" in filled(row_cells(r.stdout, run=2))


def test_reuse_stats_split_new_and_reused_connections(servers):
    r = run_cli(
        "--reuse", "--stats", "-c", "3", servers["keepalive"], env={"NO_COLOR": "1"}
    )
    out = r.stdout
    new = out.index("new connection, 1 run")
    warm = out.index("reused connection, 2 runs")
    assert new < warm
    assert "TCP_CONNECT" in out[new:warm]
    assert "TCP_CONNECT" not in out[warm:]
    assert "1ST_BYTE" in out[warm:]


def test_stats_without_reuse_have_no_connection_groups(servers):
    out = run_cli("--stats", "-c", "2", servers["keepalive"]).stdout
    assert "new connection" not in out and "reused connection" not in out


def test_marker_columns_fit_every_marker():
    longest = max(len(m) for m in ce.ERROR_MARKERS.values())
    for key, _label, width in (*ce.FIELDS, ce.UPLOAD_FIELD):
        if key in (*ce.LIVE_FIELD_KEYS, "upload", "redirect", "download"):
            assert width > longest, key


def test_phase_deltas_ignore_timers_set_by_a_failed_transfer():
    c = pycurl.Curl()
    c.setopt(c.URL, f"http://127.0.0.1:{_free_port()}/")
    c.setopt(c.WRITEDATA, io.BytesIO())
    with pytest.raises(pycurl.error):
        c.perform()
    phases = ce.compute_phase_deltas(c)
    assert phases["tcp"] is None
    assert phases["pretransfer"] is None
    assert phases["ttfb"] is None
    assert phases["download"] is None


# ------------------------------------------------------------------- http/3


class _FakeCurl:
    """Just enough of a pycurl handle for compute_phase_deltas."""

    def __init__(self, **timers_ms):
        names = {
            "dns": pycurl.NAMELOOKUP_TIME,
            "connect": pycurl.CONNECT_TIME,
            "appconnect": pycurl.APPCONNECT_TIME,
            "pretransfer": pycurl.PRETRANSFER_TIME,
            "starttransfer": pycurl.STARTTRANSFER_TIME,
            "total": pycurl.TOTAL_TIME,
        }
        self.info = {opt: timers_ms.get(name, 0) / 1000 for name, opt in names.items()}
        self.info[pycurl.EFFECTIVE_URL] = "https://example.test/"

    def getinfo(self, opt):
        return self.info[opt]


# Timers libcurl 8.24 / ngtcp2 reported for an h3-only request to Cloudflare.
H3_OK = dict(
    dns=42.5, connect=64.4, appconnect=72.1, pretransfer=72.3, starttransfer=104.6
)


def test_quic_phase_deltas_put_the_whole_handshake_in_tls():
    phases = ce.compute_phase_deltas(_FakeCurl(**H3_OK, total=110), quic=True)
    assert phases["tcp"] is None
    assert phases["tls"] == pytest.approx(0.0296)
    assert phases["pretransfer"] == pytest.approx(0.0002)
    assert phases["ttfb"] == pytest.approx(0.0323)


def test_tcp_phase_deltas_unchanged_without_quic():
    phases = ce.compute_phase_deltas(_FakeCurl(**H3_OK, total=110))
    assert phases["tcp"] == pytest.approx(0.0219)
    assert phases["tls"] == pytest.approx(0.0077)


def test_quic_phase_deltas_on_a_server_without_http3():
    # What GitHub (no h3) gave: DNS, then a timeout with no handshake.
    phases = ce.compute_phase_deltas(_FakeCurl(dns=22.1, total=10000), quic=True)
    assert phases["dns"] == pytest.approx(0.0221)
    assert all(phases[k] is None for k in ("tcp", "tls", "pretransfer", "ttfb"))


def test_quic_connect_error_has_its_own_marker():
    assert ce.marker_for_errno(96) == "<QUIC-FAIL>"


@pytest.mark.parametrize(
    "args,stderr",
    [
        (["--http3-only", "http://example.test/"], "needs an https:// URL"),
        (["--http3-only", "--http2", "https://example.test/"], "not allowed with"),
    ],
)
def test_http3_only_bad_arguments(args, stderr):
    r = run_cli(*args)
    assert r.returncode == 2
    assert stderr in r.stderr


def test_help_survives_a_non_utf8_pipe():
    # Windows pipes default to the ANSI code page, cp1252 on Western
    # locales, so a character outside it crashes `--help > file` there.
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        timeout=60,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")


def test_http3_only_refused_without_libcurl_support():
    code = (
        "import importlib.machinery, importlib.util, sys\n"
        "loader = importlib.machinery.SourceFileLoader('ce', sys.argv[1])\n"
        "spec = importlib.util.spec_from_file_location('ce', sys.argv[1], loader=loader)\n"
        "ce = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(ce)\n"
        "ce._HAS_HTTP3 = False\n"
        "sys.argv = ['check-endpoint', '--http3-only', 'https://example.test/']\n"
        "ce.main()\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 2
    assert "not built with HTTP/3" in r.stderr


def test_curves_refused_without_backend_support():
    code = (
        "import importlib.machinery, importlib.util, sys\n"
        "loader = importlib.machinery.SourceFileLoader('ce', sys.argv[1])\n"
        "spec = importlib.util.spec_from_file_location('ce', sys.argv[1], loader=loader)\n"
        "ce = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(ce)\n"
        "class Schannel:\n"
        "    def setopt(self, opt, value):\n"
        "        raise ce.pycurl.error(4, 'not built-in')\n"
        "ce.pycurl.Curl = Schannel\n"
        "sys.argv = ['check-endpoint', '--curves', 'X25519', 'https://example.test/']\n"
        "ce.main()\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 2, r.stderr
    assert "--curves" in r.stderr and "Traceback" not in r.stderr, r.stderr


@pytest.mark.skipif(not ce._HAS_HTTP3, reason="libcurl built without HTTP/3")
def test_http3_only_failure_lands_in_tls_with_tcp_na():
    # Nothing answers QUIC on this port, so the handshake never completes.
    # There is no TCP phase to blame, so the marker belongs in TLS_HANDSHAKE.
    r = run_cli("--http3-only", f"https://127.0.0.1:{_free_port()}/")
    cells = row_cells(r.stdout)
    assert r.returncode == 3
    assert cells["TCP_CONNECT"].strip() == "n/a", filled(cells)
    assert cells["TLS_HANDSHAKE"].strip().startswith("<"), filled(cells)


# ----------------------------------------------------------- upload column

UPLOAD_COLS = [
    *COLS[: COLS.index("1ST_BYTE")],
    "UPLOAD",
    *COLS[COLS.index("1ST_BYTE") :],
]
needs_upload = pytest.mark.skipif(not ce.UPLOAD_SUPPORTED, reason="libcurl < 8.10")


def _secs(cell):
    if cell == "<1ms":
        return 0.0
    if cell.endswith("ms"):
        return float(cell[:-2]) / 1000
    return float(cell[:-1])


@pytest.fixture(scope="module")
def big_body(tmp_path_factory):
    # Big enough for curl to send Expect: 100-continue and to overrun every
    # loopback socket buffer, so a server that stops reading stalls the upload.
    path = tmp_path_factory.mktemp("body") / "big"
    path.write_bytes(b"x" * (32 << 20))
    return f"@{path}"


def test_get_has_no_upload_column(servers):
    assert "UPLOAD" not in run_cli(servers["ok"]).stdout


@needs_upload
def test_post_fills_upload_and_first_byte(servers):
    cells = filled(row_cells(run_cli("-d", "x=1", servers["ok"]).stdout, UPLOAD_COLS))
    assert {"UPLOAD", "1ST_BYTE", "BODY_DL"} <= cells.keys()
    assert cells["HTTP_CODE"] == "200"


@needs_upload
def test_100_continue_puts_server_time_in_body_dl(servers, big_body):
    # libcurl stamps STARTTRANSFER on the 100 Continue, before the upload ends.
    r = run_cli("-d", big_body, servers["continue_slow"])
    cells = filled(row_cells(r.stdout, UPLOAD_COLS))
    assert cells["HTTP_CODE"] == "200"
    assert cells["1ST_BYTE"] == "<1ms"
    assert _secs(cells["BODY_DL"]) >= 0.3


@needs_upload
def test_expect_disabled_puts_server_time_in_first_byte(servers, big_body):
    r = run_cli("-d", big_body, "-H", "Expect:", servers["continue_slow"])
    cells = filled(row_cells(r.stdout, UPLOAD_COLS))
    assert cells["HTTP_CODE"] == "200"
    assert _secs(cells["1ST_BYTE"]) >= 0.3


@needs_upload
def test_early_reject_leaves_upload_empty(servers, big_body):
    r = run_cli("-d", big_body, servers["reject_early"])
    cells = {k: v.strip() for k, v in row_cells(r.stdout, UPLOAD_COLS).items()}
    assert cells["HTTP_CODE"] == "413"
    assert cells["UPLOAD"] == "-"
    assert cells["1ST_BYTE"] not in ("", "-")


@needs_upload
def test_timeout_mid_upload_lands_on_upload(servers, big_body):
    r = run_cli("-d", big_body, servers["stall_upload"])
    cells = row_cells(r.stdout, UPLOAD_COLS)
    assert cells["UPLOAD"].strip() == "<TO>", filled(cells)
    for col in ("1ST_BYTE", "BODY_DL"):
        assert cells[col].strip() in ("", "-"), (col, filled(cells))


# ------------------------------------------------------------- exit codes


def test_exit_0_when_all_good(servers):
    assert run_cli(servers["ok"]).returncode == 0


def test_exit_3_when_a_request_fails_without_assertions(servers):
    assert run_cli(servers["refused"]).returncode == 3


def test_exit_1_when_an_assertion_breaches(servers):
    assert run_cli(servers["ok"], "--assert-status", "404").returncode == 1
    assert run_cli(servers["refused"], "--assert-status", "200").returncode == 1


@pytest.mark.parametrize(
    "args",
    [
        ["-k", "--cacert", "x.pem"],
        ["--reuse", "--force-dns"],
        ["--cacert", "does-not-exist.pem"],
        ["-c", "0"],
        ["-t", "0"],
        ["-d", "@does-not-exist.json"],
        ["--max-total", "fast"],
        ["--expect-regex", "("],
        ["--capture-body-limit", "lots"],
        ["--capture-on", "all", "--prometheus"],
    ],
)
def test_exit_2_on_bad_arguments(args):
    # 1 means "an assertion breached"; CI must not confuse a typo with that.
    assert run_cli(*args, "http://127.0.0.1:9/").returncode == 2


def test_exit_2_when_capture_dir_cannot_be_created(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    r = run_cli(
        "--capture-on",
        "all",
        "--capture-dir",
        str(blocker / "sub"),
        "http://127.0.0.1:9/",
    )
    assert r.returncode == 2
    assert "cannot create capture directory" in r.stderr


# ------------------------------------------------------------- assertions


def _ok_res(**phases):
    return {"failed": False, "code": 200, "phases": phases, "body": b"hello world"}


def _cfg(status=None, thresholds=None, expect_body=None, expect_regex=None):
    return {
        "status": status,
        "thresholds": thresholds or {},
        "expect_body": expect_body,
        "expect_regex": expect_regex,
    }


@pytest.mark.parametrize(
    "res,cfg,expected",
    [
        (_ok_res(total=0.2), _cfg(thresholds={"total": 0.5}), []),
        (_ok_res(total=0.6), _cfg(thresholds={"total": 0.5}), ["total"]),
        # No TLS phase on plain http: a --max-tls limit must not breach.
        (_ok_res(tls=None), _cfg(thresholds={"tls": 0.1}), []),
        (_ok_res(), _cfg(expect_body="world"), []),
        (_ok_res(), _cfg(expect_body="nope"), ["body missing"]),
        (_ok_res(), _cfg(expect_regex=re.compile(r"h.llo")), []),
        (_ok_res(), _cfg(expect_regex=re.compile(r"^world")), ["did not match"]),
        (
            _ok_res(total=0.6),
            _cfg(status=404, thresholds={"total": 0.5}, expect_body="nope"),
            ["status", "total", "body missing"],
        ),
    ],
)
def test_evaluate_assertions(res, cfg, expected):
    fails = ce.evaluate_assertions(res, cfg)
    assert len(fails) == len(expected), fails
    for fail, needle in zip(fails, expected):
        assert needle in fail


# ---------------------------------------------------------- request headers


def _field(headers, name):
    return [h for h in headers if ce.header_field_name(h) == name]


@pytest.mark.parametrize(
    "alias", ["chrome", "firefox", "edge", "safari", "curl-browser"]
)
def test_browser_aliases_add_accept_and_language(alias):
    headers = ce.build_request_headers([], ce.ALIAS_HEADERS[alias])
    assert _field(headers, "accept")[0].startswith("Accept: text/html")
    assert len(_field(headers, "accept-language")) == 1


def test_explicit_header_beats_alias_default():
    headers = ce.build_request_headers(
        ["Accept: application/json"], ce.ALIAS_HEADERS["chrome"]
    )
    assert _field(headers, "accept") == ["Accept: application/json"]
    assert len(_field(headers, "accept-language")) == 1


@pytest.mark.parametrize("alias", ["curl", "pycurl", "googlebot"])
def test_non_browser_aliases_keep_curl_defaults(alias):
    headers = ce.build_request_headers([], ce.ALIAS_HEADERS.get(alias, ()))
    assert headers == ["Accept: */*"]


@pytest.mark.parametrize(
    "args,code",
    [
        ([], "406"),
        (["-a", "curl"], "406"),
        (["-a", "curl-browser"], "200"),
        (["-a", "chrome"], "200"),
        (["-a", "chrome", "-H", "Accept: application/json"], "406"),
    ],
)
def test_alias_headers_reach_the_server(servers, args, code):
    r = run_cli(servers["html_only"], *args)
    assert filled(row_cells(r.stdout))["HTTP_CODE"] == code, r.stdout + r.stderr


# ------------------------------------------------------------------ color


def test_no_escape_codes_when_piped(servers):
    for s in ("ok", "refused"):
        r = run_cli(servers[s], "-c", "2", "--stats")
        assert "\x1b" not in r.stdout, s


def _tty_run(*args, env=None):
    """Run under a pseudo-terminal so stdout.isatty() is true."""
    import pty

    master, slave = pty.openpty()
    e = dict(os.environ)
    e.pop("NO_COLOR", None)
    e.update(env or {})
    p = subprocess.Popen(
        [sys.executable, str(SCRIPT), "-t", "2", *args],
        stdout=slave,
        stderr=slave,
        env=e,
    )
    os.close(slave)
    out = b""
    while True:
        try:
            chunk = os.read(master, 65536)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
    p.wait()
    os.close(master)
    return out.decode("utf-8", "replace")


@pytest.mark.skipif(sys.platform == "win32", reason="pty is POSIX-only")
def test_color_on_a_terminal_and_off_with_flag_or_env(servers):
    assert "\x1b[" in _tty_run(servers["ok"])
    assert "\x1b[" not in _tty_run(servers["ok"], "--no-color")
    assert "\x1b[" not in _tty_run(servers["ok"], env={"NO_COLOR": "1"})


def test_sub_millisecond_is_dim_not_error(monkeypatch):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    assert not ce._colorize_time("<1ms").startswith(ce.C_ERROR)
    assert not ce._colorize_time_padded("<1ms", "<1ms   ").startswith(ce.C_ERROR)
    assert ce._colorize_time("<TO>").startswith(ce.C_ERROR)


@pytest.mark.parametrize(
    "proto,color",
    [("h3", "C_H2"), ("h2", "C_H2"), ("h1", "C_H1"), ("h1.0", "C_H1")],
)
def test_proto_color_highlights_modern_protocols(monkeypatch, capsys, proto, color):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    ce._write_final_cell("proto", proto, 7, "")
    assert capsys.readouterr().out.startswith(getattr(ce, color) + proto)


def _visible(s):
    return re.sub(r"\x1b\[[0-9;]*m", "", s)


@pytest.mark.parametrize(
    "value", ["<1ms", "<TO>", "1m30s", "1.23s", "5ms", "50ms", "500ms", "xms", "-"]
)
def test_colorized_times_keep_their_visible_text(monkeypatch, value):
    # Columns are padded before colouring; any change to the visible text
    # would shift every cell after it.
    monkeypatch.setattr(ce, "USE_COLOR", True)
    padded = value.ljust(12)
    assert _visible(ce._colorize_time(value)) == value
    assert _visible(ce._colorize_time_padded(value, padded)) == padded


@pytest.mark.parametrize(
    "code,colour",
    [("200", "_GREEN"), ("301", "_MAUVE"), ("404", "_MAROON"), ("503", "_RED")],
)
def test_status_codes_are_coloured_by_class(monkeypatch, code, colour):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    assert ce._col(getattr(ce, colour)) in ce._colorize_code(code)


@pytest.mark.parametrize("value", ["099", "abc", ""])
def test_non_status_values_are_left_alone(monkeypatch, value):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    assert ce._colorize_code(value) == value


@pytest.mark.parametrize(
    "text,plain,coloured",
    [
        ("status 404 != 200", ["status", "!="], ["404", "200"]),
        ("total 1.2s > 500ms", ["total", ">"], ["1.2s", "500ms"]),
        ("request failed (<TO>)", ["request", "failed"], ["(<TO>)"]),
    ],
)
def test_assertion_reason_colours_only_the_values(monkeypatch, text, plain, coloured):
    monkeypatch.setattr(ce, "USE_COLOR", True)
    tokens = ce._colorize_reason(text).split(" ")
    assert [_visible(t) for t in tokens] == text.split(" ")
    for tok in tokens:
        assert (tok != _visible(tok)) == (_visible(tok) in coloured), tok
    assert set(plain) <= set(tokens)


# ---------------------------------------------------------------- capture


def test_capture_no_body_never_writes_the_body(tmp_path):
    # --expect-body buffers the body for the assertion; --capture-no-body must
    # still keep it out of the file.
    from datetime import datetime

    w = ce.CaptureWriter(
        "all",
        str(tmp_path),
        "http://x/",
        ["x"],
        datetime.now().astimezone(),
        want_body=False,
    )
    w.open()
    res = {
        "run": 1,
        "failed": False,
        "phases": {},
        "headers": {},
        "body": b"SECRET-BODY",
        "bytes": 11,
    }
    w.write_run(res)
    out = (Path(w.dir) / "1.out").read_bytes()
    assert b"SECRET-BODY" not in out
    assert b"[response-body] (not captured)" in out


def _json_capture(tmp_path, res, **kw):
    from datetime import datetime

    w = ce.CaptureWriter(
        "all",
        str(tmp_path),
        "http://x/",
        ["x"],
        datetime.now().astimezone(),
        fmt="json",
        **kw,
    )
    w.open()
    w.write_run({"run": 1, "failed": False, "phases": {}, "headers": {}, **res})
    assert not list(Path(w.dir).glob("*.out"))
    return json.loads((Path(w.dir) / "1.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "res,kw,expected",
    [
        ({"body": b'{"ok":true}', "bytes": 11}, {}, {"body": '{"ok":true}'}),
        (
            {"body": b"\x89PNG\xff\x00", "bytes": 6},
            {},
            {"body_base64": base64.b64encode(b"\x89PNG\xff\x00").decode()},
        ),
        (
            {"body": b"abcdef", "bytes": 6},
            {"body_limit": 4},
            {"body": "abcd", "body_truncated": True},
        ),
        ({"body": b"SECRET", "bytes": 6}, {"want_body": False}, {"body": None}),
        ({"body": b"", "bytes": 0}, {}, {"body": ""}),
    ],
)
def test_capture_json_body(tmp_path, res, kw, expected):
    data = _json_capture(tmp_path, res, **kw)
    assert {k: data[k] for k in expected} == expected
    assert ("body" in data) != ("body_base64" in data)
    assert data["body_truncated"] is expected.get("body_truncated", False)


def test_capture_json_run_fields(tmp_path):
    data = _json_capture(
        tmp_path,
        {
            "failed": True,
            "marker": "<TO>",
            "errno": 28,
            "phases": {"dns": 0.0012, "tcp": None},
            "headers": {"_status_line": "HTTP/1.1 200 OK", "Server": "x"},
            "_assert_fails": [],
        },
    )
    assert data["outcome"] == "REQUEST-FAILED"
    assert data["marker"] == "<TO>"
    assert data["curl_errno"] == 28
    assert data["timings"] == {"dns": 0.0012, "tcp": None}
    assert data["status_line"] == "HTTP/1.1 200 OK"
    assert data["response_headers"] == {"Server": "x"}
    assert data["assertion_failures"] == []
    assert data["tls_verified"] is True


def test_capture_format_json_cli(tmp_path):
    subprocess.run(
        [sys.executable, str(SCRIPT), "-t", "2", "--capture-on", "all"]
        + ["--capture-format", "json", "-H", "Authorization: Bearer hunter2"]
        + ["http://127.0.0.1:1/"],
        capture_output=True,
        timeout=60,
        cwd=tmp_path,
    )
    (session,) = (tmp_path / "ce-capture").iterdir()
    assert sorted(p.name for p in session.iterdir()) == [
        "1.json",
        "command-statement.json",
    ]
    stmt = json.loads((session / "command-statement.json").read_text())
    assert stmt["captured_runs"] == [1]
    assert stmt["capture_format"] == "json"
    assert "hunter2" not in stmt["command"]
    assert json.loads((session / "1.json").read_text())["outcome"] == "REQUEST-FAILED"


def test_capture_dir_defaults_to_ce_capture(tmp_path):
    # Port 1 is refused without binding anything, which is all capture needs.
    subprocess.run(
        [sys.executable, str(SCRIPT), "-t", "2", "--capture-on", "all"]
        + ["http://127.0.0.1:1/"],
        capture_output=True,
        timeout=60,
        cwd=tmp_path,
    )
    assert [p.name for p in tmp_path.iterdir()] == ["ce-capture"]
    (session,) = (tmp_path / "ce-capture").iterdir()
    assert (session / "command-statement.out").is_file()
    assert (session / "1.out").is_file()


@pytest.mark.parametrize(
    "mode,failed,asserted,expected",
    [
        ("never", True, True, False),
        ("all", False, False, True),
        ("error", True, False, True),
        ("error", False, True, False),
        ("assert", False, True, True),
        ("assert", True, False, False),
        ("failed", True, False, True),
        ("failed", False, True, True),
        ("failed", False, False, False),
    ],
)
def test_should_capture(mode, failed, asserted, expected):
    w = ce.CaptureWriter(mode, "unused", "http://x/", ["x"], None)
    res = {"failed": failed, "_assert_fails": ["x"] if asserted else []}
    assert w.should_capture(res) is expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("512", 512),
        ("100B", 100),
        ("256K", 256 * 1024),
        (" 1.5k ", 1536),
        ("2MB", 2 * 1024**2),
        ("1MiB", 1024**2),
        ("1G", 1024**3),
    ],
)
def test_parse_size(text, expected):
    assert ce.parse_size(text) == expected


@pytest.mark.parametrize("text", ["lots", "", "-1K"])
def test_parse_size_rejects(text):
    with pytest.raises(ValueError):
        ce.parse_size(text)


@pytest.mark.parametrize(
    "argv,expected",
    [
        ([], ""),
        (
            ["ce", "-H", "Authorization: Bearer x", "http://x/"],
            "ce -H 'Authorization: <redacted>' http://x/",
        ),
        (["ce", "-H", "Accept: a/b"], "ce -H 'Accept: a/b'"),
        (["ce", "--header=X-Api-Key: k"], "ce '--header=X-Api-Key: <redacted>'"),
        (["ce", "-HCookie: s=1"], "ce '-HCookie: <redacted>'"),
        (["ce", "-b", "s=1"], "ce -b '<redacted>'"),
        # A cookie file path is useful and holds no secret itself.
        (["ce", "-b", "jar.txt"], "ce -b jar.txt"),
        (["ce", "--cookie=s=1"], "ce '--cookie=<redacted>'"),
        (["ce", "-d", "token=s3cret"], "ce -d '<redacted>'"),
        (["ce", "--data", '{"pw":"x"}'], "ce --data '<redacted>'"),
        (["ce", "--data=a=1"], "ce '--data=<redacted>'"),
        (["ce", "-da=1"], "ce '-d<redacted>'"),
        # Like a cookie file: the path is useful, the secret is in the file.
        (["ce", "-d", "@body.json"], "ce -d @body.json"),
        (["ce", "--data=@body.json"], "ce --data=@body.json"),
        (
            ["ce", "https://user:p@ss@example.com/x?q=1"],
            "ce 'https://<redacted>@example.com/x?q=1'",
        ),
        (["ce", "http://tok@example.com"], "ce 'http://<redacted>@example.com'"),
        # An @ after the host is not userinfo.
        (
            ["ce", "https://example.com/u@x?to=http://a@b"],
            "ce 'https://example.com/u@x?to=http://a@b'",
        ),
    ],
)
def test_command_statement_redacts_secrets(argv, expected):
    assert ce.build_command_statement(argv) == expected


def test_command_statement_keeps_secrets_when_asked():
    argv = ["ce", "-H", "Authorization: Bearer x", "-b", "s=1"]
    assert ce.build_command_statement(argv, redact=False) == (
        "ce -H 'Authorization: Bearer x' -b s=1"
    )


# ------------------------------------------------------------- ip column


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://example.com", ("example.com", 443)),
        ("http://example.com:8080/x", ("example.com", 8080)),
        # curl accepts these and guesses http://; urlsplit alone sees no host.
        ("example.com", ("example.com", 80)),
        ("example.com:8443/x", ("example.com", 8443)),
        ("example.com/r?to=http://other", ("example.com", 80)),
        ("http://", (None, None)),
    ],
)
def test_url_host_port(url, expected):
    assert ce.url_host_port(url) == expected


def test_ip_is_the_address_curl_connected_to(servers):
    # The up-front lookup fails for this name, but curl still connects via
    # RESOLVE. The recorded IP must be the one curl used, not the guess.
    port = int(servers["ok"].rsplit(":", 1)[1].strip("/"))
    res = ce.run_once(
        1,
        f"http://ce-test.invalid:{port}/",
        2,
        resolve=[f"ce-test.invalid:{port}:127.0.0.1"],
        quiet=True,
    )
    assert not res["failed"]
    assert res["ip"] == "127.0.0.1"


def test_ip_comes_from_curl_without_a_lookup_of_its_own(servers, monkeypatch):
    # A lookup of our own ahead of curl's warmed the OS and upstream resolver
    # caches, so DNS timed a cache hit even on run 1. A refused port also
    # checks the IP is known before the connect succeeds, or without it.
    looked_up = []
    real = socket.getaddrinfo

    def spy(host, *args, **kwargs):
        looked_up.append(host)
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", spy)
    port = int(servers["refused"].rsplit(":", 1)[1].strip("/"))
    res = ce.run_once(1, f"http://localhost:{port}/", 2, quiet=True)
    assert res["failed"]
    assert res["ip"] == "127.0.0.1"
    assert looked_up == []


def test_dns_failure_leaves_ip_empty():
    r = run_cli("http://ce-test.invalid/", env={"NO_COLOR": "1"})
    cells = row_cells(r.stdout)
    assert cells["IP_ADDRESS"].strip() == "-", cells
    assert cells["DNS"].strip() == "<DNS-FAIL>", cells


def test_pin_ip_resolves_the_url_host_to_the_given_address():
    assert ce.build_pin_resolve("http://example.com:8080/x", "10.0.0.1", "4") == (
        ["example.com:8080:10.0.0.1"],
        "10.0.0.1",
        "example.com",
    )


@pytest.mark.parametrize(
    "url,pin,code",
    [
        ("http://", "10.0.0.1", 2),
        # Same exit as a <DNS-FAIL> row: the request could not happen.
        ("http://ce-test.invalid/", "auto", 3),
    ],
)
def test_pin_ip_exits_when_it_cannot_pin(url, pin, code):
    with pytest.raises(SystemExit) as exc:
        ce.build_pin_resolve(url, pin, "4")
    assert exc.value.code == code


def test_local_port_is_recorded_only_with_a_connection(servers):
    ok = ce.run_once(1, servers["ok"], 2, quiet=True)
    assert 0 < ok["local_port"] < 65536
    refused = ce.run_once(1, servers["refused"], 2, quiet=True)
    assert refused["local_port"] is None


# ----------------------------------------------------------- stream mode

STREAM_COLS = [*COLS, "CHUNKS", "AVG_GAP", "MAX_GAP"]


@pytest.mark.parametrize(
    "scenario,frames,batched",
    [("sse", [1, 1, 1, 1], False), ("sse_batched", [1, 2, 1], True)],
)
def test_stream_mode_times_chunks_and_events(servers, scenario, frames, batched):
    r = run_cli("-S", "--stats", "-c", "2", servers[scenario])
    assert r.returncode == 0, r.stdout + r.stderr
    cells = filled(row_cells(r.stdout, STREAM_COLS))
    assert cells["CHUNKS"] == str(len(frames))
    assert {"AVG_GAP", "MAX_GAP"} <= cells.keys()
    gaps = 2 * (len(frames) - 1)
    events = 2 * sum(frames)
    assert (
        f"({gaps} gaps from 2 streams, {len(frames)} chunks, {events} SSE events)"
        in r.stdout
    )
    assert "CHUNK_GAP" in r.stdout
    # EVENT_GAP only appears when some chunk carried more than one frame.
    assert ("EVENT_GAP" in r.stdout) == batched
    assert "worst single gap" in r.stdout


def test_stream_mode_single_chunk_has_no_gaps(servers):
    r = run_cli("-S", "--stats", "-c", "2", servers["ok"])
    cells = filled(row_cells(r.stdout, STREAM_COLS))
    assert cells["CHUNKS"] == "1"
    assert "AVG_GAP" not in cells
    assert "STREAM GAPS" not in r.stdout


# ---------------------------------------------------------- server hints


def test_server_hints_classify_headers_across_runs(servers):
    r = run_cli(
        "-c",
        "4",
        "--server-hints",
        "--show-headers",
        "--capture-header",
        "X-Missing",
        servers["cdn"],
    )
    out = r.stdout
    assert "constant     server: ce-test" in out
    assert "varied       x-served-by(final): 2 distinct" in out
    assert "[2 hops in chain]" in out
    assert "per-request  x-request-id: 4 distinct" in out
    # A --capture-header that never shows up stays visible as missing.
    assert "constant     x-missing: -" in out
    assert "pass --full-cdn" in out
    assert "cache: HIT (via x-cache)" in out


@pytest.mark.parametrize(
    "headers,expected",
    [
        ({"x-cache": "MISS, HIT"}, "HIT (via x-cache)"),
        ({"cf-cache-status": "MISS"}, "MISS (via cf-cache-status)"),
        ({"x-cache-status": "BYPASS", "age": "30"}, "likely HIT (age=30)"),
        ({"server": "x"}, None),
    ],
)
def test_detect_cache(headers, expected):
    assert ce._detect_cache(headers) == expected


def _hdr_res(run, headers, failed=False):
    return {"run": run, "failed": failed, "headers": headers, "ip": "10.0.0.1"}


def test_full_cdn_shows_the_whole_chain(monkeypatch, capsys):
    monkeypatch.setattr(ce, "USE_COLOR", False)
    results = [_hdr_res(i, {"via": "1.1 a, 1.1 b"}) for i in (1, 2)]
    ce.print_provenance_summary(results, True, [], full_cdn=True)
    out = capsys.readouterr().out
    assert "[--full-cdn: full hop chain]" in out
    assert "constant     via: 1.1 a, 1.1 b" in out
    assert "(final)" not in out


@pytest.mark.parametrize(
    "results,want_hints,user_keys,message",
    [
        ([_hdr_res(1, {"content-type": "x"})], True, [], "no server-identifying"),
        ([_hdr_res(1, None, failed=True)], False, ["x-a"], "did every request fail"),
    ],
)
def test_provenance_explains_an_empty_summary(
    monkeypatch, capsys, results, want_hints, user_keys, message
):
    monkeypatch.setattr(ce, "USE_COLOR", False)
    ce.print_provenance_summary(results, want_hints, user_keys)
    assert message in capsys.readouterr().out


@pytest.mark.parametrize(
    "results,message",
    [
        ([_hdr_res(1, None, failed=True)], "(no headers captured)"),
        ([_hdr_res(1, {"x-other": "1"})], "(none of the common headers were present)"),
    ],
)
def test_headers_block_explains_an_empty_block(monkeypatch, capsys, results, message):
    monkeypatch.setattr(ce, "USE_COLOR", False)
    ce.print_headers_block(results)
    assert message in capsys.readouterr().out


# --------------------------------------------------------------- cookies


def test_cookies_persist_across_runs_and_reach_the_jar(servers, tmp_path):
    jar = tmp_path / "jar.txt"
    r = run_cli(
        "-c", "2", "--show-cookies", "--cookie-jar", str(jar), servers["cookies"]
    )
    assert filled(row_cells(r.stdout))["HTTP_CODE"] == "200"
    # 204 means run 2 sent back the cookie run 1 received.
    assert filled(row_cells(r.stdout, run=2))["HTTP_CODE"] == "204", r.stdout
    out = r.stdout
    assert "sid=abc" in out
    assert "[httponly]" in out
    assert "session (cleared when the client closes)" in out
    assert "pref=dark" in out
    assert "(expires today)" in out
    assert "sid\tabc" in jar.read_text()


@pytest.mark.parametrize(
    "line,expected",
    [
        (
            "#HttpOnly_.example.com\tTRUE\t/\tTRUE\t0\tsid\tabc",
            {
                "domain": ".example.com",
                "include_subdomains": True,
                "path": "/",
                "secure": True,
                "expiry": 0,
                "http_only": True,
                "name": "sid",
                "value": "abc",
            },
        ),
        (
            "example.com\tFALSE\t/x\tFALSE\t1700000000\tn\tv",
            {
                "domain": "example.com",
                "include_subdomains": False,
                "path": "/x",
                "secure": False,
                "expiry": 1700000000,
                "http_only": False,
                "name": "n",
                "value": "v",
            },
        ),
        ("# Netscape HTTP Cookie File", None),
        ("example.com\tFALSE\t/", None),
    ],
)
def test_parse_cookielist_line(line, expected):
    assert ce.parse_cookielist_line(line) == expected


def test_unparseable_cookie_expiry_reads_as_session():
    line = "example.com\tFALSE\t/\tFALSE\tnever\tn\tv"
    assert ce.parse_cookielist_line(line)["expiry"] == 0


@pytest.mark.parametrize(
    "offset,needle",
    [
        (None, "session"),
        (-86400, "EXPIRED"),
        (3 * 86400, "(3 days left)"),
        (30 * 86400, "(30 days left)"),
    ],
)
def test_cookie_expiry_note(offset, needle):
    expiry = 0 if offset is None else int(time.time()) + offset
    assert needle in ce._cookie_expiry_note(expiry)[1]


def test_cookies_block_without_cookies(monkeypatch, capsys):
    monkeypatch.setattr(ce, "USE_COLOR", False)
    ce.print_cookies_block([])
    assert "(no cookies sent or received)" in capsys.readouterr().out


# ------------------------------------------------------------ prometheus


def _res(failed=False, total=0.01, marker=None):
    return {
        "failed": failed,
        "marker": marker,
        "code": None if failed else 200,
        "bytes": None if failed else 2,
        "insecure": False,
        "phases": {"total": None if failed else total, "dns": 0.001},
    }


def _metrics(text):
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, value = line.rsplit(" ", 1)
            out[name.split("{")[0]] = (name, value)
    return out


def test_up_reflects_the_most_recent_probe():
    results = [_res(), _res(), _res(failed=True, marker="<CONN-FAIL>")]
    m = _metrics(ce.build_prometheus_text("http://x/", results, None))
    assert m["check_endpoint_up"][1] == "0"
    assert 'reason="conn-fail"' in m["check_endpoint_last_error"][0]
    assert m["check_endpoint_scrape_probe_failures"][1] == "1"


def test_up_is_1_when_last_probe_succeeded_after_a_failure():
    results = [_res(failed=True, marker="<TO>"), _res()]
    m = _metrics(ce.build_prometheus_text("http://x/", results, None))
    assert m["check_endpoint_up"][1] == "1"
    assert "check_endpoint_last_error" not in m


def test_total_suffix_only_on_counters():
    text = ce.build_prometheus_text(
        "http://x/", [_res()], None, counters={"requests": 5, "failures": 1}
    )
    types = dict(
        line.split()[2:4] for line in text.splitlines() if line.startswith("# TYPE")
    )
    for name, mtype in types.items():
        assert name.endswith("_total") == (mtype == "counter"), name
    assert types["check_endpoint_requests_total"] == "counter"


def test_upload_metric_only_when_measured():
    plain = _metrics(ce.build_prometheus_text("http://x/", [_res()], None))
    assert "check_endpoint_upload_seconds" not in plain
    res = _res()
    res["phases"]["upload"] = 0.25
    m = _metrics(ce.build_prometheus_text("http://x/", [res], None))
    assert m["check_endpoint_upload_seconds"][1] == "0.250000"


@pytest.mark.parametrize(
    "n,expected",
    [
        (1, []),
        (3, ["p50"]),
        (12, ["p50", "p90"]),
        (25, ["p50", "p90", "p95"]),
        (100, ["p50", "p90", "p95", "p99"]),
    ],
)
def test_percentiles_need_enough_samples(n, expected):
    results = [_res(total=0.001 * (i + 1)) for i in range(n)]
    m = _metrics(ce.build_prometheus_text("http://x/", results, None))
    got = [
        k.rsplit("_", 1)[1] for k in m if k.startswith("check_endpoint_total_seconds_p")
    ]
    assert got == expected


def _reuse_results():
    cold = _res(total=0.1)
    warm = [_res(total=0.01 * (i + 1)) for i in range(3)]
    for r in warm:
        r["reused"] = True
        del r["phases"]["dns"]
    return [cold, *warm]


def test_reuse_metrics_label_new_and_reused_connections():
    text = ce.build_prometheus_text("http://x/", _reuse_results(), None, reuse=True)
    lines = text.splitlines()
    series = [ln for ln in lines if ln.startswith("check_endpoint_total_seconds{")]
    assert [ln.rsplit(" ", 1)[1] for ln in series] == ["0.100000", "0.030000"]
    assert 'connection="new"' in series[0] and 'connection="reused"' in series[1]
    dns = [ln for ln in lines if ln.startswith("check_endpoint_dns_seconds{")]
    assert len(dns) == 1 and 'connection="new"' in dns[0]
    p50 = [ln for ln in lines if ln.startswith("check_endpoint_total_seconds_p50{")]
    assert len(p50) == 1 and 'connection="reused"' in p50[0]
    assert _metrics(text)["check_endpoint_scrape_reused_probes"][1] == "3"
    # One HELP/TYPE per family and its series kept together, or strict
    # OpenMetrics parsers reject the scrape.
    names = [ln.split("{")[0] for ln in lines if not ln.startswith("#")]
    for i in range(1, len(names)):
        assert names[i] == names[i - 1] or names[i] not in names[:i], names[i]
    helps = [ln.split()[2] for ln in lines if ln.startswith("# HELP")]
    assert len(helps) == len(set(helps))


def test_metrics_without_reuse_have_no_connection_label():
    text = ce.build_prometheus_text("http://x/", _reuse_results(), None)
    assert "connection=" not in text
    assert "check_endpoint_scrape_reused_probes" not in text


def test_exporter_info_carries_version_and_args():
    plain = _metrics(ce.build_prometheus_text("http://x/", [_res()], None))
    assert "check_endpoint_exporter_info" not in plain
    args = ce.build_command_statement(
        ["check-endpoint", "-H", "Authorization: Bearer s3cret", "-c", "5", "http://x/"]
    )
    m = _metrics(ce.build_prometheus_text("http://x/", [_res()], None, args=args))
    name, value = m["check_endpoint_exporter_info"]
    assert value == "1"
    assert f'version="{ce.APP_VERSION}"' in name
    assert "s3cret" not in name
    assert (
        "args=\"check-endpoint -H 'Authorization: <redacted>' -c 5 http://x/\"" in name
    )


def test_exporter_start_time_only_when_given():
    plain = _metrics(ce.build_prometheus_text("http://x/", [_res()], None))
    assert "check_endpoint_exporter_start_time_seconds" not in plain
    m = _metrics(
        ce.build_prometheus_text("http://x/", [_res()], None, start_time=1767000000.5)
    )
    assert m["check_endpoint_exporter_start_time_seconds"][1] == "1767000000.500"


def test_url_label_drops_credentials():
    text = ce.build_prometheus_text("https://user:s3cret@x.test/p", [_res()], None)
    assert "s3cret" not in text
    assert 'url="https://<redacted>@x.test/p",host="x.test"' in text


DASHBOARD = (
    SCRIPT.parent
    / "contrib/check-endpoint-exporter/helm/check-endpoint-exporter"
    / "dashboards/check-endpoint.json"
)


def test_dashboard_only_queries_metrics_the_exporter_emits():
    # A renamed or dropped metric otherwise leaves a silently empty panel.
    phases = dict.fromkeys(
        ("dns", "tcp", "tls", "pretransfer", "upload", "ttfb", "download"), 0.01
    )
    cold = {**_res(), "phases": {**phases, "total": 0.1}, "cpu_throttled": 0}
    warm = [{**_res(total=0.01), "reused": True} for _ in range(100)]
    failed = _res(failed=True, marker="<TO>")
    text = ce.build_prometheus_text(
        "https://x/",
        [cold, *warm, failed],
        {"days_left": 30},
        counters={"requests": 1, "failures": 0},
        reuse=True,
        args="check-endpoint https://x/",
        start_time=1.0,
    )
    emitted = {ln.split()[2] for ln in text.splitlines() if ln.startswith("# TYPE")}
    queried = set(re.findall(r"check_endpoint_[a-z0-9_]+", DASHBOARD.read_text()))
    # Panels for the reuse, upload, cert and throttle series are deliberately
    # included, so the fixture above has to make every one of them appear.
    assert len(queried) > 15
    assert queried <= emitted, sorted(queried - emitted)


def test_cpu_throttle_metric_only_when_cgroup_readable():
    plain = _metrics(ce.build_prometheus_text("http://x/", [_res()], None))
    assert "check_endpoint_scrape_cpu_throttled_periods" not in plain
    results = [_res(), _res()]
    results[0]["cpu_throttled"] = 0
    results[1]["cpu_throttled"] = 3
    m = _metrics(ce.build_prometheus_text("http://x/", results, None))
    assert m["check_endpoint_scrape_cpu_throttled_periods"][1] == "3"


# ------------------------------------------------------------ cpu throttling

CGROUP_V2_STAT = "usage_usec 100\nnr_periods 50\nnr_throttled 7\nthrottled_usec 9\n"


@pytest.mark.parametrize(
    "files,expected",
    [
        ({"v2": CGROUP_V2_STAT}, 7),
        ({"v1": "nr_periods 5\nnr_throttled 2\nthrottled_time 9\n"}, 2),
        ({"v2": CGROUP_V2_STAT, "v1": "nr_throttled 2\n"}, 7),
        # The root cgroup has cpu.stat but no quota, so no nr_throttled line.
        ({"v2": "usage_usec 100\nuser_usec 60\n"}, None),
        ({}, None),
    ],
)
def test_read_cpu_throttled(tmp_path, monkeypatch, files, expected):
    paths = {name: tmp_path / name for name in ("v2", "v1")}
    for name, text in files.items():
        paths[name].write_text(text)
    monkeypatch.setattr(ce, "CPU_STAT_PATHS", (str(paths["v2"]), str(paths["v1"])))
    assert ce.read_cpu_throttled() == expected


def _run_with_throttle_counter(url, counts):
    """Run main() in a child process with read_cpu_throttled stubbed to return
    successive values from counts, so the warning path runs without a real
    CPU quota."""
    code = (
        "import importlib.machinery, importlib.util, sys\n"
        "loader = importlib.machinery.SourceFileLoader('ce', sys.argv[1])\n"
        "spec = importlib.util.spec_from_file_location('ce', sys.argv[1], loader=loader)\n"
        "ce = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(ce)\n"
        f"counts = iter({counts!r})\n"
        "ce.read_cpu_throttled = lambda: next(counts)\n"
        "sys.argv = ['check-endpoint', *sys.argv[2:]]\n"
        "ce.main()\n"
    )
    return subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT), "-t", "2", "-c", "2", url],
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize(
    "counts,warning",
    [
        # run 1 throttled (5 -> 6), run 2 not (6 -> 6)
        ([5, 6, 6, 6], "CPU-throttled during 1 of 2 runs"),
        ([5, 5, 5, 5], None),
        ([None, None, None, None], None),
    ],
)
def test_throttle_warning(servers, counts, warning):
    r = _run_with_throttle_counter(servers["ok"], counts)
    assert r.returncode == 0, r.stderr
    if warning:
        assert warning in r.stderr
    else:
        assert "throttled" not in r.stderr


def _start_exporter(url, *extra):
    port = _free_port()
    p = subprocess.Popen(
        [
            sys.executable,
            str(SCRIPT),
            url,
            "-t",
            "2",
            "--prometheus",
            "--prometheus-port",
            str(port),
            "--prometheus-bind",
            "127.0.0.1",
            *extra,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    return p, port


def test_healthz_answers_without_probing(servers):
    import urllib.request

    p, port = _start_exporter(servers["refused"])
    try:
        r = urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5)
        assert r.status == 200
        assert r.read() == b"ok\n"
        url = f"http://127.0.0.1:{port}/metrics"
        text = urllib.request.urlopen(url, timeout=30).read().decode()
    finally:
        p.terminate()
        p.wait()
    # /healthz ran no probe, so only the /metrics scrape is counted.
    assert _metrics(text)["check_endpoint_requests_total"][1] == "1"


def test_exporter_reuse_starts_every_scrape_cold(servers):
    import urllib.request

    p, port = _start_exporter(servers["keepalive"], "--reuse", "-c", "3")
    try:
        url = f"http://127.0.0.1:{port}/metrics"
        scrapes = [
            urllib.request.urlopen(url, timeout=30).read().decode() for _ in (1, 2)
        ]
    finally:
        p.terminate()
        p.wait()
    for text in scrapes:
        assert _metrics(text)["check_endpoint_scrape_reused_probes"][1] == "2"
        assert 'check_endpoint_tcp_connect_seconds{url="' in text
        assert 'connection="new"' in text and 'connection="reused"' in text


def test_exporter_counters_accumulate_across_scrapes(servers):
    import urllib.request

    p, port = _start_exporter(servers["refused"])
    try:
        url = f"http://127.0.0.1:{port}/metrics"
        urllib.request.urlopen(url, timeout=30).read()
        text = urllib.request.urlopen(url, timeout=30).read().decode()
    finally:
        p.terminate()
        p.wait()
    m = _metrics(text)
    assert m["check_endpoint_requests_total"][1] == "2"
    assert m["check_endpoint_failures_total"][1] == "2"
    assert m["check_endpoint_up"][1] == "0"
    assert 'args="check-endpoint ' in m["check_endpoint_exporter_info"][0]
    started = float(m["check_endpoint_exporter_start_time_seconds"][1])
    assert time.time() - 120 < started <= time.time()
    assert "--prometheus-bind 127.0.0.1" in m["check_endpoint_exporter_info"][0]


@needs_upload
@pytest.mark.parametrize("extra,has_upload", [((), False), (("-d", "x=1"), True)])
def test_exporter_upload_metric_follows_data_flag(servers, extra, has_upload):
    import urllib.request

    p, port = _start_exporter(servers["ok"], *extra)
    try:
        url = f"http://127.0.0.1:{port}/metrics"
        text = urllib.request.urlopen(url, timeout=30).read().decode()
    finally:
        p.terminate()
        p.wait()
    m = _metrics(text)
    assert m["check_endpoint_up"][1] == "1"
    assert ("check_endpoint_upload_seconds" in m) == has_upload


# --------------------------------------------------------------- contrib


def test_contrib_copies_match_root_script():
    root = SCRIPT.read_bytes()
    for sub in ("check-endpoint-cli", "check-endpoint-exporter"):
        assert (SCRIPT.parent / "contrib" / sub / "check-endpoint").read_bytes() == root


def test_site_timeline_matches_images_copy():
    root = SCRIPT.parent
    assert (root / "site" / "curl-timeline.svg").read_bytes() == (
        root / "images" / "curl-timeline.svg"
    ).read_bytes()


# ------------------------------------------------------------ completions

COMPLETIONS = SCRIPT.parent / "contrib" / "completions"
BASH_COMPLETION = COMPLETIONS / "check-endpoint.bash"
ZSH_COMPLETION = COMPLETIONS / "_check-endpoint"


def _real_parser(monkeypatch):
    # The parser is built inside main(), so stop main at parse_args and keep it.
    class Stop(Exception):
        pass

    def grab(self, *args, **kwargs):
        grab.parser = self
        raise Stop

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    with pytest.raises(Stop):
        ce.main()
    return grab.parser


@pytest.mark.parametrize("path", [BASH_COMPLETION, ZSH_COMPLETION], ids=["bash", "zsh"])
def test_completion_covers_every_flag_and_choice(monkeypatch, path):
    parser = _real_parser(monkeypatch)
    text = path.read_text()
    missing = []
    for action in parser._actions:
        for flag in action.option_strings:
            if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", text):
                missing.append(flag)
        for choice in action.choices or ():
            if not re.search(rf"(?<![\w-]){re.escape(choice)}(?![\w-])", text):
                missing.append(f"{action.option_strings[-1]} {choice}")
    assert not missing, f"{path.name} is missing: {missing}"


def _bash_complete(*words):
    script = (
        f"source {str(BASH_COMPLETION)!r}\n"
        'COMP_WORDS=("$@"); COMP_CWORD=$(($# - 1))\n'
        "_check_endpoint\n"
        'printf "%s\\n" "${COMPREPLY[@]}"\n'
    )
    out = subprocess.run(
        ["bash", "-c", script, "bash", "check-endpoint", *words],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted(out.split())


@pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("bash"), reason="needs bash"
)
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (["--capture-o"], ["--capture-on"]),
        (["--max-t"], ["--max-tcp", "--max-tls", "--max-total", "--max-ttfb"]),
        (["-a", "cu"], ["curl", "curl-browser"]),
        (["--capture-on", ""], ["all", "assert", "error", "failed", "never"]),
        (["--capture-format", ""], ["json", "out"]),
        (["-c", ""], []),
        (["https://exa"], []),
    ],
)
def test_bash_completion(words, expected):
    assert _bash_complete(*words) == expected


@pytest.mark.skipif(not shutil.which("zsh"), reason="needs zsh")
def test_zsh_completion_parses():
    subprocess.run(["zsh", "-n", str(ZSH_COMPLETION)], check=True)
