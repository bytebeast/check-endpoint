"""Build the GitHub Pages site: the landing page in site/, plus docs/ and
README.md rendered by Zensical under /docs/.

    pip install -r requirements-docs.txt   # Zensical needs Python 3.11+
    python3 scripts/build_site.py          # writes _build/site

Zensical only publishes its docs_dir and will not follow symlinks out of it,
so the markdown is copied into _build/src first and every link that leaves
docs/ is rewritten in the copy. docs/ itself is never touched, so it keeps
rendering on GitHub.
"""

import re
from pathlib import Path

GITHUB_BLOB = "https://github.com/bytebeast/check-endpoint/blob/main/"

MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
HTML_ATTR = re.compile(r'\b(src|href)="([^"]+)"')
# A URL scheme (https:, mailto:) or a same-page #fragment.
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)
HREF_WITH_FRAGMENT = re.compile(r'href="([^"#]*)#([^"]+)"')
HTML_ID = re.compile(r'\bid="([^"]+)"')


def _rewrite(text, map_target):
    text = MD_LINK.sub(lambda m: f"]({map_target(m[1])})", text)
    return HTML_ATTR.sub(lambda m: f'{m[1]}="{map_target(m[2])}"', text)


def _doc_target(target):
    if EXTERNAL.match(target) or not target.startswith("../"):
        return target
    path = target[len("../") :]
    if path.startswith("images/"):
        return path
    if path == "README.md" or path.startswith("README.md#"):
        return "index.md" + path[len("README.md") :]
    return GITHUB_BLOB + path


def _readme_target(target):
    if EXTERNAL.match(target) or target.startswith("images/"):
        return target
    if target.startswith("docs/"):
        return target[len("docs/") :]
    return GITHUB_BLOB + target


def rewrite_doc(text: str) -> str:
    """Rewrite a docs/*.md page for the staging dir, where it sits beside
    index.md (the README) and images/."""
    return _rewrite(text, _doc_target)


def rewrite_readme(text: str) -> str:
    """Rewrite README.md for the staging dir, where it becomes index.md."""
    return _rewrite(text, _readme_target)


def missing_from_nav(pages: list[str], config_text: str) -> list[str]:
    """Pages that zensical.toml's nav does not list. Zensical would still
    build them, but nothing in the sidebar would lead there."""
    return sorted(page for page in pages if f'"{page}"' not in config_text)


def missing_anchors(site_dir: Path) -> list[str]:
    """Internal #fragment links in the built HTML whose target page or id
    does not exist. The README and docs link GitHub-style heading slugs, so
    this is what catches a slugify setting that disagrees with GitHub."""
    root = site_dir.resolve()
    ids = {}

    def ids_in(page):
        if page not in ids:
            ids[page] = set(HTML_ID.findall(page.read_text(encoding="utf-8")))
        return ids[page]

    broken = []
    for page in sorted(root.rglob("*.html")):
        for m in HREF_WITH_FRAGMENT.finditer(page.read_text(encoding="utf-8")):
            path, fragment = m[1], m[2]
            if EXTERNAL.match(path):
                continue
            target = (page.parent / path).resolve() if path else page
            if target.is_dir() or path.endswith("/"):
                target = target / "index.html"
            if root not in target.parents:
                continue
            if not target.is_file() or fragment not in ids_in(target):
                rel = page.relative_to(root).as_posix()
                broken.append(f"{rel}: {path}#{fragment}")
    return sorted(broken)
