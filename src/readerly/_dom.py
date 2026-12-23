"""The part of the DOM that Readability.js uses, with the DOM's own names.

Nodes are linked as in a browser (parent, siblings, first and last child), and
text is a node of its own, so the ported code can follow the original.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from readerly._css import inline_style
from readerly._url import resolve

HTML = "html"
SVG = "svg"
MATHML = "math"

VOID_ELEMENTS = frozenset(
    [
        *("area", "base", "basefont", "bgsound", "br", "col", "embed", "frame"),
        *("hr", "img", "input", "keygen", "link", "meta", "param", "source"),
        *("track", "wbr"),
    ]
)
# Their text is serialized as it is. No <noscript>: that is only for documents
# with scripting enabled.
RAW_TEXT_ELEMENTS = frozenset(
    ["style", "script", "xmp", "iframe", "noembed", "noframes", "plaintext"]
)

# What String.prototype.trim() and \s match in JavaScript. Python's strip() and
# \s also take \x1c-\x1f and \x85, and leave \ufeff out.
JS_WHITESPACE = (
    "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008"
    "\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def escape_text(text: str) -> str:
    text = text.replace("&", "&amp;").replace("\xa0", "&nbsp;")
    return text.replace("<", "&lt;").replace(">", "&gt;")


def escape_attribute(value: str) -> str:
    return escape_text(value).replace('"', "&quot;")


class Node:
    """A node without children: the base of the others."""

    __slots__ = ("nextSibling", "parentNode", "previousSibling")

    ELEMENT_NODE = 1
    TEXT_NODE = 3
    COMMENT_NODE = 8
    DOCUMENT_NODE = 9

    nodeType = 0

    def __init__(self) -> None:
        self.parentNode: ParentNode | None = None
        self.previousSibling: Node | None = None
        self.nextSibling: Node | None = None

    @property
    def tagName(self) -> str:
        """Empty where the DOM says undefined: in all nodes but elements."""
        return ""

    @property
    def textContent(self) -> str:
        raise NotImplementedError

    @property
    def childNodes(self) -> list[Node]:
        return []

    @property
    def nextElementSibling(self) -> Element | None:
        node = self.nextSibling
        while node is not None and node.nodeType != 1:
            node = node.nextSibling
        return node  # type: ignore[return-value]

    @property
    def previousElementSibling(self) -> Element | None:
        node = self.previousSibling
        while node is not None and node.nodeType != 1:
            node = node.previousSibling
        return node  # type: ignore[return-value]

    def remove(self) -> None:
        parent = self.parentNode
        if parent is None:
            return
        previous, following = self.previousSibling, self.nextSibling
        if previous is None:
            parent.firstChild = following
        else:
            previous.nextSibling = following
        if following is None:
            parent.lastChild = previous
        else:
            following.previousSibling = previous
        self.parentNode = self.previousSibling = self.nextSibling = None
        parent.forgetText()

    def cloneNode(self) -> Node:
        """A copy of the node alone, without its children."""
        raise NotImplementedError


class CharacterData(Node):
    __slots__ = ("data",)

    def __init__(self, data: str) -> None:
        super().__init__()
        self.data = data

    @property
    def textContent(self) -> str:
        return self.data

    def cloneNode(self) -> Node:
        return type(self)(self.data)


class Text(CharacterData):
    __slots__ = ()
    nodeType = Node.TEXT_NODE


class Comment(CharacterData):
    __slots__ = ()
    nodeType = Node.COMMENT_NODE


class ParentNode(Node):
    """What Document, DocumentFragment and Element share."""

    __slots__ = ("_text", "contentScore", "firstChild", "innerText", "lastChild")

    # Longer texts are not remembered, so that many nested elements do not keep a
    # copy each.
    MAX_REMEMBERED = 1 << 16

    def __init__(self) -> None:
        super().__init__()
        self.firstChild: Node | None = None
        self.lastChild: Node | None = None
        # `node.readability.contentScore` in Readability.js; None if the node
        # has no `readability` object.
        self.contentScore: float | None = None
        # Readability asks for the same texts again and again. These two last until
        # something changes under the node.
        self._text: str | None = None
        # Trimmed and with its spaces joined, and its length in JavaScript.
        self.innerText: tuple[str, int] | None = None

    def forgetText(self) -> None:
        node: ParentNode | None = self
        while node is not None:
            node._text = node.innerText = None
            node = node.parentNode

    @property
    def childNodes(self) -> list[Node]:
        nodes = []
        node = self.firstChild
        while node is not None:
            nodes.append(node)
            node = node.nextSibling
        return nodes

    @property
    def children(self) -> list[Element]:
        return [node for node in self.childNodes if isinstance(node, Element)]

    @property
    def firstElementChild(self) -> Element | None:
        node = self.firstChild
        if node is None or node.nodeType == 1:
            return node  # type: ignore[return-value]
        return node.nextElementSibling

    def descendants(self) -> Iterator[Node]:
        """All the nodes under this one, in document order.

        The tree must not change while it is being walked.
        """
        node: Node | None = self.firstChild
        while node is not None:
            yield node
            if isinstance(node, ParentNode) and node.firstChild is not None:
                node = node.firstChild
                continue
            while node.nextSibling is None:
                node = node.parentNode
                if node is None or node is self:
                    return
            node = node.nextSibling

    @property
    def textContent(self) -> str:
        text = self._text
        if text is None:
            text = "".join([n.data for n in self.descendants() if type(n) is Text])
            if len(text) <= self.MAX_REMEMBERED:
                self._text = text
        return text

    def getElementsByTagName(self, *names: str) -> list[Element]:
        """The descendants with any of these names. A list, not a live one."""
        return [
            node
            for node in self.descendants()
            if type(node) is Element and node.localName in names
        ]

    def appendChild(self, node: Node) -> None:
        node.remove()
        last = self.lastChild
        node.parentNode = self
        node.previousSibling = last
        if last is None:
            self.firstChild = node
        else:
            last.nextSibling = node
        self.lastChild = node
        self.forgetText()

    def insertBefore(self, node: Node, reference: Node | None) -> None:
        if reference is None:
            self.appendChild(node)
            return
        if node is reference:
            return
        node.remove()
        previous = reference.previousSibling
        node.parentNode = self
        node.previousSibling = previous
        node.nextSibling = reference
        reference.previousSibling = node
        if previous is None:
            self.firstChild = node
        else:
            previous.nextSibling = node
        self.forgetText()

    def replaceChild(self, node: Node, child: Node) -> None:
        """Put `node`, taken from wherever it is, in the place of `child`."""
        following = child.nextSibling
        if following is node:
            following = node.nextSibling
        child.remove()
        self.insertBefore(node, following)

    def replaceChildren(self, nodes: Iterable[Node]) -> None:
        while self.firstChild is not None:
            self.firstChild.remove()
        for node in nodes:
            self.appendChild(node)

    @property
    def innerHTML(self) -> str:
        out: list[str] = []
        # Nodes to write, last first; a string is a closing tag.
        root = self.content if isinstance(self, Element) and self.content else self
        raw = isinstance(self, Element) and self.isRawText
        pending: list[Node | str] = list(reversed(root.childNodes))
        while pending:
            node = pending.pop()
            if isinstance(node, str):
                out.append(node)
            elif isinstance(node, Text):
                parent = node.parentNode
                raw = isinstance(parent, Element) and parent.isRawText
                out.append(node.data if raw else escape_text(node.data))
            elif isinstance(node, Comment):
                out.append(f"<!--{node.data}-->")
            elif isinstance(node, Element):
                name = node.localName
                out.append("<" + name)
                for key, value in node.attributes.items():
                    out.append(f' {key}="{escape_attribute(value)}"')
                out.append(">")
                if node.namespace == HTML and name in VOID_ELEMENTS:
                    continue
                pending.append(f"</{name}>")
                pending.extend(reversed((node.content or node).childNodes))
        return "".join(out)


class DocumentFragment(ParentNode):
    __slots__ = ()
    nodeType = 11


class Element(ParentNode):
    __slots__ = (
        "_tagName",
        "attributes",
        "content",
        "isDataTable",
        "localName",
        "namespace",
        "ownerDocument",
    )

    nodeType = Node.ELEMENT_NODE

    def __init__(
        self,
        ownerDocument: Document,
        localName: str,
        namespace: str = HTML,
        attributes: dict[str, str] | None = None,
    ) -> None:
        # Not super().__init__(): there are many elements, and this is faster.
        self.parentNode = None
        self.previousSibling = None
        self.nextSibling = None
        self.firstChild = None
        self.lastChild = None
        self.contentScore = None
        self._text = None
        self.innerText = None
        self.ownerDocument = ownerDocument
        self.localName = localName
        self.namespace = namespace
        self.attributes = {} if attributes is None else attributes
        self._tagName = localName.upper() if namespace == HTML else localName
        # The children of a <template> hang from here, not from the element.
        self.content = (
            DocumentFragment()
            if localName == "template" and namespace == HTML
            else None
        )
        # `_readabilityDataTable` in Readability.js.
        self.isDataTable = False

    @property
    def tagName(self) -> str:
        return self._tagName

    @property
    def nodeName(self) -> str:
        return self._tagName

    @property
    def isRawText(self) -> bool:
        return self.namespace == HTML and self.localName in RAW_TEXT_ELEMENTS

    def getAttribute(self, name: str) -> str | None:
        return self.attributes.get(name)

    def setAttribute(self, name: str, value: str) -> None:
        self.attributes[name] = value

    def removeAttribute(self, name: str) -> None:
        self.attributes.pop(name, None)

    def hasAttribute(self, name: str) -> bool:
        return name in self.attributes

    @property
    def id(self) -> str:
        return self.attributes.get("id", "")

    @property
    def className(self) -> str:
        if self.namespace == SVG:
            # An object in the DOM; this is what it gives as a string.
            return "[object SVGAnimatedString]"
        return self.attributes.get("class", "")

    @property
    def src(self) -> str:
        """The absolute URL of an <img>; empty in other elements."""
        value = self.attributes.get("src")
        if value is None or self._tagName != "IMG":
            return ""
        url = resolve(value, self.ownerDocument.baseURI)
        return value if url is None else url

    @property
    def srcset(self) -> str:
        return self.attributes.get("srcset", "") if self._tagName == "IMG" else ""

    def style(self, name: str) -> str:
        """The value of `display` or `visibility` in the style attribute."""
        value = self.attributes.get("style")
        # MathML elements have no `style` object.
        if not value or name not in value or self.namespace == MATHML:
            return ""
        return inline_style(value, name)

    def cloneNode(self) -> Element:
        return Element(
            self.ownerDocument, self.localName, self.namespace, dict(self.attributes)
        )


class Document(ParentNode):
    __slots__ = ("documentURI",)

    nodeType = Node.DOCUMENT_NODE

    def __init__(self, url: str | None = None) -> None:
        super().__init__()
        self.documentURI = (resolve(url) if url else None) or "about:blank"

    @property
    def baseURI(self) -> str:
        for base in self.getElementsByTagName("base"):
            href = base.getAttribute("href")
            if href is not None and base.namespace == HTML:
                url = resolve(href, self.documentURI)
                if url is None or url.startswith(("data:", "javascript:")):
                    break
                return url
        return self.documentURI

    @property
    def documentElement(self) -> Element | None:
        return self.firstElementChild

    @property
    def body(self) -> Element | None:
        root = self.documentElement
        for child in root.children if root is not None else []:
            if child.tagName in ("BODY", "FRAMESET"):
                return child
        return None

    @property
    def title(self) -> str:
        for title in self.getElementsByTagName("title"):
            if title.namespace == HTML:
                text = "".join(n.data for n in title.childNodes if type(n) is Text)
                return re.sub("[\t\n\f\r ]+", " ", text).strip(" ")
        return ""

    def createElement(self, name: str) -> Element:
        return Element(self, name.lower())

    def createTextNode(self, data: str) -> Text:
        return Text(data)
