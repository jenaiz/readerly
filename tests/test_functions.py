"""The functions of Readability.js, one by one."""

import re

import pytest

from readerly import Readability
from readerly._dom import Element

TEXT = "Bees read the sun and the scent of the hive to find a way home again"


def reader(html: str, url: str = "https://e.com/a/") -> Readability:
    return Readability(html, url)


def first(r: Readability, name: str) -> Element:
    return r._doc.getElementsByTagName(name)[0]


def content(r: Readability) -> str:
    assert r._doc.body is not None
    return r._doc.body.innerHTML


# Titles


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("How the bees find home | The Journal", "How the bees find home"),
        # What is left has to have more than four words.
        ("How bees find home | The Journal", "How bees find home | The Journal"),
        ("The Journal » How bees find home", "The Journal » How bees find home"),
        ("News - How bees find their home", "How bees find their home"),
        ("A long first part - with more - Site", "A long first part - with more"),
        ("The Journal: how bees find their home", "how bees find their home"),
        ("The Journal: bees", "The Journal: bees"),
        (
            "One two three four five six: a b c d",
            "One two three four five six: a b c d",
        ),
        ("Bees", "Bees"),
        ("", ""),
    ],
)
def test_get_article_title(title: str, expected: str) -> None:
    assert reader(f"<title>{title}</title>")._getArticleTitle() == expected


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<title>Site: a b c d</title><h1>Site: a b c d</h1>", "Site: a b c d"),
        (
            "<title>Bees</title><h1>How the bees find  home</h1>",
            "How the bees find home",
        ),
        ("<title>Bees</title><h1>A b c d e f</h1><h1>B</h1>", "Bees"),
        ("<h1>How the bees find their home</h1>", "How the bees find their home"),
    ],
)
def test_article_title_and_headings(html: str, expected: str) -> None:
    assert reader(html)._getArticleTitle() == expected


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("Bees find home", "bees FIND home!", 1),
        ("Bees find home", "wasps", 0),
        ("Bees find home", "", 0),
        ("one two", "one six", 1 - 3 / 7),
    ],
)
def test_text_similarity(a: str, b: str, expected: float) -> None:
    assert reader("")._textSimilarity(a, b) == pytest.approx(expected)


# Metadata


def metadata(html: str) -> dict[str, str | None]:
    r = reader(html)
    return r._getArticleMetadata(r._getJSONLD(r._doc))


@pytest.mark.parametrize(
    ("meta", "field", "expected"),
    [
        ('name="author" content=" Ada "', "byline", "Ada"),
        ('name="DC.Creator" content="Ada"', "byline", "Ada"),
        ('name="parsely-author" content="Ada"', "byline", "Ada"),
        ('property="article:author" content="Ada"', "byline", "Ada"),
        ('property="article:author" content="https://e.com/ada"', "byline", None),
        ('property="dc:title og:title" content="T"', "title", "T"),
        ('name="weibo:article:title" content="T"', "title", "T"),
        ('property="og : description" content="&amp;lt;D&amp;#x41;"', "excerpt", "<DA"),
        ('name="twitter:description" content="D"', "excerpt", "D"),
        ('property="og:site_name" content="S"', "siteName", "S"),
        ('property="article:published_time" content="2026"', "publishedTime", "2026"),
        ('name="parsely-pub-date" content="2026"', "publishedTime", "2026"),
        ('name="author"', "byline", None),
        ('name="other" content="x"', "excerpt", None),
    ],
)
def test_metadata_of_meta_elements(meta: str, field: str, expected: str | None) -> None:
    assert metadata(f"<title>Title</title><meta {meta}>")[field] == expected


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ('"name":"N","author":{"name":" Ada "}', {"title": "N", "byline": "Ada"}),
        ('"headline":" H "', {"title": "H"}),
        (
            '"name":"Site","headline":"How bees find home"',
            {"title": "How bees find home"},
        ),
        ('"name":"Name","headline":"Other"', {"title": "Name"}),
        ('"author":[{"name":"Ada"},{},null,{"name":"Bo"}]', {"byline": "Ada, Bo"}),
        ('"author":[{},{"name":"Bo"}]', {}),
        ('"author":"Ada"', {}),
        ('"description":" D "', {"excerpt": "D"}),
        ('"publisher":{"name":"P"}', {"siteName": "P"}),
        ('"datePublished":"2026"', {"datePublished": "2026"}),
    ],
)
def test_json_ld(data: str, expected: dict[str, str]) -> None:
    article = f'{{"@context":"https://schema.org/","@type":"NewsArticle",{data}}}'
    context = '{"@context":{"@vocab":"http://schema.org"},"@graph":[{"@type":"Person"},'
    for text in (
        article,
        f'[{{"@type":"Person"}},{article}]',
        f"{context}{article}]}}",
        f"<![CDATA[{article}]]>",
    ):
        r = reader(
            "<title>How bees find home</title>"
            f'<script type="application/ld+json">{text}</script>'
        )
        assert r._getJSONLD(r._doc) == expected


