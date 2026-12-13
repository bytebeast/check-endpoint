# Contributing

Bugs, feature ideas and doc fixes all go through
[GitHub issues](https://github.com/bytebeast/check-endpoint/issues). Security
problems go through [SECURITY.md](SECURITY.md) instead.

## Pull requests

Fork, branch, and open a pull request against `main`. The PR template walks
through the checks below.

## What a change needs

- **Tests.** New functionality and bug fixes come with automated tests in
  `tests/`. A bug fix should include a test that fails without it.
- **Passing checks.**

  ```bash
  pip install -r requirements.txt pytest ruff
  python3 -m pytest
  ruff check .
  ruff format --check .
  ```

- **Conventional commits.** `type(scope): description`. Releases and the
  CHANGELOG are generated from commit messages: `feat` is a minor release,
  `fix`/`perf` a patch, `!` or `BREAKING CHANGE:` a major.
- **Synced contrib copies.** After editing `check-endpoint.py`, run
  `cp check-endpoint.py contrib/check-endpoint-cli/ && cp check-endpoint.py contrib/check-endpoint-exporter/`.
  CI fails if they differ.
- **No hand-edited versions or CHANGELOG.** The release workflow writes those.
- **Python 3.9 compatible.** No new dependencies beyond `pycurl`.
