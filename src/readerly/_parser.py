"""HTML source to the DOM of _dom.py.

lxml does the parsing. libxml2 reads tags, attributes and entities as browsers do,
but it builds the tree with older rules, so the differences that matter for an
article are put right here, while its tree is copied.
"""

from __future__ import annotations

import re

from lxml import etree

from readerly._dom import (
    HTML,
    MATHML,
    SVG,
    VOID_ELEMENTS,
    Comment,
    Document,
    Element,
    Node,
    ParentNode,
    Text,
)

_SPACE = "\t\n\f\r "

# libxml2 lowercases all names; HTML gives these ones their capitals back.
# https://html.spec.whatwg.org/multipage/parsing.html#adjust-svg-attributes
_SVG_NAMES = {
    name.lower(): name
    for name in [
        "altGlyph",
        "altGlyphDef",
        "altGlyphItem",
        "animateColor",
        "animateMotion",
        "animateTransform",
        "clipPath",
        "feBlend",
        "feColorMatrix",
        "feComponentTransfer",
        "feComposite",
        "feConvolveMatrix",
        "feDiffuseLighting",
        "feDisplacementMap",
        "feDistantLight",
        "feDropShadow",
        "feFlood",
        "feFuncA",
        "feFuncB",
        "feFuncG",
        "feFuncR",
        "feGaussianBlur",
        "feImage",
        "feMerge",
        "feMergeNode",
        "feMorphology",
        "feOffset",
        "fePointLight",
        "feSpecularLighting",
        "feSpotLight",
        "feTile",
        "feTurbulence",
        "foreignObject",
        "glyphRef",
        "linearGradient",
        "radialGradient",
        "textPath",
    ]
}
_SVG_ATTRIBUTES = {
    name.lower(): name
    for name in [
        "attributeName",
        "attributeType",
        "baseFrequency",
        "baseProfile",
        "calcMode",
        "clipPathUnits",
        "diffuseConstant",
        "edgeMode",
        "filterUnits",
        "glyphRef",
        "gradientTransform",
        "gradientUnits",
        "kernelMatrix",
        "kernelUnitLength",
        "keyPoints",
        "keySplines",
        "keyTimes",
        "lengthAdjust",
        "limitingConeAngle",
        "markerHeight",
        "markerUnits",
        "markerWidth",
        "maskContentUnits",
        "maskUnits",
        "numOctaves",
        "pathLength",
        "patternContentUnits",
        "patternTransform",
        "patternUnits",
        "pointsAtX",
        "pointsAtY",
        "pointsAtZ",
        "preserveAlpha",
        "preserveAspectRatio",
        "primitiveUnits",
        "refX",
        "refY",
        "repeatCount",
        "repeatDur",
        "requiredExtensions",
        "requiredFeatures",
        "specularConstant",
        "specularExponent",
        "spreadMethod",
        "startOffset",
        "stdDeviation",
        "stitchTiles",
        "surfaceScale",
        "systemLanguage",
        "tableValues",
        "targetX",
        "targetY",
        "textLength",
        "viewBox",
        "viewTarget",
        "xChannelSelector",
        "yChannelSelector",
        "zoomAndPan",
    ]
}
# Inside these, the elements are HTML again.
_HTML_INSIDE = {
    SVG: frozenset(["foreignObject", "desc", "title"]),
    MATHML: frozenset(["mi", "mo", "mn", "ms", "mtext", "annotation-xml"]),
}
# libxml2 gives these attributes their own name as the value if they have none.
_BOOLEAN_ATTRIBUTES = frozenset(
    [
        "checked",
        "compact",
        "declare",
        "defer",
        "disabled",
        "ismap",
        "multiple",
        "nohref",
        "noresize",
        "noshade",
        "nowrap",
        "readonly",
        "selected",
    ]
)
_TABLE_PARENTS = {"tr": "tbody", "col": "colgroup"}
# The newline that starts them is not part of their text.
_SKIP_NEWLINE = frozenset(["pre", "listing", "textarea"])
# Each alternative takes all it can, up to the end if something is not closed, so that
# no page makes them slow.
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_BODY_TAG = re.compile(
    r"""<!--.*?(?:-->|\Z)|<(script|style)\b.*?(?:</\1|\Z)"""
    r"""|(<body\s(?:[^>"']|"[^"]*"|'[^']*')*+>)|<body\b.*?(?:>|\Z)""",
    re.IGNORECASE | re.DOTALL,
)
# What can come before the content of the <body>, as whole as it can be taken.
_BEFORE_BODY = re.compile(
    r"""[\t\n\f\r \ufeff]+|<!--.*?(?:-->|\Z)|<[!?][^>]*(?:>|\Z)"""
    r"""|<(script|style|title|noscript|template|noframes)\b.*?(?:</\1\s*>|\Z)"""
    r"""|</?(?:html|head|meta|link|base|basefont|bgsound)\b"""
    r"""(?:[^>"']|"[^"]*"|'[^']*')*+>""",
    re.IGNORECASE | re.DOTALL,
)
# All that a <noscript> can have in the <head>.
_HEAD_NOSCRIPT = frozenset(["basefont", "bgsound", "link", "meta", "noframes", "style"])


