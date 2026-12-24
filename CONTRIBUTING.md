# Contributing

Bug reports and pull requests are welcome. By taking part you accept the
[code of conduct](CODE_OF_CONDUCT.md).

## Is it a bug of readerly?

readerly is a faithful port: without options, it has to return what Readability.js 0.6.0
returns, also where that could be better.

- **Another result than Readability.js** is a bug here. Please open an issue.
- **The same result, but a bad one** is for
  [upstream](https://github.com/mozilla/readability/issues). When they release a new
  version, readerly ports it.
- **An improvement of our own** has to be an option, off by default, and worth it in the
  [benchmark](bench/README.md#options-of-readerly).

## Setting up

Needs [uv](https://docs.astral.sh/uv/).

    uv sync                              # create .venv with the dev tools
    uv run pre-commit install            # optional: run the checks on each commit
    uv run pre-commit run --all-files    # ruff and mypy
    uv run pytest

Two groups of tests are skipped until what they need is there. The conformance tests use
the 128 test pages of Readability.js, and the parity tests compare readerly with
Readability.js itself, in Node:

    uv run python tests/conformance/fetch.py
    (cd tests/parity && npm ci --ignore-scripts)

With both, `uv run pytest --cov -k "not hostile"` measures the coverage, which has to be
95 % or more.

To see the documentation while you write it:

    uv run --group docs mkdocs serve

## The code

- `src/readerly/_readability.py` follows `Readability.js` function by function, with the
  same names and order, so that its changes can be applied. Please do not tidy it up.
- What upstream does not have goes in `_improvements.py` or `_markdown.py`.
- lxml is the only dependency.
- [docs/upstream.md](docs/upstream.md) says where each part is and how to port a new
  version.

## Releasing

For the maintainers. In a pull request, set the version in `pyproject.toml`, run `uv lock`
and give the version its date in `CHANGELOG.md`. Once it is merged, in an updated `main`:

    git tag -a v0.3.0 -m "readerly 0.3.0"
    git push origin v0.3.0

The tag starts `publish.yml`, which runs the CI, builds the package and uploads it. PyPI
trusts that workflow, in the environment `pypi`, so there is no token to keep.

A version that is on PyPI cannot be replaced, even if it is deleted.

## Pull requests

- One subject per pull request, with a test that fails without the change.
- Messages in the imperative mood, with a subject under 50 characters.
- If the change can alter a result, say what the benchmark gives before and after.
- Do not add pages of others to the repository: write a small one that shows the problem.
- The workflows only read: no secrets, no write permissions, and only GitHub's own
  actions, pinned by commit. The one exception is the job that publishes on PyPI, which
  has `id-token: write`.

Your contribution is under the [Apache 2.0 license](LICENSE) of the project.
