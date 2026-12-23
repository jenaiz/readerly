# readerly

Python port of Mozilla's [Readability.js](https://github.com/mozilla/readability):
it extracts the main content of a web page. It was born for the reader mode of
[bukios.com](https://bukios.com).

Work in progress: not published yet.

## Usage

```python
from readerly import Readability, is_probably_readerable

article = Readability(html, "https://example.com/news/page.html").parse()
if article is not None:
    print(article.title, article.byline, article.published_time)
    print(article.content)  # HTML
    print(article.text_content)

is_probably_readerable(html)  # a quick check, without extracting it
```

The HTML of the article is not sanitized: like Readability.js, readerly removes
scripts but not everything that can run code. Sanitize it before showing it.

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