@pytest.mark.parametrize(
    "text",
    [
        '{"@context":"https://other.org","@type":"Article","name":"N"}',
        '{"@context":"https://schema.org","@type":"Person","name":"N"}',
        '{"@context":"https://schema.org","@graph":[]}',
        '[{"@type":"Person"}]',
    ],
)
def test_json_ld_of_other_things(text: str) -> None:
    r = reader(f'<script type="application/ld+json">{text}</script>')
    assert r._getJSONLD(r._doc) == {}


def test_unescape_html_entities() -> None:
    unescape = reader("")._unescapeHtmlEntities
    assert unescape("&lt;&#65;&#x42;&quot;&apos;&amp;gt;") == "<AB\"'>"[:-1] + "&gt;"
    assert unescape("&#0;&#xD800;&#x110000;&#99999999999;&nbsp;") == "\ufffd" * 4 + (
        "&nbsp;"
    )
    assert unescape(None) is None


# Scores


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<div></div>", 5),
        ("<blockquote></blockquote>", 3),
        ("<ul></ul>", -3),
        ("<h2></h2>", -5),
        ("<section></section>", 0),
        ('<div class="article"></div>', 30),
        ('<div class="sidebar" id="footer"></div>', -45),
        ('<section class="article sidebar"></section>', 0),
        ('<section id="hid"></section>', -25),
    ],
)
def test_initialize_node(html: str, expected: int) -> None:
    r = reader(f"<body>{html}")
    assert r._doc.body is not None
    node = r._doc.body.children[0]
    assert r._initializeNode(node) == node.contentScore == expected


def test_class_weight_without_its_flag() -> None:
    r = reader('<div class="article">')
    r._removeFlag(r.FLAG_WEIGHT_CLASSES)
    assert r._getClassWeight(first(r, "div")) == 0


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<p></p>", 0),
        ("<p>12345 7890</p>", 0),
        ("<p>12345<a href=x>67890</a></p>", 0.5),
        ("<p>12345<a href=#x>67890</a></p>", 0.15),
        ("<p>12345<a href=#>67890</a></p>", 0.5),
        ("<p> 1   2 <a> 3  4 </a> </p>", 3 / 7),
    ],
)
def test_link_density(html: str, expected: float) -> None:
    r = reader(html)
    assert r._getLinkDensity(first(r, "p")) == pytest.approx(expected)


def test_text_density() -> None:
    r = reader("<div>12345<h2>67890</h2></div>")
    assert r._getTextDensity(first(r, "div"), ["h2", "h3"]) == 0.5
    assert r._getTextDensity(first(r, "h2"), ["h2"]) == 0


# Visibility


@pytest.mark.parametrize(
    ("attributes", "expected"),
    [
        ("", True),
        ("style='display:none'", False),
        ("style='visibility:hidden'", False),
        ("hidden", False),
        ("aria-hidden=true", False),
        ("aria-hidden=false", True),
        ("aria-hidden=true class='x fallback-image'", True),
    ],
)
def test_is_probably_visible(attributes: str, expected: bool) -> None:
    r = reader(f"<p {attributes}>")
    assert r._isProbablyVisible(first(r, "p")) is expected


