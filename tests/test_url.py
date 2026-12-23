"""The expected values are what `new URL(text, base).href` gives in Node."""

import pytest

from readerly._url import resolve

BASE = "http://e.com/a/b?c#d"


@pytest.mark.parametrize(
    ("text", "base", "expected"),
    [
        ("x", BASE, "http://e.com/a/x"),
        ("../../x/./y/..", BASE, "http://e.com/x/"),
        ("//Other.COM:80", BASE, "http://other.com/"),
        ("?q", BASE, "http://e.com/a/b?q"),
        ("", BASE, "http://e.com/a/b?c"),
        ("#x", BASE, "http://e.com/a/b?c#x"),
        (" /a b\n/ü ", BASE, "http://e.com/a%20b/%C3%BC"),
        ("\\a\\b", BASE, "http://e.com/a/b"),
        ("http:a", "http://e.com/b/c", "http://e.com/b/a"),
        ("http:a", "https://e.com/b/c", "http://a/"),
        ("a^b|c", BASE, "http://e.com/a/a%5Eb|c"),
        ("http://e.com/?a'b^`{}", None, "http://e.com/?a%27b^`{}"),
        ("http://FAß.de/", None, "http://xn--fa-hia.de/"),
        ("http://0x7f.1/", None, "http://127.0.0.1/"),
        ("http://a@b@c/", None, "http://a%40b@c/"),
        ("http://[::1:0:0]/", None, "http://[::1:0:0]/"),
        ("mailto:A b@c", None, "mailto:A b@c"),
        ("data:a b ?x ", BASE, "data:a b%20?x"),
        ("foo://Ho%41/a/./b/%2e%2e/c", None, "foo://Ho%41/a/c"),
        ("foo:/..//a", None, "foo:/.//a"),
        ("file:///C|/a/../..", None, "file:///C:/"),
        ("#x", "about:blank", "about:blank#x"),
        ("a", "about:blank", None),
        ("a", None, None),
        ("http://", None, None),
        ("http://a b/", None, None),
        ("http://1.2.3.4.5/", None, None),
        ("http://e.com:99999/", None, None),
        ("http://[bad", BASE, None),
    ],
)
def test_resolve(text: str, base: str | None, expected: str | None) -> None:
    assert resolve(text, base) == expected
