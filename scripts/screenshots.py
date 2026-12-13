#!/usr/bin/env python3
"""Regenerate the README and docs/ screenshots in images/ from real runs.

    python3 scripts/screenshots.py              # all of them
    python3 scripts/screenshots.py tls-fail pin # just these

Probes live sites, so the numbers change on every run, and naming shots lets one
flaky site be retried without re-probing the rest. Writes an SVG and a 2x PNG
per screenshot. Needs network, `bat` and `rsvg-convert` (brew install bat librsvg).
The Groq streaming shots are skipped unless GROQ_API_KEY is set, and the HTTP/3
one unless pycurl's libcurl has HTTP/3. Run it outside any sandbox or local
proxy, or every row shows the proxy (IP "-", "<1ms" DNS/TCP).
"""

import contextlib
import importlib.machinery
import importlib.util
import io
import logging
import os
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "check-endpoint"
IMAGES = ROOT / "images"

BG = "#1e1e2e"
FG = "#cdd6f4"
PROMPT = "#a6e3a1"
FONT = "JetBrains Mono, SF Mono, Menlo, monospace"
FONT_SIZE = 14
CHAR_W = FONT_SIZE * 0.6
LINE_H = 20
PAD = 20

SGR = re.compile(r"\033\[([0-9;]*)m")

CURL_TIMINGS_SH = """\
#!/bin/bash

COUNT='10'
URL='https://www.google.com'

function get_timings {
    echo "# IP_ADDRESS DNS CONNECT TLS TTFB TOTAL_TIME CODE TOTAL_BYTES"
    for i in $(seq 1 ${COUNT}); do
        echo -e "${i} \\c"
        curl -o /dev/null -4 -s -w \\
            '%{remote_ip} %{time_namelookup} %{time_connect} %{time_appconnect} %{time_starttransfer} %{time_total} %{http_code} %{size_download}\\n' \\
            ${URL}
    done
}

get_timings | column -t
"""

# Only ever displayed, never written to.
SHOWN_CAPTURE_DIR = "/tmp/probes"  # noqa: S108

GROQ_BODY = (
    '{"model": "openai/gpt-oss-120b", "stream": true, "messages": '
    '[{"role": "user", "content": "Count slowly from 1 to 100."}]}'
)


def load_ce():
    # No .py extension, so spec_from_file_location needs the loader spelled out.
    loader = importlib.machinery.SourceFileLoader("ce", str(SCRIPT))
    spec = importlib.util.spec_from_file_location("ce", SCRIPT, loader=loader)
    ce = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ce)
    return ce


def check_endpoint(*args: str) -> tuple[str, int]:
    """Run check-endpoint in-process with colour forced on.

    Returns its output and exit code.

    The script only colours a TTY, and a pty is not always available (sandboxes,
    CI), so load a fresh copy of the module and flip USE_COLOR directly. Fresh per
    run because main() mutates module state, e.g. -S appends to FIELDS.
    """
    ce = load_ce()
    ce.USE_COLOR = True
    buf = io.StringIO()
    argv = sys.argv
    sys.argv = [str(SCRIPT), *args]
    code = 0
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            ce.main()
    except SystemExit as exc:
        code = exc.code or 0
    finally:
        sys.argv = argv
    return buf.getvalue(), code


def run(cmd: list[str], cwd: Path) -> str:
    env = {**os.environ, "COLORTERM": "truecolor"}
    proc = subprocess.run(  # noqa: S603 - fixed argv built in this file
        cmd, cwd=cwd, env=env, capture_output=True, text=True, check=True
    )
    return proc.stdout


def prompt(*lines: str) -> str:
    """A shell prompt with the command, continuation lines indented."""
    out = f"\033[38;2;166;227;161m$\033[0m {lines[0]}"
    for line in lines[1:]:
        out += f" \\\n  {line}"
    return out + "\n"