# Cleaning


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("a<br>b", "a<br>b"),
        (
            "<div>a<br> <br><br>b <i>c</i><br>d</div>",
            "<div>a<p> b <i>c</i><br>d</p></div>",
        ),
        ("<p>a<br><br>b</p>", "<div>a<p>b</p></div>"),
        ("a<br><br>b <br><div>c</div>", "a<p>b </p><div>c</div>"),
        ("a<br><br>b<br><br>c", "a<p>b</p><p>c</p>"),
    ],
)
def test_replace_brs(html: str, expected: str) -> None:
    r = reader(f"<body>{html}</body>")
    r._prepDocument()
    assert content(r) == expected


def test_prep_document_removes_styles_and_fonts() -> None:
    r = reader("<body><style>a</style><font size=1>b</font></body>")
    r._prepDocument()
    assert content(r) == '<span size="1">b</span>'


@pytest.mark.parametrize(
    ("html", "kept"),
    [
        (f"<div><p>{TEXT}</p></div>", True),
        (f'<div class="sidebar"><p>{TEXT}</p></div>', False),
        (f"<div><p>{'a, ' * 12}</p><a href=x>{TEXT * 3}</a></div>", True),
        (f"<div><p>{TEXT}</p><a href=x>{TEXT}</a></div>", False),
        (f'<div class="article"><p>{TEXT}</p><a href=x>{TEXT[:40]}</a></div>', True),
        (f'<div class="article"><p>{TEXT}</p><a href=x>{TEXT * 2}</a></div>', False),
        ("<div>Advertisement</div>", False),
        ("<div>Loading...</div>", False),
        (f"<div>{TEXT}</div>", False),
        (f"<div><p>{TEXT}</p><input><input></div>", False),
        (f"<div><p>{TEXT}</p><img><img><img></div>", False),
        (f"<figure><div><p>{TEXT}</p><img><img><img></div></figure>", True),
        (f"<code><div><a>{TEXT}</a></div></code>", True),
        (f"<div><p>{TEXT}{TEXT}</p><iframe></iframe></div>", True),
        (f"<div><p>{TEXT}</p><iframe></iframe></div>", False),
        (f"<div><p>{TEXT}</p><iframe></iframe><embed></div>", False),
        ("<div><iframe src='//www.youtube.com/embed/1'></iframe></div>", True),
        ("<div><a href=x>More</a></div>", False),
        (f"<div><ul>{'<li>one two' * 120}</ul></div>", True),
        (f"<div>{'<li>x</li>' * 120}<p>{TEXT * 9}</p></div>", False),
        ("<div><table summary=x><tr><td>1</table></div>", True),
    ],
)
def test_clean_conditionally(html: str, kept: bool) -> None:
    r = reader(f"<body>{html}</body>")
    body = r._doc.body
    assert body is not None
    r._markDataTables(body)
    r._cleanConditionally(body, "div")
    assert bool(body.getElementsByTagName("div")) is kept


def test_clean_conditionally_without_its_flag() -> None:
    r = reader('<body><div class="sidebar"></div></body>')
    r._removeFlag(r.FLAG_CLEAN_CONDITIONALLY)
    assert r._doc.body is not None
    r._cleanConditionally(r._doc.body, "div")
    assert first(r, "div")


