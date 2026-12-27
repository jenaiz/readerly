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
from collections.abc import Iterable, Iterator

from readerly._dom import Document, Element, Node, ParentNode, Text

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


def _is_empty(node: ParentNode) -> bool:
    """Whether there is no text or image in a node. It stops at the first one."""
    return not any(
        child.localName in MEDIA
        if isinstance(child, Element)
        else isinstance(child, Text) and child.data.strip()
        for child in node.descendants()
    )


def remove_with_empty_parents(nodes: Iterable[Element], root: ParentNode) -> None:
    """Remove some nodes, and then the boxes that are left with nothing."""
    removed = list(nodes)
    while removed:
        parents = dict.fromkeys(node.parentNode for node in removed)
        for node in removed:
            node.remove()
        removed = [
            parent
            for parent in parents
            if isinstance(parent, Element)
            and parent is not root
            and parent.tagName not in ("TD", "TH", "BODY")
            and parent.parentNode is not None
            and _is_empty(parent)
        ]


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
    junk = [
        image
        for image in root.getElementsByTagName("img")
        if _is_smaller(image, 3) or _JUNK_IMAGE.search(_file_name(image))
    ]
    remove_with_empty_parents(junk, root)


# skip_repeated_images

# The parts of an address that only say the size or the crop of the image.
_SIZE = re.compile(
    r"(?:[-_@,]|(?<=/))(?:[wh]\d{3,4}|\d{2,4}x\d{2,4}|\d{3,4}x|[1-4]x|r\d\.\d+|q\d{2,3}"
    r"|fp[xy]\d+(?:\.\d+)?|ci\d+x\d+|scaled)(?![A-Za-z0-9])"
    r"|(?<=[?&])(?:(?:w|h|width|height|q|quality|dpr|resize|size)=\d[\d.,x]*(?=&|\Z)"
    r"|(?:fit|crop)=[^&]*)",
    re.ASCII,
)
_WIDTH_AND_HEIGHT = re.compile(r"(?<!\d)(\d{2,4})x(\d{2,4})(?!\d)", re.ASCII)
_WIDTH = re.compile(r"(?:[-_@,/]w?|[?&]w(?:idth)?=)(\d{2,4})(?:x\d*)?(?![A-Za-z0-9])")


def _is_larger(image: Element, other: Element) -> bool:
    """Whether an image is larger, by its attributes or else by its address."""
    widths = [_side(image, "width"), _side(other, "width")]
    if float("inf") in widths:
        found = [_WIDTH.findall(i.getAttribute("src") or "") for i in (image, other)]
        if not all(found):
            return False
        widths = [float(numbers[-1]) for numbers in found]
    return widths[0] > widths[1]


def _shape(source: str) -> float:
    """The proportions of an image, if its address has them."""
    found = _WIDTH_AND_HEIGHT.findall(source)
    width, height = map(int, found[-1]) if found else (0, 1)
    return round(width / (height or 1), 1)