def parse(text: str) -> list[list[tuple[str, str, bool]]]:
    """Split ANSI text into lines of (text, colour, bold) runs."""
    lines: list[list[tuple[str, str, bool]]] = [[]]
    color, bold = FG, False
    for i, part in enumerate(SGR.split(text)):
        if i % 2:
            codes = [int(c) for c in part.split(";") if c] or [0]
            while codes:
                c = codes.pop(0)
                if c == 0:
                    color, bold = FG, False
                elif c == 1:
                    bold = True
                elif c == 22:
                    bold = False
                elif c == 39:
                    color = FG
                elif c == 38 and codes[:1] == [2]:
                    r, g, b = codes[1:4]
                    color = f"#{r:02x}{g:02x}{b:02x}"
                    del codes[:4]
            continue
        for j, chunk in enumerate(part.split("\n")):
            if j:
                lines.append([])
            if chunk:
                lines[-1].append((chunk.expandtabs(8), color, bold))
    while lines and not lines[-1]:
        lines.pop()
    return lines


def to_svg(text: str) -> str:
    lines = parse(text)
    cols = max(sum(len(t) for t, _, _ in line) for line in lines)
    width = round(cols * CHAR_W + 2 * PAD)
    height = len(lines) * LINE_H + 2 * PAD
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="100%" height="100%" rx="8" fill="{BG}"/>',
        f'<g font-family="{FONT}" font-size="{FONT_SIZE}" xml:space="preserve">',
    ]
    for row, line in enumerate(lines):
        y = PAD + row * LINE_H + FONT_SIZE
        col = 0
        for t, color, bold in line:
            # One <text> per run at its exact column keeps the grid aligned
            # even if the rendering font's advance is not exactly 0.6em.
            if t.strip():
                weight = ' font-weight="bold"' if bold else ""
                out.append(
                    f'<text x="{PAD + col * CHAR_W:.1f}" y="{y}" '
                    f'fill="{color}"{weight}>{escape(t)}</text>'
                )
            col += len(t)
    out += ["</g>", "</svg>", ""]
    return "\n".join(out)


def save(name: str, blocks: list[str]) -> None:
    svg = IMAGES / f"{name}.svg"
    png = IMAGES / f"{name}.png"
    svg.write_text(to_svg("\n".join(blocks)))
    subprocess.run(  # noqa: S603
        ["rsvg-convert", "-z", "2", "-o", str(png), str(svg)],  # noqa: S607
        check=True,
    )
    logging.info("wrote %s", png.relative_to(ROOT))


def curl_timings() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        sh = Path(tmp) / "curl-timings.sh"
        sh.write_text(CURL_TIMINGS_SH)
        sh.chmod(0o755)
        listing = run(
            [  # noqa: S607
                "bat",
                "--color=always",
                "--paging=never",
                "--theme=Catppuccin Mocha",
                "--style=header,grid,numbers",
                "--terminal-width=160",
                sh.name,
            ],
            Path(tmp),
        )
        output = run(["./curl-timings.sh"], Path(tmp))
    return [
        prompt("bat curl-timings.sh") + listing,
        prompt("./curl-timings.sh") + output,
    ]


def ce_block(*args: str, shown: tuple[str, ...] = (), show_exit: bool = False) -> str:
    """Prompt plus output; `shown` overrides the displayed command lines."""
    shown = shown or (shlex.join(["./check-endpoint", *args]),)
    output, code = check_endpoint(*args)
    block = prompt(*shown) + output
    if show_exit:
        block += prompt("echo $?") + f"{code}\n"
    return block


def groq(*flags: str) -> list[str]:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        logging.warning("GROQ_API_KEY unset, skipping the streaming example")
        return []
    url = "https://api.groq.com/openai/v1/chat/completions"
    return [
        ce_block(
            *flags,
            *("-X", "POST"),
            *("-H", f"Authorization: Bearer {key}"),
            *("-H", "Content-Type: application/json"),
            *("-d", GROQ_BODY, url),
            # Display the variable, never the key itself.
            shown=(
                f"./check-endpoint {' '.join(flags)} -X POST",
                '-H "Authorization: Bearer ${GROQ_API_KEY}"',
                '-H "Content-Type: application/json"',
                f"-d '{GROQ_BODY}'",
                url,
            ),
        )
    ]


def http3() -> list[str]:
    if not load_ce()._HAS_HTTP3:
        logging.warning("pycurl's libcurl has no HTTP/3, skipping the h3 example")
        return []
    return [ce_block("-c", "5", "--http3-only", "https://www.cloudflare.com")]


