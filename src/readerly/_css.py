"""Inline styles: just enough CSS to know if an element is hidden."""

import re

# Comments, strings, url(...) with a bare address, escapes, or one character.
_TOKEN = re.compile(
    r"""/\*.*?(?:\*/|\Z)|"(?:[^"\\\n]|\\.)*(?:"|\n|\Z)|'(?:[^'\\\n]|\\.)*(?:'|\n|\Z)"""
    r"""|url\(\s*[^"'\s][^)]*(?:\)|\Z)|\\.|.""",
    re.DOTALL | re.IGNORECASE,
)
_CLOSING = {"(": ")", "[": "]", "{": "}"}
_IMPORTANT = re.compile(r"!\s*[a-z]+\s*\Z", re.IGNORECASE)
_WIDE = frozenset(["initial", "inherit", "unset", "revert", "revert-layer"])
_VISIBILITY = frozenset(["visible", "hidden", "collapse"])
_DISPLAY = frozenset(
    [
        "none",
        "contents",
        "block",
        "inline",
        "flow",
        "flow-root",
        "table",
        "flex",
        "grid",
        "ruby",
        "math",
        "list-item",
        "table-row",
        "table-cell",
        "table-caption",
        "table-column",
        "table-column-group",
        "table-row-group",
        "table-header-group",
        "table-footer-group",
        "ruby-base",
        "ruby-text",
        "ruby-base-container",
        "ruby-text-container",
        "inline-block",
        "inline-table",
        "inline-flex",
        "inline-grid",
        "run-in",
        "grid-lanes",
        "-webkit-box",
        "-webkit-inline-box",
        "-webkit-flex",
        "-webkit-inline-flex",
        "-moz-box",
        "-moz-inline-box",
        "-moz-inline-stack",
        "-ms-grid",
        "-ms-inline-flexbox",
    ]
)
_DISPLAY_PAIR = frozenset(
    [
        "block",
        "inline",
        "run-in",
        "flow",
        "flow-root",
        "table",
        "flex",
        "grid",
        "ruby",
        "math",
        "list-item",
    ]
)


def _declarations(style: str) -> list[str]:
    """Split a style attribute on the semicolons that end a declaration."""
    found, current, closing = [], [""], [""]
    for match in _TOKEN.finditer(style):
        token = match[0]
        if token.startswith("/*"):
            continue
        if token == ";" and len(closing) == 1:
            found.append("".join(current))
            current = []
            continue
        if token in _CLOSING:
            closing.append(_CLOSING[token])
        elif token == closing[-1]:
            closing.pop()
        current.append(token)
    found.append("".join(current))
    return found


def _is_valid(name: str, value: str) -> bool:
    # With var() the value is only known when the style is computed.
    if value in _WIDE or "var(" in value:
        return True
    if name == "visibility":
        return value in _VISIBILITY
    words = value.split()
    return value in _DISPLAY or (
        1 < len(words) <= 3 and all(word in _DISPLAY_PAIR for word in words)
    )


def inline_style(style: str, name: str) -> str:
    """The value that a style attribute gives to `display` or `visibility`."""
    result, important = "", False
    for declaration in _declarations(style):
        key, colon, value = declaration.partition(":")
        if not colon or key.strip() != name:
            continue
        priority = _IMPORTANT.search(value)
        if priority is not None:
            value = value[: priority.start()]
        value = value.strip().rstrip("}").strip().lower()
        if not _is_valid(name, value):
            continue
        is_important = priority is not None and "important" in priority[0].lower()
        if is_important or not important:
            result, important = value, is_important
    return result