@pytest.mark.parametrize(
    ("items", "kept"),
    [
        ("<li><img></li><li><img></li>", True),
        ("<li><img></li><li><img></li><li>text</li>", False),
        ("<li><img><b></b></li><li><img></li>", False),
    ],
)
def test_lists_of_images(items: str, kept: bool) -> None:
    r = reader(f"<body><ul>{items}</ul></body>")
    assert r._doc.body is not None
    r._cleanConditionally(r._doc.body, "ul")
    assert bool(r._doc.getElementsByTagName("ul")) is kept


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ("<table role=presentation><th>", False),
        ("<table datatable=0><th>", False),
        ("<table summary=x>", True),
        ("<table><caption>x</caption>", True),
        ("<table><caption></caption>", False),
        ("<table><tr><th>x", True),
        ("<table><tr><td><table></table>", False),
        ("<table>" + "<tr><td>x" * 20, False),
        ("<table>" + "<tr><td>x<td>y" * 5, False),
        ("<table>" + "<tr><td>x<td>y" * 6, True),
        ("<table>" + "<tr><td>x<td>y" * 10, True),
        ("<table>" + "<tr><td colspan=4>x<td colspan=no>y" * 2, True),
        ("<table>" + "<tr rowspan=5><td>x<td>y" * 2, True),
    ],
)
def test_mark_data_tables(table: str, expected: bool) -> None:
    r = reader(f"<body>{table}")
    assert r._doc.body is not None
    r._markDataTables(r._doc.body)
    assert first(r, "table").isDataTable is expected


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ('<img src="a.jpg" data-src="b.jpg">', '<img src="a.jpg" data-src="b.jpg">'),
        ('<img data-src="b.jpg">', '<img data-src="b.jpg" src="b.jpg">'),
        ('<img alt="b.jpg">', '<img alt="b.jpg">'),
        ('<img data-s="b.jpg 1x">', '<img data-s="b.jpg 1x" srcset="b.jpg 1x">'),
        (
            '<img class="lazy" src="a.gif" data-src="b.png">',
            '<img class="lazy" src="b.png" data-src="b.png">',
        ),
        (
            '<img src="data:image/gif;base64,R0" data-src="b.png">',
            '<img data-src="b.png" src="b.png">',
        ),
        (
            '<img src="data:image/svg+xml;base64,R0" data-src="b.png">',
            '<img src="data:image/svg+xml;base64,R0" data-src="b.png">',
        ),
        (
            '<img src="data:image/gif;base64,R0" data-src="b">',
            '<img src="data:image/gif;base64,R0" data-src="b">',
        ),
        (
            '<figure data-src="b.webp"></figure>',
            '<figure data-src="b.webp"><img src="b.webp"></figure>',
        ),
        (
            '<figure data-src="b.webp"><img src="a"></figure>',
            '<figure data-src="b.webp"><img src="a"></figure>',
        ),
    ],
)
def test_fix_lazy_images(html: str, expected: str) -> None:
    r = reader(f"<body>{html}</body>")
    assert r._doc.body is not None
    r._fixLazyImages(r._doc.body)
    assert content(r) == expected


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (
            '<img src="s.gif" alt="x" data-x="a.jpg">'
            '<noscript><img src="b.jpg"></noscript>',
            '<img src="b.jpg" data-old-src="s.gif" data-x="a.jpg">',
        ),
        (
            '<p><img src="b.jpg"></p><noscript><img src="b.jpg"></noscript>',
            '<img src="b.jpg">',
        ),
        ('<img alt="x"><noscript><img src="b.jpg"></noscript>', ""),
        ('<img src="a"><noscript><img src="b">text</noscript>', '<img src="a">'),
    ],
)
def test_unwrap_noscript_images(html: str, expected: str) -> None:
    r = reader(f"<body>{html}</body>")
    r._unwrapNoscriptImages(r._doc)
    r._removeScripts(r._doc)
    assert content(r) == expected


def test_clean_keeps_the_allowed_videos() -> None:
    r = reader(
        '<body><iframe src="//player.vimeo.com/1"></iframe><iframe src="x"></iframe>'
    )
    assert r._doc.body is not None
    r._clean(r._doc.body, "iframe")
    assert content(r) == '<iframe src="//player.vimeo.com/1"></iframe>'


def test_clean_styles() -> None:
    r = reader(
        '<body><table width=1 border=1 class=x></table><img width=1 align="left">'
        '<svg style="x"><path style="y"/></svg><p style="z"></p></body>'
    )
    assert r._doc.body is not None
    r._cleanStyles(r._doc.body)
    assert content(r) == (
        '<table class="x"></table><img width="1">'
        '<svg style="x"><path style="y"></path></svg><p></p>'
    )


def test_prep_article() -> None:
    r = reader(
        f"<body><div><h1>Title</h1><h2 class=sidebar>No</h2><p>{TEXT}</p><p> </p><br>"
        f"<p>{TEXT}</p><table><tr><td>One <b>cell</b></table>"
        "<table><tr><td><p>Block</p></table>"
        "<aside>No</aside><footer>No</footer><button>No</button>"
        '<b class="share">No</b></div></body>'
    )
    assert r._doc.body is not None
    r._prepArticle(r._doc.body)
    assert content(r) == (
        f"<div><h2>Title</h2><p>{TEXT}</p><p>{TEXT}</p><p>One <b>cell</b></p>"
        "<div><p>Block</p></div></div>"
    )


