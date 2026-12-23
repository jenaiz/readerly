# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Jesús Navarrete
"""What readerly can do better than Readability.js, each thing behind an option.

None of this is in upstream. `_readability.py` calls these functions, and only if their
option is on, so without options the result is the one of Readability.js.

What each one does to the benchmark, also with pages that were not used to write it, is
in bench/README.md.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator

from readerly._dom import Document, Element, Node, ParentNode

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
MEDIA = (
    "img",
    "picture",
    "video",
    "audio",
    "iframe",
    "embed",
    "object",
    "svg",
    "math",
)
# A paragraph this long, and with few links, was written to be read.
PROSE = 80
PROSE_LINKS = 0.25


def text_of(node: ParentNode) -> str:
    return " ".join(node.textContent.split())


def link_length(node: ParentNode) -> int:
    return sum(len(text_of(link)) for link in node.getElementsByTagName("a"))


def is_prose(node: ParentNode) -> bool:
    length = len(text_of(node))
    return length >= PROSE and link_length(node) < length * PROSE_LINKS


def ancestors(node: Node) -> Iterator[Element]:
    parent = node.parentNode
    while isinstance(parent, Element):
        yield parent
        parent = parent.parentNode


def remove_with_empty_parents(node: Element, root: ParentNode) -> None:
    parent = node.parentNode
    node.remove()
    while (
        isinstance(parent, Element)
        and parent is not root
        and parent.tagName not in ("TD", "TH", "BODY")
        and parent.parentNode is not None
        and not parent.textContent.strip()
        and not parent.getElementsByTagName(*MEDIA)
    ):
        parent, empty = parent.parentNode, parent
        empty.remove()


# unwrap_headings

_HEADING_BOXES = frozenset(["DIV", "HEADER", "HGROUP", "SPAN"])
_EDIT_LINK = re.compile(r"\bmw-editsection\b")


def unwrap_headings(article: ParentNode) -> None:
    """Take the headings out of the boxes that hold nothing else.

    Wikipedia, among others, has <div class="mw-heading"><h2>…</h2>[edit]</div>.
    Readability.js takes such a box for something too short, and removes it.
    """
    for span in article.getElementsByTagName("span"):
        if _EDIT_LINK.search(span.className):
            span.remove()
    for heading in article.getElementsByTagName(*HEADINGS):
        text = text_of(heading)
        box = None
        for parent in ancestors(heading):
            if (
                parent.tagName not in _HEADING_BOXES
                or text_of(parent) != text
                or parent.getElementsByTagName("a", *MEDIA)
            ):
                break
            # It has to be the heading of some text, and not of a list of links.
            following = parent.nextElementSibling
            if following is None or not is_prose(following):
                break
            box = parent
        if box is not None and box.parentNode is not None:
            box.parentNode.replaceChild(heading, box)


# skip_junk_images

_NAME = r"(?:^|[/_.\-])(?:{})(?=[/_.\-\d]|\Z)"
_JUNK_IMAGE = re.compile(_NAME.format("1x1|pixel|spacer|favicon"), re.IGNORECASE)


def _side(image: Element, name: str) -> float:
    """The width or height that the page gives to an image, in pixels."""
    found = re.match(r"\s*(\d+)(?:px)?\s*\Z", image.getAttribute(name) or "", re.ASCII)
    if not found:
        style = image.getAttribute("style") or ""
        found = re.search(rf"(?<![\w-]){name}\s*:\s*(\d+)(?:\.\d+)?px", style, re.ASCII)
    return float(found[1][:9]) if found else float("inf")


def _file_name(image: Element) -> str:
    """The last two parts of the address of an image."""
    path = re.split(r"[?#]", image.getAttribute("src") or "", maxsplit=1)[0]
    return "" if path.startswith("data:") else "/".join(path.split("/")[-2:])


def _is_smaller(image: Element, pixels: int) -> bool:
    return _side(image, "width") < pixels or _side(image, "height") < pixels


def skip_junk_images(root: ParentNode) -> None:
    """Remove tracking pixels and spacers."""
    for image in root.getElementsByTagName("img"):
        if _is_smaller(image, 3) or _JUNK_IMAGE.search(_file_name(image)):
            remove_with_empty_parents(image, root)


# find_lazy_images

_LAZY_ATTRIBUTES = (
    "data-src",
    "data-original",
    "data-lazy-src",
    "data-lazy",
    "data-original-src",
    "data-actualsrc",
    "data-hi-res-src",
    "data-full-src",
    "data-url",
    "data-image",
    "data-img",
    "data-echo",
    "data-ll-src",
    "file",
    "zoomfile",
)
_LAZY_SRCSETS = ("data-srcset", "data-lazy-srcset", "data-original-set")
_PLACEHOLDER = re.compile(
    r"^data:|^\Z|(?:^|[/_.\-])(?:1x1|pixel|spacer|blank|gr[ae]y|trans(?:parent)?"
    r"|lazy(?:load)?|loading|loader|placeholder|empty|default|none|s)\d*"
    r"\.(?:gif|png|svg|jpe?g)",
    re.IGNORECASE,
)
_URL = re.compile(r"\s*(?:https?:/|\.{0,2}/|[\w%.-]+/|[\w%.-]+\.\w+)[^\s{}<>]*\s*\Z")


def find_lazy_images(doc: Document) -> None:
    """Give images the address that a script would give them when they are seen.

    Readability.js does it only if the address ends like an image.
    """
    for image in doc.getElementsByTagName("img"):
        if not _PLACEHOLDER.search((image.getAttribute("src") or "").strip()):
            continue
        for name in _LAZY_ATTRIBUTES:
            value = image.getAttribute(name)
            if value and _URL.match(value):
                image.setAttribute("src", value.strip())
                break
        else:
            for name in _LAZY_SRCSETS:
                value = image.getAttribute(name)
                if value and (first := re.match(r"\s*([^\s,]\S*)", value)):
                    image.setAttribute("src", first[1].rstrip(","))
                    image.setAttribute("srcset", value)
                    break


# use_whole_page

_WHOLE_RATIO = 0.25
_WHOLE_MAX = 250
_NOT_CONTENT = (
    "nav",
    "footer",
    "aside",
    "script",
    "style",
    "noscript",
    "template",
    "button",
    "select",
    "textarea",
    "input",
    "iframe",
    "object",
    "embed",
    "dialog",
)
_BOILERPLATE = re.compile(
    r"\b(?:nav|navbar|navigation|menu|breadcrumbs?|cookies?|sidebar|footer|header"
    r"|pagination|pager|social|share|sharing|related|banner|modal|popup|login|signup"
    r"|newsletter|subscribe|advert|ads?|sponsor|copyright|skip|toolbar|topbar|search)\b",
    re.IGNORECASE,
)
_COMMENTS = re.compile(r"\b(?:comments?|repl(?:y|ies)|disqus)\b", re.IGNORECASE)
_PAGE_JUNK_IMAGE = re.compile(
    _NAME.format(
        "logos?|avatars?|gravatar|icons?|arrow|badge|smiley|button|btn|loader"
    ),
    re.IGNORECASE,
)
_AVATAR = re.compile(r"\bavatar\b", re.IGNORECASE)
_BLOCKS = ("header", "div", "section", "ul", "ol", "dl", "table", "p", "form")


def whole_page(body: Element, article: Element | None) -> Element:
    """The page without its menus and the like, for those that are not articles.

    `article` is the little that was found, whose images are kept.
    """
    for node in body.getElementsByTagName(*_NOT_CONTENT):
        node.remove()
    for node in body.getElementsByTagName(*_BLOCKS):
        name = f"{node.className} {node.id}".replace("_", "-")
        length = len(text_of(node))
        if (
            _COMMENTS.search(name)
            or (length < 1000 and _BOILERPLATE.search(name))
            or (
                link_length(node) > length * 0.6
                and len(node.getElementsByTagName("a")) > 2
            )
        ):
            node.remove()
    skip_junk_images(body)
    images = body.getElementsByTagName("img")
    names = Counter(map(_file_name, images))
    found = article.getElementsByTagName("img") if article else []
    sources = {image.src for image in found}
    for image in images:
        name = _file_name(image)
        if image.src in sources:
            continue
        if (
            names[name] > 1  # icons are used more than once
            or not (image.getAttribute("alt") or "").strip()  # only decoration
            or _is_smaller(image, 100)
            or _PAGE_JUNK_IMAGE.search(name)
            or any(_AVATAR.search(parent.className) for parent in ancestors(image))
        ):
            remove_with_empty_parents(image, body)
    _remove_lonely_headings(body)
    return body


def _remove_lonely_headings(body: Element) -> None:
    """Remove the headings with nothing below them."""
    last: Element | None = None
    for node in list(body.descendants()):
        if isinstance(node, Element):
            if node.localName in HEADINGS:
                if last is not None and last.localName >= node.localName:
                    last.remove()
                last = node
            elif node.localName in MEDIA:
                last = None
        elif (
            last is not None
            and node.textContent.strip()
            and all(parent is not last for parent in ancestors(node))
        ):
            last = None
    if last is not None:
        last.remove()


def is_too_little(article: Element | None, whole: Element) -> bool:
    """Whether an article is so short that the page was not one."""
    length = len(text_of(article)) if article else 0
    return length < _WHOLE_MAX and length < len(text_of(whole)) * _WHOLE_RATIO
