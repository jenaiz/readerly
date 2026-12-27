# Guide

## Get the HTML

readerly does not download pages. It takes the HTML as text, so decode it first with the
encoding of the page. HTTP libraries usually do it for you:

```python
import httpx

from readerly import Readability

response = httpx.get("https://example.com/news/page.html", follow_redirects=True)
article = Readability(response.text, str(response.url)).parse()
```

Give the final address of the page, after the redirections: it is used to make the links
and images absolute. Without it, they stay as they are in the page.

If the content is made by scripts, the HTML of the server does not have it. Use a browser,
such as Playwright, and give readerly the HTML once the page has loaded.

## Is it an article?

`is_probably_readerable` is a quick check, good to decide whether to offer a reader view.
It can be wrong both ways, as in Firefox.

```python
from readerly import is_probably_readerable

if is_probably_readerable(html):
    ...
```

`parse()` returns `None` only if it finds no text at all. In a page that is not an
article, such as a home page or a product, it returns the best it finds, which can be very
little, or the menus of the page. With `use_whole_page=True`, in that case you get the page
without its menus, and `None` if it has only menus.

With `tidy_article=True` you get cleaner articles. It finds all the text of a short one that
is split in several boxes. And it leaves out the links to other pages that a short article
can get at its end, those such as "Skip to content", the breadcrumbs, the moving boxes of
breaking news, and what is left after the text, such as the copyright of the site. These
are guesses, from the names and the shape of the page, and can remove something of the
article: if you need the exact result of Readability.js, leave the option off.

The two options are independent, and can be on at the same time.

## Use the article

`content` is HTML and `text_content` is its text. The other
[fields](reference.md#readerly.Article) come from the metadata of the page, and can be
`None`.

**Sanitize the HTML before showing it.** For example, with
[nh3](https://github.com/messense/nh3):

```python
import nh3

safe = nh3.clean(article.content)
```

To get Markdown:

```python
from readerly import to_markdown

text = to_markdown(article.content)
```

## Choose the options

All are off by default, and then the result is the one of Readability.js.

| If you want… | use |
|---|---|
| something useful from pages that are not articles | `use_whole_page=True` |
| all the text of short articles, and nothing of what is around them | `tidy_article=True` |
| more images, if the HTML comes from the server | `find_lazy_images=True` |
| the headings of Wikipedia and similar sites | `unwrap_headings=True` |
| no tracking pixels | `skip_junk_images=True` |
| one copy of the images that come twice, for computers and phones | `skip_repeated_images=True` |
| the classes of the page, for your styles | `keep_classes=True` |
| shorter articles to be accepted at the first try | `char_threshold=200` |
| not to spend time on huge pages | `max_elems_to_parse=50_000` |

With `max_elems_to_parse`, a page with more elements raises `ValueError`.

## Many pages

Each `Readability` is for one page and one call to `parse()`. It works on the processor,
so to go faster use processes and not threads:

```python
from concurrent.futures import ProcessPoolExecutor


def extract(page: tuple[str, str]) -> str | None:
    html, url = page
    article = Readability(html, url).parse()
    return article.content if article else None


with ProcessPoolExecutor() as pool:
    results = list(pool.map(extract, pages))
```