def skip_repeated_images(root: ParentNode) -> None:
    """Of the copies of an image for several screens, keep only the largest.

    Some sites have one for computers and one for phones, and hide one of them with
    CSS. They have the same description, the same address except for the size, and no
    text between them. Without a description, they need the same proportions too.
    """
    seen: dict[tuple[str, str | float], Element] = {}
    repeated: list[Element] = []
    for node in root.descendants():
        if isinstance(node, Text) and node.textContent.strip():
            seen.clear()
        if not isinstance(node, Element) or node.localName != "img":
            continue
        source = (node.getAttribute("src") or "").strip()
        if not source or source.startswith("data:"):
            continue
        address, sizes = _SIZE.subn("", source)
        if not sizes and not 100 <= _side(node, "width") < float("inf"):
            continue  # it can be an icon or an emoji, which are repeated on purpose
        key = address, (node.getAttribute("alt") or "").strip() or _shape(source)
        other = seen.get(key)
        if other is None:
            seen[key] = node
        elif _is_larger(node, other):
            seen[key] = node
            repeated.append(other)
        else:
            repeated.append(node)
    remove_with_empty_parents(repeated, root)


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
# How much of an article full of menus the whole page has to keep to replace it; less
# if there is a paragraph to read.
_WHOLE_ENOUGH = 0.4
_WHOLE_ENOUGH_PROSE = 0.2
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
_PLAYERS = ("iframe", "object", "embed")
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
_MENU_ROLES = frozenset(["navigation", "menu", "menubar"])
_SKIP_LINK = re.compile(
    r"\b(?:skip-?(?:links?|nav|main|content|to|to-?content)|screen-reader-shortcut)\b",
    re.IGNORECASE,
)
# What a later attempt adds to the article is not of the article if this much of it are
# links, and the rest of the text grows less than this.
_ADDED_LINKS = 0.5
_ADDED_REST = 0.25
# A box of text: its tag, and how much of it is in paragraphs. And the score of one with
# more of the article, against the one of its main box: the share that Readability.js
# asks for, without its minimum of 10.
_TEXT_BOXES = frozenset(["DIV", "SECTION", "ARTICLE"])
_TEXT_BOX_PARAGRAPHS = 0.8
_SIBLING_SCORE = 0.2
# The attributes that do not say what a box is for.
_NOT_KIND = frozenset(["id", "style", "dir", "lang", "align"])
# Links to these are documents of the article, and not other pages.
_DOCUMENT = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|od[pst]|zip)\b", re.IGNORECASE)
_BREADCRUMBS = re.compile(r"\bbread-?crumbs?\b", re.IGNORECASE)
_COPYRIGHT = re.compile(r"\bcopyright\b", re.IGNORECASE)
_NAVIGATION = re.compile(r"\b(?:nav|navbar|navigation|menu)\b", re.IGNORECASE)
# A line that is this many times in a row, to move across the screen, and what the box
# of those lines can have besides them.
_TICKER_TIMES = 3
_TICKER_LINE = 20
_TICKER_REST = 40
_TICKER_LINKS = 0.8
_TICKER_LINES = frozenset(["P", "DIV", "SPAN", "LI", "A"])
# A box longer than this is not only breadcrumbs or a copyright.
_SMALL_BOX = 300
# How much of the path of a page are links: the last step can have none.
_PATH_LINKS = 0.3
# At the end of an article: how many pieces to remove at most; how many headings, as
# more than that are a list, such as a programme; and the length of a heading that is
# not a paragraph written as one.
_TRIMS = 20
_LAST_HEADINGS = 2
_SHORT_HEADING = 40
_SENTENCE_END = re.compile("[.!?\u2026\u3002\uff01\uff1f\u061f\u0964]\\W*\\Z")
_COPYRIGHT_TEXT = re.compile(r"©|\(c\)|copyright|all rights reserved", re.IGNORECASE)


def _name(node: Element) -> str:
    return f"{node.className} {node.id}".replace("_", "-")


def _is_menu(node: Element) -> bool:
    return node.tagName == "NAV" or node.getAttribute("role") in _MENU_ROLES


def _is_skip_link(link: Element) -> bool:
    """Whether it is a "skip to content", for those who read with the keyboard."""
    address = link.getAttribute("href") or ""
    return address.startswith("#") and bool(_SKIP_LINK.search(_name(link)))


def _is_link_list(node: Element) -> bool:
    return (
        link_length(node) > len(text_of(node)) * 0.6
        and len(node.getElementsByTagName("a")) > 2
    )


def _menus(root: Element) -> list[Element]:
    """The menus of a page, without the ones inside other menus."""
    found = [n for n in root.descendants() if isinstance(n, Element) and _is_menu(n)]
    return [menu for menu in found if not any(map(_is_menu, ancestors(menu)))]


def remove_menus(root: Element) -> None:
    remove_with_empty_parents(_menus(root), root)
    remove_skip_links(root)


def remove_skip_links(root: Element) -> None:
    links = root.getElementsByTagName("a")
    remove_with_empty_parents(filter(_is_skip_link, links), root)


