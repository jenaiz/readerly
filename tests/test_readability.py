"""The API, and the options that the parity tests do not use."""

import logging
import re
import time

import pytest

from readerly import Article, Readability, is_probably_readerable

SENTENCE = "Bees read the sun, the trees and the scent of the hive to find a way home. "
PAGE = f"""<html lang=en><title>How bees find home</title><body>
<article class="story"><p class="lead x">{SENTENCE * 4}</p><p>{SENTENCE * 4}</p>
<iframe src="https://videos.example/1"></iframe></article></body></html>"""


def parse(html: str, **options: object) -> Article:
    article = Readability(html, "https://e.com/", **options).parse()  # type: ignore[arg-type]
    assert article is not None
    return article


def test_article() -> None:
    article = parse(PAGE)
    assert article.title == "How bees find home"
    assert article.lang == "en"
    assert article.length == len(article.text_content)
    assert article.excerpt == (SENTENCE * 4).strip()
    assert article.content.startswith('<div id="readability-page-1" class="page">')
    assert 'class="lead' not in article.content
    assert "iframe" not in article.content


def test_length_counts_utf16_units() -> None:
    article = parse(PAGE.replace("Bees", "\N{HONEYBEE}"))
    assert article.length == len(article.text_content) + 8


def test_classes() -> None:
    assert '<p class="lead">' in parse(PAGE, classes_to_preserve=["lead"]).content
    assert '<p class="lead x">' in parse(PAGE, keep_classes=True).content


def test_serializer() -> None:
    assert parse(PAGE, serializer=lambda e: e.tagName).content == "DIV"


def test_allowed_video_regex() -> None:
    article = parse(PAGE, allowed_video_regex=re.compile(r"videos\.example"))
    assert "<iframe" in article.content


def test_max_elems_to_parse() -> None:
    with pytest.raises(ValueError, match="8 elements found"):
        Readability(PAGE, max_elems_to_parse=7).parse()
    assert Readability(PAGE, max_elems_to_parse=8).parse()


def test_disable_json_ld() -> None:
    data = '{"@context":"https://schema.org","@type":"Article","name":"Other name"}'
    html = PAGE.replace("<body>", f'<script type="application/ld+json">{data}</script>')
    assert parse(html).title == "Other name"
    assert parse(html, disable_json_ld=True).title == "How bees find home"


@pytest.mark.parametrize(
    "data",
    [
        "",
        "null",
        "[null]",
        '"x"',
        "NaN",
        '{"@context":null}',
        '{"@graph":[1]}',
        "[" * 9999,
        '{"@context":"https://schema.org","@type":["Article"],"name":"Other name"}',
    ],
)
def test_wrong_json_ld_is_ignored(data: str) -> None:
    html = PAGE.replace("<body>", f'<script type="application/ld+json">{data}</script>')
    assert parse(html).title == "How bees find home"


def test_debug(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="readerly"):
        parse(PAGE)
        assert not caplog.records
        parse(PAGE, debug=True)
    assert "**** grabArticle ****" in caplog.messages


def test_deeply_nested_page() -> None:
    # No recursion limit, and no time that grows with the cube of the depth.
    html = "<div>" * 400 + f"<p>{SENTENCE * 8}</p>" + "</div>" * 400
    assert SENTENCE.strip() in parse(html).text_content


@pytest.mark.parametrize(
    "html", ["", " ", "<p>", "text", "<frameset></frameset>", "\0"]
)
def test_pages_without_an_article(html: str) -> None:
    article = Readability(html).parse()
    assert article is None or article.text_content == "text"
    assert not is_probably_readerable(html)


def test_is_probably_readerable() -> None:
    assert is_probably_readerable(PAGE)
    assert not is_probably_readerable(PAGE, min_score=60)
    assert not is_probably_readerable(PAGE, min_content_length=2000)
    assert not is_probably_readerable(
        PAGE, min_score=1, visibility_checker=lambda _: False
    )


@pytest.mark.parametrize(
    "html",
    [
        "<p>x</html>" + "<!-- -->" * 5000 + "x",
        "<!--" * 50000,
        "<iframe></iframe>" + "<body '" * 50000,
        "<p style='display:none" + " " * 50000 + "!x'>x",
        "<p style='" + "(" * 50000 + "display:none'>x",
        "<title>" + " |" * 20000 + "</title><p>x",
        "<table>" * 1000 + "x",
    ],
    ids=["comments", "open-comments", "body", "style", "brackets", "title", "tables"],
)
def test_hostile_pages_are_not_slow(html: str) -> None:
    started = time.process_time()
    Readability(html).parse()
    assert time.process_time() - started < 5
