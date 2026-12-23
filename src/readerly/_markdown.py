# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Jesús Navarrete
"""The article as Markdown. Upstream does not have this."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from readerly._dom import Element, Node, ParentNode, Text
from readerly._parser import parse_document

_LISTS = ("ul", "ol")
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
_TABLE_PARTS = ("caption", "thead", "tbody", "tfoot", "tr", "th", "td")
# fmt: off
_BLOCKS = frozenset([
    "address", "article", "aside", "blockquote", "body", "center", "dd", "details",
    "dialog", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form",
    "header", "hgroup", "hr", "li", "main", "nav", "p", "pre", "section", "summary",
    "table", *_LISTS, *_HEADINGS, *_TABLE_PARTS,
])
# fmt: on
_HIDDEN = frozenset(["script", "style", "template", "noscript", "head", "title"])
_MARKS = {
    "strong": "**",
    "b": "**",
    "em": "*",
    "i": "*",
    "cite": "*",
    "del": "~~",
    "s": "~~",
    "strike": "~~",
}
# Where a mark starts and ends, and a line break, until what is around them is known.
_OPEN, _CLOSE, _BREAK = "\ue000", "\ue001", "\ue002"
_EDGES = _BREAK + "".join(c for c in map(chr, range(0x3001)) if c.isspace())
_MARK = re.compile(f"[{_OPEN}{_CLOSE}](\\*\\*|\\*|~~)")
_SPACE = re.compile(r"[ \t\n\r\f]+")
# What would be read as formatting inside a line, and at its start.
_SPECIAL = re.compile(r"([\\`*_\[\]<>~|]|&(?=#?\w+;)|!(?=\[))")
_LINE_START = re.compile(r"(?m)^([ ]*)(?:([-+#>=])|(\d+)([.)]))(?=\s|[-+#>=]|$)")
# Elements nested deeper than this are written as plain text.
_MAX_DEPTH = 100


def to_markdown(html: str) -> str:
    """Turn the HTML of an article into Markdown (CommonMark, with GitHub's tables).

    It takes `Article.content`. What Markdown cannot say, such as merged cells, is
    written as text. Like the HTML it comes from, it is not sanitized: it can have
    links with any address.
    """
    html = re.sub(f"[{_OPEN}{_CLOSE}{_BREAK}]", "", html)
    body = parse_document(f"<body>{html}</body>").body
    if body is None:
        return ""
    text = _join(_blocks(body, 0))
    return f"{text}\n" if text else ""


def _join(blocks: Iterable[str]) -> str:
    return "\n\n".join(block for block in blocks if block.strip())


def _escape(text: str) -> str:
    return _SPECIAL.sub(r"\\\1", text)


def _escape_start(text: str) -> str:
    def escaped(match: re.Match[str]) -> str:
        spaces, sign, number, dot = match.groups()
        return f"{spaces}\\{sign}" if sign else f"{spaces}{number}\\{dot}"

    return _LINE_START.sub(escaped, text)


def _is_block(node: Node) -> bool:
    return isinstance(node, Element) and node.localName in _BLOCKS


def _has_blocks(node: ParentNode) -> bool:
    return any(map(_is_block, node.descendants()))


def _blocks(node: ParentNode, depth: int) -> list[str]:
    """The blocks inside an element; the text between them makes paragraphs."""
    blocks: list[str] = []
    line: list[Node] = []

    def end_paragraph() -> None:
        text = _paragraph(line, depth)
        if text:
            blocks.append(text)
        line.clear()

    for child in node.childNodes:
        if _is_block(child):
            end_paragraph()
            assert isinstance(child, Element)
            blocks += _block(child, depth + 1)
        elif isinstance(child, Element) and _has_blocks(child):
            # Such as a link around a whole card.
            end_paragraph()
            if depth < _MAX_DEPTH:
                blocks += _linked(child, _blocks(child, depth + 1))
            else:
                blocks.append(_text(child))
        else:
            line.append(child)
    end_paragraph()
    return blocks


def _linked(node: Element, blocks: list[str]) -> list[str]:
    """Put a link that is around several blocks in the first one that can have it."""
    url = _link_address(node)
    if not url:
        return blocks
    for i, block in enumerate(blocks):
        block = block.replace("\\\n", " ")
        found = re.match(r"(#+ |)([^\n]+)\Z", block)
        if found and not re.match(r"[->|] |\d+\. |---|```", block):
            return [*blocks[:i], f"{found[1]}[{found[2]}]({url})", *blocks[i + 1 :]]
    return blocks


def _link_address(node: Element) -> str:
    """The address of a link, if it can be written: links cannot have others inside."""
    url = (node.getAttribute("href") or "").strip()
    if node.localName != "a" or not url or node.getElementsByTagName("a", "iframe"):
        return ""
    return _address(url)


def _block(node: Element, depth: int) -> list[str]:
    name = node.localName
    if depth > _MAX_DEPTH:
        return [_text(node)]
    if name == "hr":
        return ["---"]
    if name == "pre":
        return [_code_block(node)]
    if name in _HEADINGS:
        text = _marked(_inline(node.childNodes, depth)).replace(_BREAK, " ")
        text = _SPACE.sub(" ", text).strip()
        return [f"{'#' * int(name[1])} {text}"] if text else []
    if name == "blockquote":
        return [_prefixed(_join(_blocks(node, depth)), "> ", "> ")]
    if name in _LISTS:
        return [_list(node, depth)]
    if name == "table":
        return _table(node, depth)
    if name == "dd":
        return [_prefixed(_join(_blocks(node, depth)), "- ", "  ")]
    return _blocks(node, depth)


def _text(node: Node) -> str:
    return _escape_start(_escape(_SPACE.sub(" ", node.textContent).strip()))


def _prefixed(text: str, first: str, others: str) -> str:
    if not text:
        return ""
    lines = text.split("\n")
    rest = [f"{others}{line}".rstrip() for line in lines[1:]]
    return "\n".join([first + lines[0], *rest])


def _list(node: Element, depth: int) -> str:
    start = node.getAttribute("start") or "1"
    number = int(start) if re.fullmatch(r"\d{1,8}", start, re.ASCII) else 1
    items = []
    is_loose = False
    for child in node.childNodes:
        if isinstance(child, Text) and not child.data.strip():
            continue
        if isinstance(child, Element):
            blocks = (
                _blocks(child, depth + 1)
                if child.localName == "li"
                else _block(child, depth + 1)
                if _is_block(child)
                else [_paragraph([child], depth)]
            )
        else:
            blocks = [_paragraph([child], depth)]
        blocks = [block for block in blocks if block.strip()]
        if not blocks:
            continue
        # A list inside an item goes right below its text.
        text = blocks[0]
        for block in blocks[1:]:
            is_list = re.match(r"(?:-|\d+\.) ", block)
            is_loose = is_loose or not is_list
            text += ("\n" if is_list else "\n\n") + block
        mark = f"{number}. " if node.localName == "ol" else "- "
        items.append(_prefixed(text, mark, " " * len(mark)))
        number += 1
    return ("\n\n" if is_loose else "\n").join(items)


def _fence(text: str, minimum: int) -> str:
    longest = max(map(len, re.findall(r"`+", text)), default=0)
    return "`" * max(minimum, longest + 1)


def _code_block(node: Element) -> str:
    for br in node.getElementsByTagName("br"):
        assert br.parentNode is not None
        br.parentNode.replaceChild(Text("\n"), br)
    text = node.textContent.strip("\n").rstrip()
    if not text:
        return ""
    names = [node.className, *(c.className for c in node.getElementsByTagName("code"))]
    language = re.search(r"\blang(?:uage)?-([\w+#.-]+)", " ".join(names))
    fence = _fence(text, 3)
    return f"{fence}{language[1] if language else ''}\n{text}\n{fence}"


def _rows(table: Element) -> list[Element]:
    """The rows of a table, without those of the tables inside it."""
    rows = []
    for part in table.children:
        if part.localName == "tr":
            rows.append(part)
        elif part.localName in ("thead", "tbody", "tfoot"):
            rows += [row for row in part.children if row.localName == "tr"]
    return rows


def _table(table: Element, depth: int) -> list[str]:
    captions = [c for c in table.children if c.localName == "caption"]
    before = [block for caption in captions for block in _blocks(caption, depth)]
    rows = [
        [cell for cell in row.children if cell.localName in ("td", "th")]
        for row in _rows(table)
    ]
    rows = [row for row in rows if row]
    width = max(map(len, rows), default=0)
    complex_cells = [
        "table",
        "ul",
        "ol",
        "pre",
        "blockquote",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
    ]
    if width < 2 or any(
        cell.getElementsByTagName(*complex_cells) for row in rows for cell in row
    ):
        # Not a table for Markdown: probably it was there for the layout.
        return before + [
            block for row in rows for cell in row for block in _blocks(cell, depth + 1)
        ]

    def cell_text(cell: Element) -> str:
        text = " ".join(_blocks(cell, depth + 1)).replace("\\\n", " ")
        return _SPACE.sub(" ", text).strip()

    lines = [[cell_text(cell) for cell in row] for row in rows]
    lines = [line + [""] * (width - len(line)) for line in lines if any(line)]
    if not lines:
        return before
    if any(cell.localName == "td" for cell in rows[0]):
        lines.insert(0, [""] * width)
    lines.insert(1, ["---"] * width)
    return [*before, "\n".join(f"| {' | '.join(line)} |" for line in lines)]


def _paragraph(nodes: list[Node], depth: int) -> str:
    text = _marked(_inline(nodes, depth)).strip(_EDGES)
    text = re.sub(f" *{_BREAK}[ {_BREAK}]*", _BREAK, re.sub(" {2,}", " ", text))
    return _escape_start(text.replace(_BREAK, "\n")).replace("\n", "\\\n")


def _marked(text: str) -> str:
    """Write the marks of bold and so on, except those that would be read as text.

    CommonMark wants a space or punctuation outside if there is punctuation inside.
    """
    # <b>a</b><b>b</b>
    text = re.sub(f"{_CLOSE}(\\*\\*|\\*|~~){_OPEN}\\1", "", text)
    pieces = _MARK.split(text)  # text, mark, text, mark… text
    signs = [match[0] for match in _MARK.finditer(text)]
    keep = [True] * len(signs)
    stack: list[int] = []
    before = ""
    for i, sign in enumerate(signs):
        before = pieces[2 * i][-1:] or before
        following = (piece[0] for piece in pieces[2 * i + 2 :: 2] if piece)
        after = next(following, "")
        if sign[0] == _OPEN:
            stack.append(i)
            keep[i] = _can_mark(before, after)
        elif stack:
            start = stack.pop()
            keep[i] = keep[start] = keep[start] and _can_mark(after, before)
    for i, kept in enumerate(keep):
        if not kept:
            pieces[2 * i + 1] = ""
    return "".join(pieces)


def _can_mark(outside: str, inside: str) -> bool:
    return (
        not _is_punctuation(inside)
        or not outside.strip(_EDGES)
        or _is_punctuation(outside)
    )


def _is_punctuation(character: str) -> bool:
    return unicodedata.category(character or " ")[0] in "PS"


def _inline(nodes: Iterable[Node], depth: int) -> str:
    return "".join(_inline_node(node, depth) for node in nodes)


def _address(url: str) -> str:
    url = re.sub(r"[\s<>]", lambda space: f"%{ord(space[0]):02X}", url.strip())
    return f"<{url}>" if re.search(r"[()]", url) else url


def _inline_node(node: Node, depth: int) -> str:
    if isinstance(node, Text):
        return _escape(_SPACE.sub(" ", node.data))
    if not isinstance(node, Element) or node.localName in _HIDDEN:
        return ""
    name = node.localName
    if depth > _MAX_DEPTH:
        return _escape(_SPACE.sub(" ", node.textContent))
    if name == "br":
        return _BREAK
    if name == "img":
        return _image(node)
    if name in ("iframe", "embed", "video", "audio"):
        return _media(node)
    if name in ("code", "kbd", "samp", "tt"):
        text = _SPACE.sub(" ", node.textContent).strip()
        fence = _fence(text, 1)
        space = " " if text[:1] == "`" or text[-1:] == "`" else ""
        return f"{fence}{space}{text}{space}{fence}" if text else ""
    text = _inline(node.childNodes, depth + 1)
    content = text.strip(_EDGES)
    if not content:
        return text
    before = text[: len(text) - len(text.lstrip(_EDGES))]
    after = text[len(text.rstrip(_EDGES)) :]
    if url := _link_address(node):
        content = f"[{content.replace(_BREAK, ' ')}]({url})"
    elif name in _MARKS and _BREAK not in content:
        mark = _MARKS[name]
        # Such as <b><strong>: the marks would add up to something else.
        if f"{_OPEN}{mark}" not in content:
            content = f"{_OPEN}{mark}{content}{_CLOSE}{mark}"
    return f"{before}{content}{after}"


def _image(node: Element) -> str:
    url = (node.getAttribute("src") or "").strip()
    if not url:
        url = (node.getAttribute("srcset") or "").strip().split(" ")[0].rstrip(",")
    if not url:
        return ""
    alt = _escape(_SPACE.sub(" ", node.getAttribute("alt") or "").strip())
    return f"![{alt}]({_address(url)})"


def _media(node: Element) -> str:
    sources = [node, *node.getElementsByTagName("source")]
    url = next((u for s in sources if (u := (s.getAttribute("src") or "").strip())), "")
    if not url:
        return ""
    title = _SPACE.sub(" ", node.getAttribute("title") or "").strip()
    return f"[{_escape(title or url)}]({_address(url)})"