def remove_breadcrumbs(root: Element) -> None:
    """Remove the path of the page in the site, such as "Home > Sport > Tennis".

    The name is not enough: an article can be in a box called "has-breadcrumbs".
    """
    found = [
        node
        for node in root.descendants()
        if isinstance(node, Element)
        and _BREADCRUMBS.search(f"{_name(node)} {node.getAttribute('aria-label')}")
        and len(text_of(node)) < _SMALL_BOX
        and link_length(node) >= max(1, len(text_of(node)) * _PATH_LINKS)
        and not any(map(is_prose, node.getElementsByTagName("p")))
    ]
    remove_with_empty_parents(found, root)


def remove_tickers(root: Element) -> None:
    """Remove the boxes of breaking news, which repeat a line to move it.

    All of the box is a link to the news. The lines that are repeated in a song, a list
    of exercises or a log are not.
    """
    found: list[Element] = []
    for box in [n for n in root.descendants() if isinstance(n, Element)]:
        if box.tagName in ("TD", "TH"):
            continue
        times, last = 0, ""
        for child in box.children:
            line = text_of(child) if child.tagName in _TICKER_LINES else ""
            times = times + 1 if line and line == last else 1
            last = line
            if times >= _TICKER_TIMES and len(line) >= _TICKER_LINE:
                break
        else:
            continue
        lines = sum(len(line) for c in box.children if (line := text_of(c)) == last)
        ticker = None
        for parent in [box, *ancestors(box)]:
            if (
                parent is root
                or parent.tagName in ("MAIN", "ARTICLE", "BODY")
                or len(text_of(parent)) - lines > _TICKER_REST
            ):
                break
            ticker = parent
        if ticker is None or ticker.getElementsByTagName("img"):
            continue
        in_link = any(parent.tagName == "A" for parent in ancestors(ticker))
        if in_link or link_length(ticker) >= len(text_of(ticker)) * _TICKER_LINKS:
            found.append(ticker)
    remove_with_empty_parents(found, root)


def _last_piece(root: Element) -> Element | None:
    """The element with the last text, image or line of an article."""
    last: Element | None = None
    for node in root.descendants():
        if isinstance(node, Element):
            if node.localName in MEDIA or node.localName == "hr":
                last = node
        elif isinstance(node, Text) and node.data.strip():
            last = node.parentNode if isinstance(node.parentNode, Element) else None
    return last


def _is_teasers(box: Element) -> bool:
    """Whether it is a box with a title, and then the titles of other pages, each one
    with its image. Without images, it can be a list of links by the author.
    """
    if box.localName == "table" or box.getElementsByTagName("table"):
        return False
    titles = [t for t in box.getElementsByTagName(*HEADINGS) if text_of(t)]
    linked = [link_length(title) >= len(text_of(title)) for title in titles]
    has_title = len(linked) > 1 and not linked[0] and all(linked[1:])
    images = len(box.getElementsByTagName("img"))
    return has_title and images >= len(linked) - 1 and _is_link_list(box)


def _is_copyright(box: Element) -> bool:
    """Whether it is the line with the copyright of the site, and not a section about it
    or the credit of an image.
    """
    text = text_of(box)
    return (
        bool(_COPYRIGHT.search(_name(box)))
        and len(text) < _SMALL_BOX
        and bool(_COPYRIGHT_TEXT.search(text))
        and not box.getElementsByTagName(*HEADINGS)
        and not any(parent.localName == "figure" for parent in ancestors(box))
    )


def _follows_image(node: Element, root: Element) -> bool:
    """Whether what is just before a node is an image."""
    image = False
    for other in root.descendants():
        if other is node:
            break
        if isinstance(other, Element):
            image = image or other.localName in MEDIA
        elif isinstance(other, Text) and other.data.strip():
            image = False
    return image


def _last_headings(root: Element) -> int:
    """How many headings there are at the end, with nothing between them."""
    count = 0
    for node in root.descendants():
        if isinstance(node, Element):
            if node.localName in HEADINGS:
                count += 1
            elif node.localName in MEDIA:
                count = 0
        elif (
            isinstance(node, Text)
            and node.data.strip()
            and not any(parent.localName in HEADINGS for parent in ancestors(node))
        ):
            count = 0
    return count


