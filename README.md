# readerly

Python port of Mozilla's [Readability.js](https://github.com/mozilla/readability):
it extracts the main content of a web page. It was born for the reader mode of
[bukios.com](https://bukios.com).

Work in progress: the extractor is not ported yet.

## Development

Needs [uv](https://docs.astral.sh/uv/).

    uv sync                              # create .venv with the dev tools
    uv run pre-commit install            # optional: run the checks on each commit
    uv run pre-commit run --all-files    # ruff and mypy
    uv run pytest

The parity tests compare readerly with Readability.js, and are skipped unless
Node and its packages are installed:

    cd tests/parity && npm ci --ignore-scripts

The benchmark that compares extractors is in [`bench/`](bench/README.md).

## License

Apache 2.0, like Readability.js. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
