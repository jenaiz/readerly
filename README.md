# readerly

[![CI](https://github.com/jenaiz/readerly/actions/workflows/ci.yml/badge.svg)](https://github.com/jenaiz/readerly/actions/workflows/ci.yml)

readerly extracts the main content of a web page: the article, without the menus, the
ads and the rest. It is a Python port of Mozilla's
[Readability.js](https://github.com/mozilla/readability), the library behind the reader
view of Firefox.

- **The same result as Readability.js 0.6.0**: it passes its 128 test pages, and gives
  exactly the same in 1176 of the 1180 pages of two other collections.
- **Pure Python** on top of [lxml](https://lxml.de), its only dependency. No Node.
- **Typed**, for Python 3.11 or later, on Linux, macOS and Windows.
- **A few extras**, off by default: [better results](#beyond-readabilityjs) in some
  pages, and Markdown.

It was born for the reader mode of [bukios.com](https://bukios.com).

## Installation

    pip install readerly

## Usage

```python
from readerly import Readability

article = Readability(html, "https://example.com/news/page.html").parse()
if article is not None:
    print(article.title, article.byline, article.published_time)
    print(article.content)  # HTML
    print(article.text_content)
```

readerly does not download pages: give it the HTML as text, already decoded. The address
is optional, and makes the links and images of the article absolute.

`parse()` returns `None` if there is nothing to extract. To know quickly if a page looks
like an article, without extracting it:

```python
from readerly import is_probably_readerable

is_probably_readerable(html)
```

The options of Readability.js are there, with Python's names, such as `char_threshold` or
`classes_to_preserve`. The
[reference](https://github.com/jenaiz/readerly/blob/main/docs/reference.md) has them all.

> **Sanitize the result before showing it.** Like Readability.js, readerly removes
> scripts, but not everything that can run code in a browser. That goes for the Markdown
> too.

## Beyond Readability.js

By default the result is the one of Readability.js. These options improve on it:

```python
article = Readability(
    html,
    url,
    use_whole_page=True,  # if it is not an article, the page without its menus
    tidy_article=True,  # all of a short article, and not what is around it
    find_lazy_images=True,  # find more of the images that load with a script
    unwrap_headings=True,  # keep the headings of Wikipedia and others
    skip_junk_images=True,  # remove tracking pixels and spacers
    skip_repeated_images=True,  # keep one of the copies for several screens
).parse()
```

With the six on, the F1 score of the text goes up by 0.010 on average, between 0.008 and
0.012 in six samples of 1000 pages. It is a small gain because most pages do not change:
it comes above all from those that are not articles. In some samples the images were
slightly less precise, and each page takes about 16 ms more. The
[benchmark](https://github.com/jenaiz/readerly/blob/main/bench/README.md#options-of-readerly)
says what each option gives and costs.

The article can also be Markdown:

```python
from readerly import to_markdown

to_markdown(article.content)
```

## How good is it

The F1 score of the text, on the articles of two public collections, and the images of
the article that are kept:

| | Zyte | WebMainBench | images |
|---|---|---|---|
| **readerly** | 0.958 | 0.855 | 79 % |
| Readability.js 0.6.0 | 0.952 | 0.855 | 79 % |
| Defuddle 0.19.13 | — | 0.826 | 67 % |
| readability-python 0.5.0 | 0.889* | 0.800 | 0 % |
| readability-lxml 0.8.1 | 0.914 | 0.759 | 49 % |
| trafilatura 2.0.0 | 0.950* | 0.753 | 42 % |

\* On all the pages of the collection, and not only the articles.

It is ahead of Readability.js in Zyte only because jsdom, which runs Readability.js in
these tests, fails on one page. How it was measured, and how long each one takes, is in
the [benchmark](https://github.com/jenaiz/readerly/blob/main/bench/README.md).

## Differences with Readability.js

- The options and fields have Python's names: `textContent` is `text_content`.
- It takes HTML, and not the document of a browser.
- lxml does not repair broken HTML exactly like a browser. In 202 pages taken as servers
  send them, 186 gave the same result, and the text of the others was almost the same.

The [notes on upstream](https://github.com/jenaiz/readerly/blob/main/docs/upstream.md)
list the known differences, and how new versions are ported.

## Contributing

See [CONTRIBUTING](https://github.com/jenaiz/readerly/blob/main/CONTRIBUTING.md), and
[SECURITY](https://github.com/jenaiz/readerly/blob/main/SECURITY.md) for vulnerabilities.

## License

[Apache 2.0](https://github.com/jenaiz/readerly/blob/main/LICENSE), like Readability.js.
The [NOTICE](https://github.com/jenaiz/readerly/blob/main/NOTICE) credits Arc90 and
Mozilla.