def _is_after_article(node: Element, last: Element, root: Element) -> bool:
    if node.localName == "hr":
        return True
    if node.localName in HEADINGS:
        return (
            last.localName not in MEDIA
            and len(text_of(node)) <= _SHORT_HEADING
            and not _SENTENCE_END.search(text_of(node))
            and not node.getElementsByTagName("a")  # one of a list of titles
            and _last_headings(root) <= _LAST_HEADINGS
        )
    if node.localName not in _BLOCKS:
        return False
    return _is_teasers(node) or (_is_copyright(node) and not _follows_image(node, root))


def trim_end(root: Element) -> None:
    """Remove what is left after the text: a line, a heading with nothing below it, the
    copyright of the site or the titles of other pages.
    """
    for _ in range(_TRIMS):
        last = _last_piece(root)
        if last is None or last is root:
            return
        length = len(text_of(root))
        for node in [last, *ancestors(last)]:
            if node is root:
                return
            if _is_after_article(node, last, root):
                if len(text_of(node)) == length:
                    return  # there is nothing else
                remove_with_empty_parents([node], root)
                break


def tidy_article(article: Element) -> Element | None:
    """The article without the links to skip a part of the page and the breadcrumbs, or
    None if there is nothing else.
    """
    remove_skip_links(article)
    remove_breadcrumbs(article)
    return None if _is_empty(article) else article


def _is_piece_of_menu(article: Element) -> bool:
    """Whether all that was found are a few links of a menu that has no <nav>."""
    return (
        len(text_of(article)) < _WHOLE_MAX
        and _is_link_list(article)
        and any(
            _NAVIGATION.search(_name(box))
            for box in article.getElementsByTagName("div", "ul", "ol")
        )
    )


# tidy_article


def is_text_box(node: Element) -> bool:
    """Whether a box has paragraphs to read and little else."""
    if node.tagName not in _TEXT_BOXES or not is_prose(node):
        return False
    paragraphs = sum(len(text_of(p)) for p in node.getElementsByTagName("p"))
    return paragraphs >= len(text_of(node)) * _TEXT_BOX_PARAGRAPHS


def _kind(box: Element) -> dict[str, str]:
    """What a page says of a box, except what is only of that one, as its position."""
    return {
        name: value.strip()
        for name, value in box.attributes.items()
        if name not in _NOT_KIND
        and value.strip()
        and (name == "class" or not re.search(r"\d", value))
    }


def is_more_text(sibling: Element, article: Element) -> bool:
    """Whether a box next to the article, which is a text box, is more of its text.

    Some sites put every few paragraphs in a box, with the ads between them.
    Readability.js joins those with a score of 10 or more, and in a short article one or
    two paragraphs do not get there. The page has to say that both boxes are of the same
    kind: if they have no class or the like, the other can be a notice about cookies.
    """
    return (
        sibling.contentScore is not None
        and sibling.contentScore >= (article.contentScore or 0) * _SIBLING_SCORE
        and sibling.tagName == article.tagName
        and bool(kind := _kind(article))
        and kind == _kind(sibling)
        and is_text_box(sibling)
    )


def _documents(node: Element) -> int:
    links = node.getElementsByTagName("a")
    return sum(bool(_DOCUMENT.search(a.getAttribute("href") or "")) for a in links)


def choose_attempt(attempts: Iterable[Element], article: Element) -> Element:
    """The first attempt that already had the article, or else `article`.

    When Readability.js finds less than 500 characters, it tries again with fewer
    filters. In a short article, what gets it there can be the links to other pages.
    """
    length = len(text_of(article))
    rest = length - link_length(article)
    for attempt in attempts:
        if attempt is article:
            break
        added = length - len(text_of(attempt))
        attempt_rest = len(text_of(attempt)) - link_length(attempt)
        added_rest = rest - attempt_rest
        if (
            added > 0
            and added - added_rest >= added * _ADDED_LINKS
            and added_rest <= attempt_rest * _ADDED_REST
            and any(map(is_prose, attempt.getElementsByTagName("p")))
            and _documents(attempt) == _documents(article)
        ):
            return attempt
    return article