def _namespace(name: str, parent: ParentNode) -> str:
    if name == "svg":
        return SVG
    if name == "math":
        return MATHML
    if (
        isinstance(parent, Element)
        and parent.namespace != HTML
        and parent.localName not in _HTML_INSIDE[parent.namespace]
    ):
        return parent.namespace
    return HTML


def _from(node: Node | None) -> list[Node]:
    """The node and the siblings after it."""
    nodes = []
    while node is not None:
        nodes.append(node)
        node = node.nextSibling
    return nodes


class _Builder:
    def __init__(self, html: str, url: str | None) -> None:
        self.html = html.replace("\0", "")
        self.doc = Document(url)
        self.written_booleans: dict[str, bool] = {}
        # The <tbody> and <colgroup> elements that are not in the source.
        self.added: set[Node] = set()

    def has_written_value(self, name: str) -> bool:
        """Whether the source says nowrap="nowrap", and not just nowrap."""
        if name not in self.written_booleans:
            pattern = rf"""\s{name}\s*=\s*["']?{name}\b"""
            found = re.search(pattern, self.html, re.IGNORECASE)
            self.written_booleans[name] = found is not None
        return self.written_booleans[name]

    def element(self, source: etree._Element, parent: ParentNode) -> Element:
        name = str(source.tag)
        namespace = _namespace(name, parent)
        attributes = {str(key): str(value) for key, value in source.items()}
        if namespace == SVG:
            name = _SVG_NAMES.get(name, name)
            attributes = {_SVG_ATTRIBUTES.get(k, k): v for k, v in attributes.items()}
        for key in _BOOLEAN_ATTRIBUTES.intersection(attributes):
            if attributes[key] == key and not self.has_written_value(key):
                attributes[key] = ""
        return Element(self.doc, name, namespace, attributes)

    def copy(self, source: etree._Element, target: ParentNode) -> None:
        """Append a copy of `source` and what it contains to `target`."""
        pending: list[tuple[etree._Element | str, ParentNode]] = [(source, target)]
        while pending:
            item, parent = pending.pop()
            if isinstance(item, str):
                self.append_text(item, parent)
                continue
            if isinstance(item, etree._Comment):
                parent.appendChild(Comment(item.text or ""))
                continue
            if not isinstance(item.tag, str):
                continue
            element = self.element(item, parent)
            if element.localName in _TABLE_PARENTS:
                parent = self.table_part(parent, _TABLE_PARENTS[element.localName])
            parent.appendChild(element)
            inside: ParentNode = element.content or element
            if element.namespace == HTML and element.localName in VOID_ELEMENTS:
                # libxml2 does not know that <source>, <track> and <wbr> are empty.
                inside = parent
            children: list[tuple[etree._Element | str, ParentNode]] = []
            text = item.text or ""
            if element.namespace == HTML and element.localName in _SKIP_NEWLINE:
                text = text.removeprefix("\n")
            if text:
                children.append((text, inside))
            for child in item:
                children.append((child, inside))
                if child.tail:
                    children.append((child.tail, inside))
            pending.extend(reversed(children))

    def append_text(self, text: str, parent: ParentNode) -> None:
        last = parent.lastChild
        if last in self.added and not text.strip(_SPACE):
            assert isinstance(last, Element)
            parent, last = last, last.lastChild
        if isinstance(last, Text):
            last.data += text
        else:
            parent.appendChild(Text(text))

    def table_part(self, parent: ParentNode, name: str) -> ParentNode:
        """Where to put a row or a column: browsers add the <tbody> or <colgroup>
        that is missing.
        """
        if not isinstance(parent, Element) or parent.localName != "table":
            return parent
        last = parent.lastChild
        if isinstance(last, Element) and last in self.added and last.localName == name:
            return last
        part = self.doc.createElement(name)
        self.added.add(part)
        parent.appendChild(part)
        return part

    def build(self) -> Document:
        doc = self.doc
        data = self.with_body_tag().encode("utf-8", "replace")
        if data.strip():
            parser = etree.HTMLParser(encoding="utf-8", huge_tree=True)
            root = etree.fromstring(data, parser)
            if root is not None:
                self.copy(root, doc)
        html = doc.documentElement
        if html is None:
            html = doc.createElement("html")
            doc.appendChild(html)
        if not any(child.localName == "head" for child in html.children):
            html.insertBefore(doc.createElement("head"), html.firstChild)
        if doc.body is None:
            html.appendChild(doc.createElement("body"))
        # The spaces before the <head> are dropped.
        node = html.firstChild
        while node is not None and node.tagName != "HEAD":
            following = node.nextSibling
            if isinstance(node, Text):
                node.remove()
            node = following
        self.move_into_body(html)
        self.move_noscript(html)
        self.add_body_attributes()
        return doc

    def with_body_tag(self) -> str:
        """The source with the <body> tag, if it is missing.

        Without it, libxml2 before 2.14 puts the text that starts the body in a <p>.
        lxml for Windows still comes with one of those.
        """
        html, position = self.html, 0
        while match := _BEFORE_BODY.match(html, position):
            position = match.end()
        if position == len(html) or re.match(
            r"<(?:body|frameset)\b", html[position : position + 10], re.IGNORECASE
        ):
            return html
        return f"{html[:position]}<body>{html[position:]}"

    def move_noscript(self, html: Element) -> None:
        """An image, for example, in a <noscript> of the <head> starts the <body>."""
        head, body = html.firstElementChild, self.doc.body
        assert head is not None and body is not None
        for noscript in head.children:
            if noscript.localName != "noscript":
                continue
            for node in noscript.childNodes:
                if isinstance(node, Comment) or node.tagName.lower() in _HEAD_NOSCRIPT:
                    continue
                if isinstance(node, Text) and not node.data.strip(_SPACE):
                    continue
                first = body.firstChild
                for moving in (*_from(node), *_from(noscript.nextSibling)):
                    body.insertBefore(moving, first)
                return

    def add_body_attributes(self) -> None:
        """libxml2 forgets the <body> tag if something before it, that cannot be in
        the <head>, has already started the body.
        """
        body = self.doc.body
        if body is None or body.attributes:
            return
        for match in _BODY_TAG.finditer(self.html):
            if match[2]:
                tag = etree.fromstring(match[2], etree.HTMLParser()).find("body")
                if tag is not None:
                    body.attributes.update(self.element(tag, body).attributes)
                return

    def move_into_body(self, html: Element) -> None:
        """What comes after </body> is still in the body, spaces included."""
        body = self.doc.body
        assert body is not None
        node = body.nextSibling
        while node is not None:
            following = node.nextSibling
            if isinstance(node, Text):
                node.remove()
                self.append_text(node.data, body)
            elif isinstance(node, Element):
                body.appendChild(node)
            node = following
        # lxml does not give what follows </html>.
        start = max(self.html.rfind("</html"), self.html.rfind("</HTML"))
        end = self.html.find(">", start)
        if start >= 0 and end >= 0:
            text = _COMMENT.sub("", self.html[end + 1 :])
            if text and not text.strip(_SPACE):
                self.append_text(text.replace("\r\n", "\n").replace("\r", "\n"), body)


def parse_document(html: str, url: str | None = None) -> Document:
    return _Builder(html, url).build()


def reparsed_children(source: ParentNode) -> list[Node]:
    """What `element.innerHTML = source.innerHTML` puts in the element.

    It is a copy, but writing and reading HTML joins adjacent texts and drops the
    newline that starts a <pre>.
    """
    result = Element(Document(), "div")
    if isinstance(source, Element) and source.content is not None:
        source = source.content
    pending: list[tuple[Node, ParentNode]] = [
        (node, result) for node in reversed(source.childNodes)
    ]
    while pending:
        node, parent = pending.pop()
        if isinstance(node, Text):
            data = node.data
            last = parent.lastChild
            if isinstance(last, Text):
                last.data += data
                continue
            if (
                last is None
                and isinstance(parent, Element)
                and parent.localName in _SKIP_NEWLINE
            ):
                data = data.removeprefix("\n")
            if data:
                parent.appendChild(Text(data))
            continue
        copy = node.cloneNode()
        parent.appendChild(copy)
        if isinstance(node, Element) and isinstance(copy, Element):
            inside = copy.content or copy
            children = (node.content or node).childNodes
            pending.extend((child, inside) for child in reversed(children))
    return result.childNodes