# Links and final result


def test_fix_relative_uris() -> None:
    r = reader(
        '<body><a href="../x y">1</a><a href="#n">2</a><a href="javascript:1">3</a>'
        '<a href="javascript:1"><b>4</b>5</a><a>6</a><a href="http://[">7</a>'
        '<img src="i.png" srcset="i.png 1x, /j.png 2x"><video poster="p.png"></video>'
        "</body>"
    )
    assert r._doc.body is not None
    r._fixRelativeUris(r._doc.body)
    assert content(r) == (
        '<a href="https://e.com/x%20y">1</a><a href="#n">2</a>3'
        '<span><b>4</b>5</span><a>6</a><a href="http://[">7</a>'
        '<img src="https://e.com/a/i.png" '
        'srcset="https://e.com/a/i.png 1x, https://e.com/j.png 2x">'
        '<video poster="https://e.com/a/p.png"></video>'
    )


def test_hash_links_with_another_base() -> None:
    r = reader('<base href="/b/"><body><a href="#n">1</a></body>')
    assert r._doc.body is not None
    r._fixRelativeUris(r._doc.body)
    assert content(r) == '<a href="https://e.com/b/#n">1</a>'


def test_simplify_nested_elements() -> None:
    r = reader(
        "<body><div id=a class=x><section id=b lang=en><p>1</p></section></div>"
        "<div> </div>"
        '<div id="readability-page-1"><div>2</div></div></body>'
    )
    assert r._doc.body is not None
    r._simplifyNestedElements(r._doc.body)
    assert content(r) == (
        '<section id="a" lang="en" class="x"><p>1</p></section>'
        '<div id="readability-page-1"><div>2</div></div>'
    )


# The whole


def test_byline_is_taken_out_of_the_article() -> None:
    article = reader(
        f"<body><article><div class=author>By <b itemprop=name>Ada</b> today</div>"
        f"<p>{TEXT * 9}</p></article></body>"
    ).parse()
    assert article is not None
    assert article.byline == "Ada"
    assert "today" not in article.text_content


def test_what_is_removed_before_scoring() -> None:
    article = reader(
        "<title>How the bees find their home</title><body><article>"
        "<h1>How the bees find their home</h1>"
        "<div role=dialog aria-modal=true>Modal</div><div role=menu>Menu</div>"
        "<p class=comment>Comment</p><p hidden>Hidden</p>"
        f"<p>{TEXT * 9}</p></article></body>"
    ).parse()
    assert article is not None
    assert article.text_content.strip() == TEXT * 9


def test_siblings_of_the_best_candidate_are_joined() -> None:
    article = reader(
        f"<body><section><div class=x><p>{TEXT * 5}</p><p>{TEXT * 5}</p></div>"
        f"<p>{TEXT * 2}</p><p>Short. </p><p>no</p><p><a href=x>{TEXT * 2}.</a></p>"
        f"<form class=x><p>{TEXT * 4}, {TEXT}</p><p>{TEXT * 4}</p></form>"
        "</section></body>"
    ).parse()
    assert article is not None
    assert len(re.findall(TEXT, article.text_content)) == 21
    assert "Short." in article.text_content
    assert ">no<" not in article.content
    assert "<form" not in article.content


def test_common_parent_of_close_candidates() -> None:
    block = f"<div><p>{TEXT * 3}</p><p>{TEXT * 3}</p></div>"
    article = reader(f"<body><main>{block * 5}</main><i>x</i></body>").parse()
    assert article is not None
    assert article.text_content.count(TEXT) == 30


def test_direction_comes_from_the_ancestors() -> None:
    article = reader(f"<body dir=rtl><div><p>{TEXT * 9}</p></div></body>").parse()
    assert article is not None
    assert article.dir == "rtl"


def test_the_longest_attempt_is_returned() -> None:
    article = reader(f"<body><p class=comment>{TEXT}</p></body>").parse()
    assert article is not None
    assert article.text_content == TEXT