def _video(player: Element) -> str:
    return player.getAttribute("src") or player.getAttribute("data") or ""


def whole_page(body: Element, article: Element | None) -> Element:
    """The page without its menus and the like, for those that are not articles.

    `article` is the little that was found, whose images and videos are kept.
    """
    players = article.getElementsByTagName(*_PLAYERS) if article else []
    videos = {_video(player) for player in players} - {""}
    for node in body.getElementsByTagName(*_NOT_CONTENT):
        if node.localName not in _PLAYERS or _video(node) not in videos:
            node.remove()
    remove_menus(body)
    for node in body.getElementsByTagName(*_BLOCKS):
        name = _name(node)
        if _COMMENTS.search(name) or (
            _BOILERPLATE.search(name) and len(text_of(node)) < 1000
        ):
            node.remove()
    # The inner ones first: the links of a box are no reason to remove the page.
    for node in reversed(body.getElementsByTagName(*_BLOCKS)):
        if _is_link_list(node):
            node.remove()
    skip_junk_images(body)
    images = body.getElementsByTagName("img")
    names = Counter(map(_file_name, images))
    found = article.getElementsByTagName("img") if article else []
    sources = {image.getAttribute("src") for image in found}
    junk: list[Element] = []
    for image in images:
        name = _file_name(image)
        if image.getAttribute("src") in sources:
            continue
        if (
            names[name] > 1  # icons are used more than once
            or not (image.getAttribute("alt") or "").strip()  # only decoration
            or _is_smaller(image, 100)
            or _PAGE_JUNK_IMAGE.search(name)
            or any(_AVATAR.search(parent.className) for parent in ancestors(image))
        ):
            junk.append(image)
    remove_with_empty_parents(junk, body)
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
            and isinstance(node, Text)
            and node.textContent.strip()
            and all(parent is not last for parent in ancestors(node))
        ):
            last = None
    if last is not None:
        last.remove()


def _is_mostly_menus(article: Element, threshold: int) -> bool:
    """Whether there are menus in it, and too little besides them and the links."""
    menus = _menus(article)
    in_menus = sum(len(text_of(menu)) for menu in menus)
    in_links = link_length(article) - sum(map(link_length, menus))
    rest = len(text_of(article)) - in_menus - in_links
    return bool(menus) and rest < max(threshold, in_menus)


def choose_page(
    article: Element | None, whole: Element, threshold: int, *, tidy: bool = False
) -> Element | None:
    """The article, or the whole page if the page was not an article.

    When Readability.js finds less than `threshold` characters, it ends up taking all
    of the page, and what makes it long are the menus.

    With `tidy`, the article is tidied too, but after looking for menus: the breadcrumbs
    can be what tells that the text is missing.
    """
    has_menus = article is not None and _is_mostly_menus(article, threshold)
    if article is not None and tidy:
        article = tidy_article(article)
    if article is not None and _is_piece_of_menu(article) and text_of(whole):
        article = None
    if article is None or not has_menus:
        return whole if is_too_little(article, whole) else article
    # The page of a forum, say, is a list of links, and `whole` does not have them.
    remove_menus(article)
    has_prose = any(map(is_prose, whole.getElementsByTagName("p")))
    enough = _WHOLE_ENOUGH_PROSE if has_prose else _WHOLE_ENOUGH
    if len(text_of(whole)) > len(text_of(article)) * enough:
        return whole
    return article if text_of(article) or article.getElementsByTagName(*MEDIA) else None


def is_too_little(article: Element | None, whole: Element) -> bool:
    """Whether an article is so short that the page was not one."""
    length = len(text_of(article)) if article else 0
    return length < _WHOLE_MAX and length < len(text_of(whole)) * _WHOLE_RATIO
