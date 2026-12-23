"""The options that Readability.js does not have."""

import re

import pytest

from readerly import Readability
from readerly._dom import Element
from readerly._improvements import (
    find_lazy_images,
    skip_junk_images,
    unwrap_headings,
    whole_page,
)
from readerly._parser import parse_document

TEXT = "Bees read the sun, and the scent of the hive, to find a way home again. "
LONG = f"<p>{TEXT * 9}</p>"


def body(html: str) -> Element:
    found = parse_document(f"<body>{html}</body>", "https://e.com/a/").body
    assert found is not None
    return found


def content(html: str, **options: bool) -> str:
    article = Readability(html, "https://e.com/a/", **options).parse()  # type: ignore[arg-type]
    return article.content if article else ""


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (
            f'<div class="mw-heading"><h2>Way</h2><span class="mw-editsection">'
            f"[<a href=e>edit</a>]</span></div><p>{TEXT * 2}</p>",
            f"<h2>Way</h2><p>{TEXT * 2}</p>",
        ),
        (
            f"<header><div><h3>Way</h3></div></header><p>{TEXT * 2}</p>",
            None,  # the inner box has nothing after it
        ),
        (f"<div><h2>Way</h2>more</div><p>{TEXT * 2}</p>", None),
        (f"<div><h2><a href=x>Way</a></h2></div><p>{TEXT * 2}</p>", None),
        (f"<div><img><h2>Way</h2></div><p>{TEXT * 2}</p>", None),
        ("<div><h2>Way</h2></div><p>Short</p>", None),
        ("<div><h2>Way</h2></div>", None),
    ],
)
def test_unwrap_headings(html: str, expected: str | None) -> None:
    article = body(html)
    before = article.innerHTML
    unwrap_headings(article)
    assert article.innerHTML == (before if expected is None else expected)


def test_headings_of_wikipedia() -> None:
    html = (
        f"<body><div>{LONG}<div class='mw-heading'><h2>Way</h2>"
        "<span class='mw-editsection'>[<a href=e>edit</a>]</span></div>"
        f"{LONG}</div></body>"
    )
    assert "<h2>" not in content(html)
    assert "<h2>Way</h2>" in content(html, unwrap_headings=True)


@pytest.mark.parametrize(
    ("image", "kept"),
    [
        ("<img src=a.jpg>", True),
        ("<img src=a.jpg width=1 height=1>", False),
        ("<img src=a.jpg style='width: 1px'>", False),
        ("<img src=a.jpg style='max-width: 1px'>", True),
        ("<img src=a.jpg width=600px height=50%>", True),
        ("<img src=/i/spacer.gif>", False),
        ("<img src=/i/1x1.png?a>", False),
        ("<img src=/pixels.png>", True),
        ("<img src='data:image/png;base64,/pixel/'>", True),
        ("<img>", True),
    ],
)
def test_skip_junk_images(image: str, kept: bool) -> None:
    article = body(f"<p>a</p><div><p>{image}</p></div>")
    skip_junk_images(article)
    # The boxes that are left empty go with the image.
    assert bool(article.getElementsByTagName("div")) is kept


def test_junk_images_are_removed_from_the_article() -> None:
    html = f"<body><div>{LONG}<p><img src=a/pixel.gif> b</p>{LONG}</div></body>"
    assert "pixel.gif" in content(html)
    assert "pixel.gif" not in content(html, skip_junk_images=True)


@pytest.mark.parametrize(
    ("image", "src"),
    [
        ('<img data-src="/image/1234?w=9">', "/image/1234?w=9"),
        ('<img src="data:image/gif;base64,R0" data-original="b/c">', "b/c"),
        ('<img src="/i/blank.gif" data-lazy-src="b.cms">', "b.cms"),
        ('<img src="a.jpg" data-src="b.jpg">', "a.jpg"),
        ('<img data-src="{url}">', None),
        ('<img data-src="data:image/gif;base64,R0">', None),
        ('<img data-srcset="b 1x, c 2x">', "b"),
        ("<img>", None),
    ],
)
def test_find_lazy_images(image: str, src: str | None) -> None:
    doc = parse_document(f"<body>{image}</body>")
    find_lazy_images(doc)
    assert doc.getElementsByTagName("img")[0].getAttribute("src") == src


def test_lazy_images_in_the_article() -> None:
    html = f"<body><div>{LONG}<p><img data-src=/image/7></p>{LONG}</div></body>"
    assert 'src="https://e.com/image/7"' in content(html, find_lazy_images=True)
    assert not re.search(r'\ssrc="', content(html))


PAGE = (
    "<body><nav><a href=1>Home</a></nav><div class=menu><p>Menu</p></div>"
    "<div class=product><h2>A hive</h2><table><tr><td>Weight</td><td>9 kg</td></tr>"
    "<tr><td>Wood</td><td>Pine and oak from the north</td></tr></table>"
    "<img src=hive.jpg alt=Hive><img src=logo.png alt=Logo><img src=x.jpg>"
    "<h3>Reviews</h3></div><div class=comments><p>A comment</p></div>"
    "<ul><li><a href=1>One link</a><li><a href=2>Two</a><li><a href=3>Three</a></ul>"
    "<footer>Footer</footer></body>"
)


def test_whole_page() -> None:
    page = whole_page(body(PAGE), None)
    assert " ".join(page.textContent.split()) == (
        "A hiveWeight9 kgWoodPine and oak from the north"
    )
    assert [i.getAttribute("src") for i in page.getElementsByTagName("img")] == [
        "hive.jpg"
    ]


def test_whole_page_keeps_the_images_of_the_article() -> None:
    page = whole_page(body("<p>a <img src=x.jpg></p>"), body("<img src=x.jpg>"))
    assert page.getElementsByTagName("img")


def test_use_whole_page_only_if_almost_nothing_is_found() -> None:
    specs = "".join(f"<tr><td>Part {i}</td><td>of wood</td></tr>" for i in range(60))
    specs = f"<div class=b><div><table>{specs}</table></div></div>"
    page = f"<body><div><div><div><p>{TEXT}</p></div></div></div>{specs}</body>"
    assert "Part 39" not in content(page)
    assert "Part 39" in content(page, use_whole_page=True)

    article = f"<body><div><div><div>{LONG}</div></div></div>{specs}</body>"
    assert content(article, use_whole_page=True) == content(article)
    assert content("<body></body>", use_whole_page=True) == ""