def capture() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        url = "https://httpbin.org/status/200,503"
        args = ("-c", "10", "--assert-status", "200", "--capture-on", "failed")
        block = ce_block(
            *args,
            *("--capture-dir", tmp, url),
            shown=(
                shlex.join(["./check-endpoint", *args]),
                f"--capture-dir {SHOWN_CAPTURE_DIR} {url}",
            ),
        )
        files = sorted(p.name for p in Path(tmp).glob("*/*"))
    # The real temp path would leak into the image and contradict the command.
    for real in (str(Path(tmp).resolve()), tmp):
        block = block.replace(real, SHOWN_CAPTURE_DIR)
    return [block, prompt(f"ls {SHOWN_CAPTURE_DIR}/*") + "\n".join(files) + "\n"]


def prometheus() -> list[str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = "https://www.cloudflare.com"
    cmd = [sys.executable, str(SCRIPT), "--prometheus", "--prometheus-bind"]
    cmd += ["127.0.0.1", "--prometheus-port", str(port), url]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"{base}/healthz", timeout=1)  # noqa: S310
                break
            except OSError:
                time.sleep(0.2)
        with urllib.request.urlopen(f"{base}/metrics", timeout=30) as resp:  # noqa: S310
            metrics = resp.read().decode()
    finally:
        proc.terminate()
        proc.wait()
    samples = [line for line in metrics.splitlines() if not line.startswith("#")]
    return [
        prompt(f"./check-endpoint --prometheus --prometheus-port 9109 {url} &"),
        prompt("curl -s localhost:9109/metrics | grep -v '^#'")
        + "\n".join(samples)
        + "\n",
    ]


SHOTS = {
    "curl-timings": curl_timings,
    "basic": lambda: [ce_block("-c", "10", "https://www.amazon.com")],
    "stats": lambda: [ce_block("-c", "20", "--stats", "https://www.nfl.com")],
    "assertions": lambda: [
        ce_block(
            *("-c", "5", "--assert-status", "200", "--max-ttfb", "100ms"),
            "https://www.amazon.com",
            show_exit=True,
        )
    ],
    "expect-body": lambda: [
        ce_block("-c", "3", "--expect-body", "google", "https://www.google.com")
    ],
    "reuse": lambda: [
        ce_block("-c", "5", "--reuse", "--stats", "https://www.cloudflare.com")
    ],
    "pin": lambda: [ce_block("-c", "10", "-P", "https://www.google.com")],
    "post-upload": lambda: [
        ce_block(
            *("-c", "3", "-d", '{"hello":"world"}'),
            *("-H", "Content-Type: application/json", "https://httpbin.org/post"),
        )
    ],
    "http2": lambda: [ce_block("-c", "5", "--http2", "https://www.cloudflare.com")],
    "http3": http3,
    "tls-info": lambda: [ce_block("--tls-info", "https://www.google.com")],
    "tls-fail": lambda: [ce_block("https://expired.badssl.com")],
    "tls-insecure": lambda: [
        ce_block("-k", "--tls-info", "https://self-signed.badssl.com")
    ],
    "show-headers": lambda: [ce_block("--show-headers", "https://www.cloudflare.com")],
    "server-hints": lambda: [
        ce_block("-c", "10", "--server-hints", "https://www.fastly.com")
    ],
    "show-cookies": lambda: [
        ce_block("-c", "2", "--show-cookies", "https://www.google.com")
    ],
    "capture": capture,
    "failure-markers": lambda: [
        ce_block("-c", "2", "-t", "3", "https://does-not-exist.invalid"),
        ce_block("-c", "2", "-t", "3", "http://127.0.0.1:1"),
        ce_block("-c", "2", "-t", "3", "https://10.255.255.1"),
    ],
    "prometheus": prometheus,
    "streaming": lambda: groq("-c", "3", "-S"),
    "streaming-stats": lambda: groq("-c", "3", "-S", "--stats"),
}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    names = sys.argv[1:] or list(SHOTS)
    unknown = sorted(set(names) - set(SHOTS))
    if unknown:
        sys.exit(
            f"unknown screenshot(s): {', '.join(unknown)}; pick from {', '.join(SHOTS)}"
        )
    for name in names:
        blocks = SHOTS[name]()
        if blocks:
            save(name, blocks)


if __name__ == "__main__":
    main()
