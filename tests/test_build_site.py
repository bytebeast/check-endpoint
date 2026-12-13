"""Tests for scripts/build_site.py. Run with:  python3 -m pytest -q tests

Only the pure link-rewriting and site-checking helpers; the Zensical build
itself runs in the pages workflow.
"""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "build_site.py"
_spec = importlib.util.spec_from_file_location("build_site", SCRIPT)
bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bs)

BLOB = "https://github.com/bytebeast/check-endpoint/blob/main/"


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("![x](../images/tls-info.png)", "![x](images/tls-info.png)"),
        (
            '<img src="../images/http2-timeline.png" alt="a">',
            '<img src="images/http2-timeline.png" alt="a">',
        ),
        ("[Back to README](../README.md)", "[Back to README](index.md)"),
        (
            "[m](../README.md#mapping-to-curl--w-variables)",
            "[m](index.md#mapping-to-curl--w-variables)",
        ),
        (
            "[e](../contrib/check-endpoint-exporter/README.md)",
            f"[e]({BLOB}contrib/check-endpoint-exporter/README.md)",
        ),
        ("[c](../CHANGELOG.md)", f"[c]({BLOB}CHANGELOG.md)"),
        (
            '<a href="../LICENSE">licence</a>',
            f'<a href="{BLOB}LICENSE">licence</a>',
        ),
    ],
)
def test_rewrite_doc_maps_links_out_of_docs(text, want):
    assert bs.rewrite_doc(text) == want


def test_rewrite_doc_leaves_sibling_anchor_and_absolute_links():
    text = (
        "[a](tls.md#automatic-tls-failure-diagnosis) [b](#columns) "
        "[c](https://example.com/x) [d](mailto:a@example.com)"
    )
    assert bs.rewrite_doc(text) == text


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("[Output](docs/output.md#columns)", "[Output](output.md#columns)"),
        ("[l](LICENSE)", f"[l]({BLOB}LICENSE)"),
        (
            '<a href="contrib/finding-bad-host/README.md">x</a>',
            f'<a href="{BLOB}contrib/finding-bad-host/README.md">x</a>',
        ),
    ],
)
def test_rewrite_readme_maps_repo_paths(text, want):
    assert bs.rewrite_readme(text) == want


def test_rewrite_readme_leaves_images_anchors_and_absolute_links():
    text = (
        '<img src="images/phases.png" alt="p"> ![b](images/basic.png) '
        "[f](#features) [s](https://bytebeast.github.io/check-endpoint/)"
    )
    assert bs.rewrite_readme(text) == text


def test_missing_from_nav_names_the_page():
    config = 'nav = [{ "TLS" = "tls.md" }]'
    assert bs.missing_from_nav(["tls.md", "foo.md"], config) == ["foo.md"]


def test_missing_from_nav_is_empty_when_all_listed():
    config = 'nav = [{ "TLS" = "tls.md" }, { "Output" = "output.md" }]'
    assert bs.missing_from_nav(["output.md", "tls.md"], config) == []


def test_broken_links_reports_broken_fragments(tmp_path):
    (tmp_path / "tls").mkdir()
    (tmp_path / "tls" / "index.html").write_text(
        '<h2 id="diag">d</h2><a href="#diag">ok</a><a href="#nope">bad</a>'
        '<a href="../output/#columns">ok</a><a href="../output/#gone">bad</a>'
        '<a href="../missing/#x">bad</a>'
    )
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "index.html").write_text(
        '<h2 id="columns">c</h2><a href="https://example.com/#x">external</a>'
        '<a href="../tls/index.html#diag">ok</a>'
    )
    assert bs.broken_links(tmp_path) == [
        "tls/index.html: #nope",
        "tls/index.html: ../missing/#x",
        "tls/index.html: ../output/#gone",
    ]


def test_broken_links_reports_missing_pages_and_images(tmp_path):
    # Zensical --strict misses both: a nav entry for a deleted page renders
    # as a plain href, and raw-HTML <img> sources are not checked.
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "ok.png").write_bytes(b"")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "main.css").write_text("")
    (tmp_path / "index.html").write_text(
        '<link href="assets/main.css?v=1"><a href="./gone.md">dead nav</a>'
        '<img src="images/ok.png"><img src="images/missing.png">'
        '<a href="./">self</a><a href="mailto:a@example.com">mail</a>'
    )
    assert bs.broken_links(tmp_path) == [
        "index.html: ./gone.md",
        "index.html: images/missing.png",
    ]
