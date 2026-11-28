#!/usr/bin/env python3
"""Regenerate the README screenshots in images/ from real runs.

    python3 scripts/screenshots.py

Probes live sites, so the numbers change on every run. Writes an SVG and a 2x PNG
per screenshot. Needs network, `bat` and `rsvg-convert` (brew install bat librsvg).
The Claude streaming example is skipped unless ANTHROPIC_API_KEY is set. Run it outside
any sandbox or local proxy, or every row shows the proxy (IP "-", "<1ms" DNS/TCP).
"""

import contextlib
import importlib.util
import io
import logging
import os
import re
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "check-endpoint.py"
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

CLAUDE_BODY = (
    '{"model": "claude-opus-5-5", "max_tokens": 1024, "stream": true, "messages": '
    '[{"role": "user", "content": "Count slowly from 1 to 100."}]}'
)


def check_endpoint(*args: str) -> str:
    """Run check-endpoint.py in-process with colour forced on, return its output.

    The script only colours a TTY, and a pty is not always available (sandboxes,
    CI), so load a fresh copy of the module and flip USE_COLOR directly. Fresh per
    run because main() mutates module state, e.g. -S appends to FIELDS.
    """
    spec = importlib.util.spec_from_file_location("ce", SCRIPT)
    ce = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ce)
    ce.USE_COLOR = True
    buf = io.StringIO()
    argv = sys.argv
    sys.argv = [str(SCRIPT), *args]
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            ce.main()
    except SystemExit:
        pass
    finally:
        sys.argv = argv
    return buf.getvalue()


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


def ce_block(*args: str, shown: tuple[str, ...] = ()) -> str:
    """Prompt plus output; `shown` overrides the displayed command lines."""
    shown = shown or (" ".join(["./check-endpoint.py", *args]),)
    return prompt(*shown) + check_endpoint(*args)


def sample_output() -> list[str]:
    blocks = [
        ce_block("-c", "10", "https://www.amazon.com"),
        ce_block("-c", "10", "http://www.amazon.com"),
    ]
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        logging.warning("ANTHROPIC_API_KEY unset, skipping the streaming example")
        return blocks
    url = "https://api.anthropic.com/v1/messages"
    blocks.append(
        ce_block(
            *("-c", "10", "-S", "-X", "POST"),
            *("-H", f"x-api-key: {key}"),
            *("-H", "anthropic-version: 2026-10-21"),
            *("-H", "content-type: application/json"),
            *("-d", CLAUDE_BODY, url),
            # Display the variable, never the key itself.
            shown=(
                "./check-endpoint.py -c 10 -S -X POST",
                '-H "x-api-key: ${ANTHROPIC_API_KEY}"',
                '-H "anthropic-version: 2026-10-21"',
                '-H "content-type: application/json"',
                f"-d '{CLAUDE_BODY}'",
                url,
            ),
        )
    )
    return blocks


def sample_output_2() -> list[str]:
    return [
        ce_block(
            *("-c", "10", "--expect-body", "google", "--tls-info"),
            "https://google.com",
            shown=(
                "./check-endpoint.py -c 10 --expect-body 'google' --tls-info "
                "https://google.com",
            ),
        ),
        ce_block("-c", "20", "--stats", "https://www.nfl.com"),
    ]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    save("curl-timings", curl_timings())
    save("check-endpoint-sample-output", sample_output())
    save("check-endpoint-sample-output-2", sample_output_2())


if __name__ == "__main__":
    main()
