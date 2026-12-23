"""The test pages of Readability.js, with the results that it expects.

They have to be downloaded with fetch.py. Without them the tests are skipped, unless
READERLY_REQUIRE_CONFORMANCE is set, as in CI.
"""

import json
import os
from pathlib import Path

import pytest

from readerly import Readability, is_probably_readerable
from readerly._dom import Comment, Element, Text
from readerly._parser import parse_document

TEST_PAGES = Path(__file__).parent / "upstream/test/test-pages"
PAGES = sorted(path.parent for path in TEST_PAGES.glob("*/source.html"))
URL = "http://fakehost/test/page.html"
METADATA = {
    "title": "title",
    "byline": "byline",
    "dir": "dir",
    "lang": "lang",
    "excerpt": "excerpt",
    "siteName": "site_name",
    "publishedTime": "published_time",
}


def normalized(html: str) -> list[str]:
    """The nodes in order, without the spaces that only change how the source looks.

    Upstream compares in the same way: it indents both documents, and then skips the
    empty texts and joins the spaces of the others.
    """
    body = parse_document(html).body
    assert body is not None
    nodes: list[str] = []
    # Two texts together are one, even with a comment between them.
    text = ""
    for node in body.descendants():
        if isinstance(node, Text):
            text += node.data
        elif isinstance(node, Element):
            nodes += [" ".join(text.split()), f"<{node.localName}>"]
            nodes += sorted(f"{k}={v}" for k, v in node.attributes.items())
            text = ""
    nodes.append(" ".join(text.split()))
    return [node for node in nodes if node]


def test_the_pages_are_there() -> None:
    if not PAGES and not os.environ.get("READERLY_REQUIRE_CONFORMANCE"):
        pytest.skip("run tests/conformance/fetch.py")
    assert len(PAGES) == 128


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_expected_result(page: Path) -> None:
    source = (page / "source.html").read_text(encoding="utf-8")
    expected = json.loads((page / "expected-metadata.json").read_text("utf-8"))

    assert is_probably_readerable(source) == expected["readerable"]

    # Upstream's own tests remove the comments and preserve this class.
    doc = parse_document(source, URL)
    for node in list(doc.descendants()):
        if isinstance(node, Comment):
            node.remove()
    article = Readability(doc, classes_to_preserve=["caption"]).parse()
    assert article is not None
    for name, attribute in METADATA.items():
        if name in expected:
            assert getattr(article, attribute) == expected[name], name

    expected_html = (page / "expected.html").read_text(encoding="utf-8")
    assert normalized(article.content) == normalized(expected_html)
