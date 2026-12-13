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
- **Synced contrib copies.** After editing `check-endpoint`, run
  `cp check-endpoint contrib/check-endpoint-cli/ && cp check-endpoint contrib/check-endpoint-exporter/`.
  CI fails if they differ.
- **No hand-edited versions or CHANGELOG.** The release workflow writes those.
- **Python 3.9 compatible.** No new dependencies beyond `pycurl`.

## Test coverage

CI runs the suite under [coverage.py](https://coverage.readthedocs.io/) and
fails below the `fail_under` threshold in `pyproject.toml`. To check locally:

```bash
pip install coverage
python3 -m coverage run -m pytest
python3 -m coverage combine -q
python3 -m coverage report -m      # per-line misses in the terminal
python3 -m coverage html           # browsable report at htmlcov/index.html
```

Most tests run the script as a subprocess, and each one writes its own
`.coverage.*` data file. Skip `combine` and the report only counts the
in-process tests. `.coverage*` and `htmlcov/` are gitignored. Both report
commands exit non-zero below the threshold, which is CI's signal, not a broken
report.
