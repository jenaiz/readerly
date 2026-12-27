"""The options that Readability.js does not have."""

import re
import time

import pytest

from readerly import Readability
from readerly._dom import Element
from readerly._improvements import (
    choose_page,
    find_lazy_images,
    remove_breadcrumbs,
    skip_junk_images,
    skip_repeated_images,
    text_of,
    trim_end,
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


HERO = "<img src='/i/hero_w{}_r1.{}_fpx43.jpg' alt=Hive width={}>"
WIDE, NARROW = HERO.format(960, 5, 960), HERO.format(520, 33, 520)


@pytest.mark.parametrize(
    ("html", "kept"),
    [
        # the copy for phones, as in spiegel.de
        (f"<picture>{WIDE}</picture><picture>{NARROW}</picture>", ["hero_w960"]),
        (f"<picture>{NARROW}</picture><picture>{WIDE}</picture>", ["hero_w960"]),
        ("<img src=/88x88/a.jpg><img src=/500x500/a.jpg>", ["500x500"]),
        ("<img src=a.jpg?w=900><img src=a.jpg?w=300>", ["w=900"]),
        ("<img src=a-w200.jpg><img src=a-w200.jpg>", ["a-w200"]),
        ("<img src=a.jpg width=300><img src=a.jpg width=300>", ["a.jpg"]),
        ("<img src=a_scaled.jpg width=9><img src=a.jpg>", ["a_scaled", "a.jpg"]),
        # not copies
        (f"{WIDE}<p>Text</p>{NARROW}", ["hero_w960", "hero_w520"]),
        ("<img src=a-w9.jpg><img src=b-w9.jpg>", ["a-w9", "b-w9"]),
        ("<img src=a-1.jpg><img src=a-2.jpg>", ["a-1", "a-2"]),
        ("<img src=a-28x.jpg><img src=a-29x.jpg>", ["a-28x", "a-29x"]),
        ("<img src=a-w90.jpg alt=A><img src=a-w80.jpg alt=B>", ["w90", "w80"]),
        ("<img src=smile.png><img src=smile.png>", ["smile", "smile"]),
        ("<img src=s.png width=20><img src=s.png width=20>", ["s.png", "s.png"]),
        ("<img src=data:,x><img src=data:,x><img><img>", ["data", "data"]),
    ],
)
def test_skip_repeated_images(html: str, kept: list[str]) -> None:
    article = body(html)
    skip_repeated_images(article)
    found = [i.getAttribute("src") for i in article.getElementsByTagName("img")]
    found = [src for src in found if src]
    assert len(found) == len(kept)
    assert all(name in str(src) for name, src in zip(kept, found, strict=True))
    if len(kept) == 1:
        assert len(article.getElementsByTagName("picture")) <= 1


def test_repeated_images_in_the_article() -> None:
    html = f"<body><div>{LONG}<p>{WIDE}</p><p>{NARROW}</p>{LONG}</div></body>"
    assert content(html).count("<img") == 2
    assert content(html, skip_repeated_images=True).count("<img") == 1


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


SUMMARY = f"<p>{TEXT * 2}</p>"
HINT = "Use the tab key, or the arrows, to move."
SECTIONS = "".join(f"<li><a href=/s{i}>Section {i}</a>" for i in range(30))
VIDEOS = "".join(f"<div><a href=/v{i}>Bees at work {i}</a></div>" for i in range(9))


def video_page(menu: str) -> str:
    """A short summary among menus and other videos, as in welt.de and bild.de."""
    return (
        f"<body><div id=app><p><a class=skip-link href=#main>Skip to content</a></p>"
        f"<div class=top>{menu}</div><main id=main><article><h2>A hive</h2>{SUMMARY}"
        f"<div class=more><h3>More videos</h3><!--[--><div>{VIDEOS}</div><!--]-->"
        "</div></article></main></div></body>"
    )


def words(html: str, **options: bool) -> str:
    article = Readability(html, "https://e.com/a/", **options).parse()  # type: ignore[arg-type]
    return " ".join(article.text_content.split()) if article else ""


@pytest.mark.parametrize(
    "menu",
    [
        f"<header><nav><p>{HINT}</p><ul>{SECTIONS}</ul></nav></header>",
        f"<div role=navigation><p>{HINT}</p><ul>{SECTIONS}</ul></div>",
        f"<div><ul role=menubar><li>{HINT}</li>{SECTIONS}</ul></div>",
        f"<nav><ol><li>{HINT}</li><li><a href=/>Home</a></li></ol></nav>",
    ],
)
def test_menus_are_not_an_article(menu: str) -> None:
    page = video_page(menu)
    found = words(page)  # as in Readability.js
    assert "Skip to content" in found
    assert HINT in found
    assert words(page, use_whole_page=True) == f"A hive{TEXT * 2}".strip()


def test_the_links_of_a_box_do_not_remove_the_page() -> None:
    whole = whole_page(body(video_page("")), None)
    assert " ".join(whole.textContent.split()) == f"A hive{TEXT * 2}".strip()


def test_a_page_with_only_menus_has_no_article() -> None:
    menu = f"<nav><ul><li>{HINT}</li>{SECTIONS}</ul></nav>"
    page = f"<body><div>{menu}</div></body>"
    assert HINT in words(page)
    assert Readability(page, use_whole_page=True).parse() is None

    # The rest is also something to leave out, but better than nothing.
    page = page.replace("</nav>", "</nav><p class=copyright>The company</p>")
    assert HINT in words(page)
    assert words(page, use_whole_page=True) == "The company"


def test_a_page_with_menus_and_an_image() -> None:
    menu = f"<nav><ul><li>{HINT}</li>{SECTIONS}</ul></nav>"
    page = f"<body><div>{menu}<p><img src=comic.png></p></div></body>"
    assert HINT in content(page)
    found = content(page, use_whole_page=True)
    assert "comic.png" in found
    assert HINT not in found


@pytest.mark.parametrize(
    "piece", ["<nav><a href=x>y</a></nav>", "<img src=a-100x100.jpg>"]
)
def test_the_options_in_hostile_pages(piece: str) -> None:
    page = f"<body>{SUMMARY}{piece * 10_000}</body>"
    started = time.process_time()
    content(
        page,
        use_whole_page=True,
        tidy_article=True,
        skip_repeated_images=True,
        skip_junk_images=True,
    )
    assert time.process_time() - started < 10


def test_an_article_keeps_its_table_of_contents() -> None:
    contents = "<nav><p>Contents of this page</p></nav>"
    page = f"<body><div>{contents}{LONG}{LONG}</div></body>"
    assert "Contents" in content(page)
    assert content(page, use_whole_page=True, tidy_article=True) == content(page)


def test_a_page_of_links_loses_only_its_menus() -> None:
    """The list of a forum: the links are what there is to read."""
    topics = "".join(f"<li><a href=/t{i}>Topic {i}</a>" for i in range(60))
    menu = f"<nav><ul><li>{HINT}</li>{SECTIONS}</ul></nav>"
    skip = "<a class=skip_link href=#main>Skip to content</a>"
    page = f"<body><div>{skip}{menu}<ul>{topics}</ul><p>Two here</p></div></body>"
    assert HINT in words(page)
    assert "Skip" in words(page)
    found = words(page, use_whole_page=True)
    assert "Topic 59" in found
    assert HINT not in found
    assert "Skip" not in found


def short_article(others: str) -> str:
    """The summary of a video and a box after it, as in bild.de."""
    return (
        f"<body><main><article><h2>A hive</h2><div><p>{TEXT * 4}</p></div>"
        f"<div class=recommendations><section><h3>More videos</h3>{others}</section>"
        f"</div></article></main></body>"
    )


def test_a_short_article_without_the_links_to_others() -> None:
    others = "".join(
        f"<div><a href=/v{i}><img src={i}.jpg><h4>Another, number {i}</h4></a></div>"
        for i in range(10)
    )
    page = short_article(others)
    assert "number 9" in words(page)  # as in Readability.js
    found = content(page, tidy_article=True)
    assert "way home" in found
    assert "More videos" not in found
    assert "<img" not in found


def test_a_short_article_keeps_the_text_of_later_attempts() -> None:
    others = "".join(
        f"<div><a href=/v{i}><img src={i}.jpg>Bee {i}</a> {TEXT}</div>"
        for i in range(5)
    )
    page = short_article(others)
    assert "Bee 4" in words(page)
    assert words(page, use_whole_page=True, tidy_article=True) == words(page)


def test_a_short_list_keeps_its_links() -> None:
    """Without a paragraph to read, the links are what there is."""
    links = "".join(f"<div><a href=/t{i}>Topic number {i}</a></div>" for i in range(40))
    page = f"<body><main><p>All topics</p><div>{links}</div></main></body>"
    assert "number 39" in words(page)
    assert "number 39" in words(page, use_whole_page=True, tidy_article=True)


FIRST = (
    "The hive is near the old mill, not far from the river. Nobody had seen so many "
    "bees there since the summer in which the bridge was built."
)
REST = (
    "The keeper, who has looked after them for years, says that the winter was mild, "
    "that the lime trees bloomed early, and that the honey, the first of the year, "
    "will be ready in June. The village, the school, the mill and the inn will have "
    "some. Last year there was none, because the rain did not stop until August, and "
    "the bees stayed at home. This time they leave in the morning, one after the "
    "other, look for flowers in the fields, and come back at noon with the first "
    "pollen of the day. The others wait for them at the door, and then all is quiet."
)


def split_article(box: str, kind: str = "data-area=text data-pos=9") -> str:
    """The first paragraph and the others in two boxes, as in the short news of
    spiegel.de.
    """
    rest = f"<div {kind}><div><p>{REST}</p></div></div>"
    return f"<body><main><div>{box}<section></section>{rest}</div></main></body>"


@pytest.mark.parametrize("kind", ["class=text", "data-area=text data-pos=2"])
def test_a_short_article_split_in_boxes(kind: str) -> None:
    box = f"<div {kind}><div><p>{FIRST}</p></div></div>"
    page = split_article(box, kind.replace("2", "9"))
    assert words(page, tidy_article=True) == FIRST + REST
    if "data" in kind:  # the same class is enough for Readability.js
        assert words(page) == REST


@pytest.mark.parametrize(
    "box",
    [
        f"<div data-area=notice><div><p>{FIRST}</p></div></div>",
        f"<div class=note data-area=text><div><p>{FIRST}</p></div></div>",
        f"<section data-area=text><p>{FIRST} So it was, they say, and so it is.</p>"
        "</section>",
        f"<div data-area=text><div><p>{FIRST}</p></div><ul><li>{FIRST}</ul></div>",
        "<div data-area=text><div><p>Photo: the mill, the bridge and the school</p>"
        "</div></div>",
    ],
    ids=["kind", "class", "tag", "list", "short"],
)
def test_a_box_that_is_not_more_text(box: str) -> None:
    page = split_article(box)
    assert words(page) == REST
    assert words(page, use_whole_page=True, tidy_article=True) == REST


def test_two_boxes_without_a_name_are_not_joined() -> None:
    """The other one can be a notice about cookies."""
    page = split_article(f"<div><div><p>{FIRST}</p></div></div>", kind="")
    assert words(page, use_whole_page=True, tidy_article=True) == words(page) == REST


SKIP = "Skip the player and go on with the article"


@pytest.mark.parametrize(
    ("link", "kept"),
    [
        (f"<a class='skip-content skip-content--link' href=#end>{SKIP}</a>", False),
        (f"<a id=in-content-skip-link-target href=#end>{SKIP}</a>", False),
        (f"<a class=skiptocontent href=#end>{SKIP}</a>", False),
        (f"<a class=screen-reader-shortcut href=#end>{SKIP}</a>", False),
        (f"<a class=skip-content href=/skip>{SKIP}</a>", True),
        (f"<a class=note href=#end>{SKIP}</a>", True),
    ],
)
def test_links_to_skip_a_part(link: str, kept: bool) -> None:
    page = f"<body><article><p>{link}</p>{LONG}{LONG}</article></body>"
    assert "Skip" in words(page)
    assert ("Skip" in words(page, tidy_article=True)) is kept


def test_a_page_with_only_a_link_to_skip() -> None:
    page = "<body><p><a class=skip-link href=#end>Skip to the end</a></p></body>"
    assert "Skip" in words(page)
    assert Readability(page, tidy_article=True).parse() is None


HOME = "<a href=/>Home</a> <a href=/sport>Sport</a>"


def test_an_article_without_its_breadcrumbs() -> None:
    path = f"<nav class=c-breadcrumb><h6>Path</h6><ol><li>{HOME}</li></ol></nav>"
    page = f"<body><main>{path}<div>{LONG}</div><div>{LONG}</div></main></body>"
    assert "Path" in words(page)
    found = words(page, tidy_article=True)
    assert "Path" not in found
    assert "Sport" not in found
    assert found in words(page)


@pytest.mark.parametrize(
    ("path", "kept"),
    [
        (f"<div aria-label=Breadcrumb><h6>Path</h6>{HOME}</div>", False),
        (f"<ul id=bread_crumbs><li>Path</li><li>{HOME}</li></ul>", False),
        ("<div class=breadcrumb><h2>Path</h2></div>", True),
        (f"<div class=breadcrumbs>Path {HOME}{LONG}</div>", True),
        (f"<div class=crumbs>Path {HOME}</div>", True),
    ],
)
def test_what_is_a_breadcrumb(path: str, kept: bool) -> None:
    article = body(f"<div>{path}<p>{TEXT}</p></div>")
    remove_breadcrumbs(article)
    assert ("Path" in text_of(article)) is kept


NEWS = "A bee has found the way home this morning"
TICKER = (
    "<section class=red><a href=/bee><div><span>Breaking</span><span>News</span></div>"
    f"<div><div>{f'<p><span>+++</span>{NEWS}</p>' * 10}</div></div></a></section>"
)


def test_use_whole_page_does_not_change_an_article() -> None:
    path = f"<nav class=breadcrumb><ol><li>{HOME}</li></ol></nav>"
    end = "<h3>Subscribe</h3><hr>"
    page = f"<body>{TICKER}<article>{path}{LONG}{LONG}{end}</article></body>"
    assert content(page, use_whole_page=True) == content(page)
    assert content(page, tidy_article=True) != content(page)


@pytest.mark.parametrize("text", [SUMMARY, f"<p>{TEXT}</p>", LONG + LONG])
def test_an_article_without_the_ticker(text: str) -> None:
    page = f"<body><div>{TICKER}<main><article>{text}</article></main></div></body>"
    found = words(page, tidy_article=True)
    assert NEWS not in found
    assert "Breaking" not in found
    assert TEXT.split(".")[0].strip() in found


def test_what_is_repeated_in_an_article_stays() -> None:
    refrain = f"<p>{NEWS}</p>" * 3
    page = f"<body><article>{LONG}{refrain}{LONG}</article></body>"
    assert words(page, use_whole_page=True, tidy_article=True).count(NEWS) == 3
    images = f"<div><p>{NEWS}<img src=a.jpg></p>{refrain}</div>"
    page = f"<body><article>{LONG}{images}{LONG}</article></body>"
    assert words(page, use_whole_page=True, tidy_article=True).count(NEWS) == 4


TEASERS = "".join(
    f"<article><a href=/c{i}><img src=c{i}.jpg alt=c></a><a href=/c{i}>Column {i}</a>"
    f"<span>by Bee</span><h5><a href=/c{i}/t>The title of the column {i}</a></h5>"
    "</article>"
    for i in range(3)
)


@pytest.mark.parametrize(
    "end",
    [
        "<hr>",
        "<h3>Subscribe to read</h3><section><h5>The comments</h5></section>",
        "<div class=c-copyright>©<div>The company. All rights reserved.</div></div>",
        "<p class=copyright>The company. All rights reserved.</p><hr>",
        f"<section><h4>Columns</h4><div>{TEASERS}</div><a href=/c>All</a></section>",
    ],
)
def test_the_end_of_an_article(end: str) -> None:
    page = f"<body><article><div>{LONG}{LONG}</div>{end}</article></body>"
    article = body(f"<div><div>{LONG}{LONG}</div>{end}</div>")
    trim_end(article)
    assert article.innerHTML == f"<div><div>{LONG}{LONG}</div></div>"
    found = content(page, tidy_article=True)
    assert "<hr" not in found
    assert "Column" not in found
    assert "company" not in found


@pytest.mark.parametrize(
    "end",
    [
        "<h2>Drawings</h2><img src=a.jpg>",
        f"<h2>{TEXT}</h2>",
        "<figure><img src=a.jpg><p class=copyright>Jane Doe</p></figure>",
        "<h2>See also</h2><ul><li><a href=/1>One</a><li><a href=/2>Two</a></ul>",
        f"<div><h4>All</h4><table><tr><td>{TEASERS}</table></div>",
    ],
)
def test_the_end_that_is_of_the_article(end: str) -> None:
    article = body(f"<div><div>{LONG}</div>{end}</div>")
    before = article.innerHTML
    trim_end(article)
    assert article.innerHTML == before


PROGRAMME = (
    "<h2>Friday</h2><h3>10:00 Opening, main hall</h3><h3>11:00 The bees</h3>"
    "<h3>12:00 Lunch</h3>"
)
READ = "<h3><a href=/1>A walk to the sea</a></h3><h3><a href=/2>Why bees dance</a></h3>"


@pytest.mark.parametrize(
    "piece",
    [
        f"<div class=chorus>{f'<p>{NEWS}</p>' * 3}<p>Oh, my love</p></div>",
        f"<ul>{'<li>10 push-ups, then rest 30 seconds</li>' * 3}</ul>",
        f"<section id=breadcrumb><h2>Breadcrumb</h2><p>{FIRST} <a href=/n>See the "
        "navigation of the site</a>.</p></section>",
        PROGRAMME,
        "<h3>Enjoy your meal!</h3>",
        "<h3>\u8c22\u8c22\u5927\u5bb6\u7684\u9605\u8bfb\u3002</h3>",
        "<section id=copyright><h2>2. Copyright</h2><p>The texts and the photos belong "
        "to their authors, and all rights are reserved.</p></section>",
        "<div><img src=mill.jpg><p class=image-copyright>\u00a9 Jane Doe</p></div>",
        f"<section><h2>What I have read this week</h2>{READ}<h3><a href=/3>The mill of "
        "the river</a></h3></section>",
    ],
    ids=[
        "chorus",
        "exercises",
        "section named breadcrumb",
        "programme",
        "last words",
        "last words in Chinese",
        "section about copyright",
        "credit of an image",
        "links of the author",
    ],
)
def test_what_an_article_has_stays(piece: str) -> None:
    """The names and shapes that the rules look for, in a text that has them itself."""
    page = f"<body><article>{LONG}{LONG}{piece}</article></body>"
    assert content(page, use_whole_page=True, tidy_article=True) == content(page)


def test_an_article_in_a_box_named_breadcrumbs() -> None:
    page = (
        "<body><header><a href=/>Home</a></header><div class='content has-breadcrumbs'>"
        f"<h1>Road closed</h1><p>{FIRST} Please use the <a href=/map>road of the "
        "north</a>.</p></div></body>"
    )
    assert "old mill" in words(page, use_whole_page=True, tidy_article=True)


def test_a_short_notice_keeps_its_documents() -> None:
    files = "".join(f"<li><a href=/{i}.pdf>Annex number {i}</a>" for i in range(6))
    box = f"<div class=related-documents><h2>Documents</h2><ul>{files}</ul></div>"
    page = f"<body><article><p>{FIRST} {FIRST}</p>{box}</article></body>"
    assert "Annex number 5" in words(page)
    assert words(page, use_whole_page=True, tidy_article=True) == words(page)


def test_a_short_article_with_a_pager_keeps_its_video() -> None:
    video = "<iframe src=https://www.youtube.com/embed/bees></iframe>"
    pager = "<nav><a href=/1>The one before</a> <a href=/2>The next one</a></nav>"
    other = "<iframe src=https://ads.example/1></iframe>"
    text = f"<p>{FIRST}</p>{video}<p>{FIRST}</p>{pager}"
    page = f"<body><article>{text}</article>{other}</body>"
    found = content(page, use_whole_page=True)
    assert "embed/bees" in found
    assert "ads.example" not in found
    assert "The next one" not in found


def test_breadcrumbs_do_not_hide_that_the_text_is_missing() -> None:
    """A title and a date with the path of the page, as in the videos of bild.de. What
    tells that it is not the article is the path.
    """
    path = f"<nav aria-label=Breadcrumb><ol><li>{HOME}</li></ol></nav>"
    title = "<h2>The bees are back at the old mill</h2><time>06.08.2026 - 10:53</time>"
    whole = body(f"{title}<p>{FIRST}</p>")
    assert choose_page(body(path + title), whole, 500) is whole
    assert choose_page(article := body(title), whole, 500) is article


def test_the_menu_of_a_restaurant() -> None:
    dishes = ("Soup of the day", "Grilled trout", "Apple cake", "Coffee")
    links = "".join(f"<li><a href=/{i}>{dish}</a>" for i, dish in enumerate(dishes))
    page = f"<body><h1>The Old Mill</h1><ul class=lunch-menu>{links}</ul></body>"
    assert "Grilled trout" in words(page, use_whole_page=True, tidy_article=True)


@pytest.mark.parametrize(
    "sources",
    [
        [f"/images?q=tbn:{name}" for name in ("Qaaa", "Rbbb", "Sccc")],
        [f"/thumb.php?h={name}" for name in ("a81bc", "77e0d")],
        [f"/sales-w{week}.png" for week in (10, 11, 12)],
        ["/rug-120x180.jpg", "/rug-160x160.jpg", "/rug-300x200.jpg"],
    ],
    ids=["query", "hash", "week", "shape"],
)
def test_images_that_are_not_repeated(sources: list[str]) -> None:
    images = "".join(f'<img src="{source}">' for source in sources)
    page = f"<body><article>{LONG}<p>{images}</p>{LONG}</article></body>"
    assert content(page, skip_repeated_images=True).count("<img") == len(sources)


def test_the_end_before_a_tracking_pixel() -> None:
    pixel = "<hr><p><img src=t.gif width=1 height=1></p>"
    page = f"<body><article><div>{LONG}{LONG}{pixel}</div></article></body>"
    assert "<hr" in content(page)
    assert "<hr" not in content(page, tidy_article=True, skip_junk_images=True)


def test_an_article_is_never_left_empty() -> None:
    for page in ("<h2>Closed</h2>", "<div class=copyright>The company</div>", "<hr>"):
        article = body(page)
        trim_end(article)
        assert text_of(article) == text_of(body(page))
    trim_end(body(""))


def test_a_piece_of_a_menu_is_not_an_article() -> None:
    """As in bild.de, when a page has lost its article."""
    links = "".join(f"<li><a href=/{i}>Section {i}</a></li>" for i in range(5))
    menu = f"<header><nav><div class=util><ul class=nav-list>{links}</ul></div></nav>"
    page = f"<body>{menu}</header><main><time>21.08.2026</time></main></body>"
    assert "Section 4" in words(page)
    assert words(page, use_whole_page=True) == "21.08.2026"


@pytest.mark.parametrize(
    "pieces",
    [
        f"<p>{NEWS}</p>" * 10_000,
        "<h3>More</h3><hr>" * 10_000,
        "<ul class=breadcrumb><li><a href=/>Home</a></ul>" * 10_000,
        f"<div><p>{NEWS}</p>" * 300,
        f"<div class=text><div><p>{FIRST}</p></div></div>" * 5_000,
    ],
    ids=["ticker", "end", "breadcrumbs", "nested", "boxes"],
)
def test_the_edges_of_hostile_pages(pieces: str) -> None:
    started = time.process_time()
    content(f"<body>{SUMMARY}{pieces}</body>", use_whole_page=True, tidy_article=True)
    assert time.process_time() - started < 10
