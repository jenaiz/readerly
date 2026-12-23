"""The pieces under the port: inline styles, parser and tree."""

import pytest

from readerly._css import inline_style
from readerly._dom import Element
from readerly._parser import parse_document, reparsed_children


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        ("display:none", "none"),
        ("color:red;; display : NONE ;", "none"),
        ("display:none!important;display:block", "none"),
        ("display:none;display:block", "block"),
        ("display:none;display:bogus", "none"),
        ("/*;*/display:/*x*/none", "none"),
        ("background:url(a;b);display:none", "none"),
        ("content:'a;b';display:none", "none"),
        ("color:'x;display:none", ""),
        ("font:(;display:none", ""),
        ("display:none none", ""),
        ("xdisplay:none", ""),
    ],
)
def test_inline_style(style: str, expected: str) -> None:
    assert inline_style(style, "display") == expected


def body(html: str) -> Element:
    element = parse_document(html).body
    assert element is not None
    return element


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("", ""),
        (
            "<table><tr><td>1</td></tr>\n<tr><td>2</table>",
            "<table><tbody><tr><td>1</td></tr>\n<tr><td>2</td></tr></tbody></table>",
        ),
        (
            "<table><tbody><tr></tr></tbody>\n</table>",
            "<table><tbody><tr></tr></tbody>\n</table>",
        ),
        (
            "<table> <col><col> <tr></table>",
            "<table> <colgroup><col><col> </colgroup><tbody><tr></tr></tbody></table>",
        ),
        ("a<wbr>b<wbr>c", "a<wbr>b<wbr>c"),
        ("<!-- a --><title>t</title> <link>text<p>b", "text<p>b</p>"),
        ("&nbsp;text", "&nbsp;text"),
        ("\xa0text", "&nbsp;text"),
        (
            "<picture><source src=a><img src=b></picture>",
            '<picture><source src="a"><img src="b"></picture>',
        ),
        (
            "<svg viewBox='0 0 1 1'><clipPath/></svg>",
            '<svg viewBox="0 0 1 1"><clipPath></clipPath></svg>',
        ),
        ("<hr noshade>", '<hr noshade="">'),
        ('<hr noshade="noshade">', '<hr noshade="noshade">'),
        ("<body><p>a</p></body>\n</html>\n<!-- x -->\n", "<p>a</p>\n\n\n"),
        ("&nbsp;&lt;<a title='\"&amp;<'>", '&nbsp;&lt;<a title="&quot;&amp;&lt;"></a>'),
    ],
)
def test_parsed_like_a_browser(html: str, expected: str) -> None:
    assert body(html).innerHTML == expected


def test_content_of_a_noscript_in_the_head_starts_the_body() -> None:
    html = "<head><title>t</title><noscript><img src=a></noscript><meta></head><p>x"
    assert body(html).innerHTML == '<img src="a"><meta><p>x</p>'


def test_attributes_of_a_late_body_tag() -> None:
    html = "<head><iframe></iframe></head><!-- <body id=no> --><body class=x dir=rtl>"
    assert body(html).attributes == {"class": "x", "dir": "rtl"}


def test_title_joins_spaces() -> None:
    assert parse_document("<title> a \n\t b\xa0 </title>").title == "a b\xa0"


def test_base_uri() -> None:
    doc = parse_document("<base target=x><base href='/b/'>", "http://e.com/a")
    assert doc.baseURI == "http://e.com/b/"
    assert parse_document("<p>").baseURI == "about:blank"


def test_moving_nodes_keeps_the_tree_linked() -> None:
    root = body("<i></i><b></b><u></u>")
    first, second, third = root.children
    root.replaceChild(third, first)
    assert root.innerHTML == "<u></u><b></b>"
    assert first.parentNode is None
    root.insertBefore(first, second)
    second.appendChild(third)
    assert root.innerHTML == "<i></i><b><u></u></b>"
    assert (root.firstChild, root.lastChild) == (first, second)
    assert (first.nextSibling, second.previousSibling) == (second, first)


def test_reparsed_children_are_copies() -> None:
    root = body("<pre>\n\n\na</pre>x")
    root.appendChild(root.ownerDocument.createTextNode("y"))
    copies = reparsed_children(root)
    # Writing and reading HTML drops the newline that starts a <pre>.
    assert [node.textContent for node in copies] == ["\na", "xy"]
    assert root.firstChild is not copies[0]
