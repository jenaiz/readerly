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

By default the result is the one of Readability.js. These options improve on it:

```python
article = Readability(
    html,
    url,
    use_whole_page=True,  # if it is not an article, the page without its menus
    find_lazy_images=True,  # find more of the images that load with a script
    unwrap_headings=True,  # keep the headings of Wikipedia and others
    skip_junk_images=True,  # remove tracking pixels and spacers
).parse()
```

The [benchmark](bench/README.md#options-of-readerly) says what each one gives and costs.

The article can also be Markdown:

```python
from readerly import to_markdown

to_markdown(article.content)
```

The HTML of the article is not sanitized: like Readability.js, readerly removes
scripts but not everything that can run code. Sanitize it before showing it, and
also what comes out of its Markdown.

## Development

Needs [uv](https://docs.astral.sh/uv/).

    uv sync                              # create .venv with the dev tools
    uv run pre-commit install            # optional: run the checks on each commit
    uv run pre-commit run --all-files    # ruff and mypy
    uv run pytest

Two groups of tests are skipped until what they need is there. The conformance tests
use the 128 test pages of Readability.js, and the parity tests compare readerly with
Readability.js itself, in Node:

    uv run python tests/conformance/fetch.py
    (cd tests/parity && npm ci --ignore-scripts)

With both, `uv run pytest --cov -k "not hostile"` measures the coverage, which has to
be 95 % or more.

The benchmark that compares extractors is in [`bench/`](bench/README.md).

## License

Apache 2.0, like Readability.js. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
