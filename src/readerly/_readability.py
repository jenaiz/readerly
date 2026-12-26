# Copyright (c) 2010 Arc90 Inc
# Copyright (c) 2010-2026 Mozilla and Contributors
# Copyright (c) 2026 Jesús Navarrete
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# This file is a translation to Python, with changes, of Readability.js 0.6.0
# (https://github.com/mozilla/readability), which is in turn heavily based on
# Arc90's readability.js 1.7.1.
"""The port of Readability.js.

Functions keep the name and the order they have upstream, so that its changes
can be applied here. The comments that say "JS:" explain the places where the
same code would do something else in Python.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from readerly._dom import (
    JS_WHITESPACE,
    Document,
    Element,
    Node,
    ParentNode,
    Text,
)
from readerly._improvements import (
    choose_attempt,
    choose_page,
    find_lazy_images,
    is_more_text,
    is_text_box,
    remove_tickers,
    skip_junk_images,
    skip_repeated_images,
    tidy_article,
    trim_end,
    unwrap_headings,
    whole_page,
)
from readerly._parser import parse_document, reparsed_children
from readerly._url import resolve

logger = logging.getLogger("readerly")

# JS: \s and \S are not the same characters as in Python, \d, \w and \b are
# ASCII only, and $ does not match before a final newline.
S = f"[{JS_WHITESPACE}]"
NOT_S = f"[^{JS_WHITESPACE}]"


def _regex(pattern: str, flags: int = re.IGNORECASE | re.ASCII) -> re.Pattern[str]:
    pattern = pattern.replace(r"\s", S).replace(r"\S", NOT_S)
    return re.compile(pattern, flags)


def _trim(text: str) -> str:
    return text.strip(JS_WHITESPACE)


def _length(text: str) -> int:
    """JS: the length of a string is its number of UTF-16 code units."""
    if text.isascii():
        return len(text)
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _divide(a: float, b: float) -> float:
    """JS: dividing by zero gives infinity or NaN."""
    if b:
        return a / b
    return math.copysign(math.inf, a) if a else math.nan


def _parse_int(text: str | None) -> int:
    """JS: `parseInt(text, 10) || 0`."""
    match = re.match(r"[+-]?[0-9]+", _trim(text or ""))
    return int(match[0][:300]) if match else 0


def _get(value: Any, key: str) -> Any:
    """JS: a property of a JSON value; undefined, unless the value is null."""
    if value is None:
        raise TypeError(f"Cannot read properties of null (reading '{key}')")
    return value.get(key) if isinstance(value, dict) else None


def _is_truthy(value: Any) -> bool:
    """JS: empty lists and objects are true."""
    return bool(value) or isinstance(value, list | dict)


def _match(value: Any, pattern: re.Pattern[str]) -> bool:
    if not isinstance(value, str):
        raise TypeError("match is not a function")
    return pattern.search(value) is not None


@dataclass(frozen=True, slots=True)
class Article:
    """What `Readability.parse()` returns."""

    #: Title of the article.
    title: str
    #: Author metadata.
    byline: str | None
    #: Direction of the text: "ltr", "rtl" or None if the page does not say.
    dir: str | None
    #: Language of the page, as its <html> element says.
    lang: str | None
    #: HTML of the article.
    content: str
    #: Text of the article, without any tags.
    text_content: str
    #: Length of the text, in UTF-16 code units as in JavaScript.
    length: int
    #: Description of the article, or its first paragraph.
    excerpt: str | None
    #: Name of the site.
    site_name: str | None
    #: When the article was published, as the page writes it.
    published_time: str | None


class Readability:
    """Extracts the article of a web page.

    `html` is the source of the page and `url` its address, which is needed to
    make the links and images of the article absolute. The rest are the options
    of Readability.js:

    - `debug`: log what it does, to the "readerly" logger.
    - `max_elems_to_parse`: raise ValueError in pages with more elements than
      these; 0 for no limit.
    - `nb_top_candidates`: how many candidates to consider.
    - `char_threshold`: the characters an article must have.
    - `classes_to_preserve`: classes to keep in the result.
    - `keep_classes`: keep all of them.
    - `serializer`: function that turns the resulting element into `content`.
    - `disable_json_ld`: do not read the metadata in JSON-LD.
    - `allowed_video_regex`: the videos to keep.
    - `link_density_modifier`: added to the link density that is allowed.

    These are not in Readability.js, and change its result if they are on:

    - `unwrap_headings`: keep the headings that are alone in a box, as in Wikipedia.
    - `skip_junk_images`: remove tracking pixels and spacers.
    - `skip_repeated_images`: keep one of the copies of an image for several screens.
    - `find_lazy_images`: find the address of more images that load with a script.
    - `use_whole_page`: if almost nothing is found, or only the menus, return the page
      without its menus.
    - `tidy_article`: find all the text of a short article that is split in boxes, and
      leave out what is around an article: the links to other pages that a short one
      gets, those to skip a part of the page, the breadcrumbs, the boxes of breaking
      news and what is left after the text.
    """

    FLAG_STRIP_UNLIKELYS = 0x1
    FLAG_WEIGHT_CLASSES = 0x2
    FLAG_CLEAN_CONDITIONALLY = 0x4

    # Max number of nodes supported by this parser. Default: 0 (no limit)
    DEFAULT_MAX_ELEMS_TO_PARSE = 0

    # The number of top candidates to consider when analysing how
    # tight the competition is among candidates.
    DEFAULT_N_TOP_CANDIDATES = 5

    # Element tags to score by default.
    DEFAULT_TAGS_TO_SCORE = frozenset(
        ["SECTION", "H2", "H3", "H4", "H5", "H6", "P", "TD", "PRE"]
    )

    # The default number of chars an article must have in order to return a result
    DEFAULT_CHAR_THRESHOLD = 500

    # All of the regular expressions in use within readability.
    REGEXPS: ClassVar[dict[str, re.Pattern[str]]] = {
        # NOTE: These two regular expressions are also used in _readerable.py.
        "unlikelyCandidates": _regex(
            r"-ad-|ai2html|banner|breadcrumbs|combx|comment|community|cover-wrap"
            r"|disqus|extra|footer|gdpr|header|legends|menu|related|remark|replies"
            r"|rss|shoutbox|sidebar|skyscraper|social|sponsor|supplemental|ad-break"
            r"|agegate|pagination|pager|popup|yom-remote"
        ),
        "okMaybeItsACandidate": _regex(r"and|article|body|column|content|main|shadow"),
        "positive": _regex(
            r"article|body|content|entry|hentry|h-entry|main|page|pagination|post"
            r"|text|blog|story"
        ),
        "negative": _regex(
            r"-ad-|hidden|^hid\Z| hid\Z| hid |^hid |banner|combx|comment|com-"
            r"|contact|footer|gdpr|masthead|media|meta|outbrain|promo|related|scroll"
            r"|share|shoutbox|sidebar|skyscraper|sponsor|shopping|tags|widget"
        ),
        "byline": _regex(r"byline|author|dateline|writtenby|p-author"),
        "normalize": _regex(r"\s{2,}"),
        "videos": _regex(
            r"//(www\.)?((dailymotion|youtube|youtube-nocookie|player\.vimeo|v\.qq)"
            r"\.com|(archive|upload\.wikimedia)\.org|player\.twitch\.tv)"
        ),
        "shareElements": _regex(r"(\b|_)(share|sharedaddy)(\b|_)"),
        "tokenize": _regex(r"\W+"),
        "whitespace": _regex(r"^\s*\Z"),
        "hasContent": _regex(r"\S\Z"),
        "hashUrl": _regex(r"^#."),
        "srcsetUrl": _regex(r"(\S+)(\s+[\d.]+[xw])?(\s*(?:,|\Z))", re.ASCII),
        "b64DataUrl": _regex(
            r"^data:\s*([^\s;,]+)\s*;\s*base64\s*,".replace(
                r"[^\s;,]", f"[^{JS_WHITESPACE};,]"
            )
        ),
        # Commas as used in Latin, Sindhi, Chinese and various other scripts.
        # see: https://en.wikipedia.org/wiki/Comma#Comma_variants
        "commas": _regex("[\u002c\u060c\ufe50\ufe10\ufe11\u2e41\u2e34\u2e32\uff0c]"),
        # See: https://schema.org/Article
        "jsonLdArticleTypes": _regex(
            r"^Article|AdvertiserContentArticle|NewsArticle|AnalysisNewsArticle"
            r"|AskPublicNewsArticle|BackgroundNewsArticle|OpinionNewsArticle"
            r"|ReportageNewsArticle|ReviewNewsArticle|Report|SatiricalArticle"
            r"|ScholarlyArticle|MedicalScholarlyArticle|SocialMediaPosting"
            r"|BlogPosting|LiveBlogPosting|DiscussionForumPosting|TechArticle"
            r"|APIReference\Z",
            re.ASCII,
        ),
        # used to see if a node's content matches words commonly used for ad blocks
        # or loading indicators
        "adWords": _regex(
            r"^(ad(vertising|vertisement)?|pub(licité)?|werb(ung)?|广告|Реклама"
            r"|Anuncio)\Z",
            re.IGNORECASE,
        ),
        "loadingWords": _regex(
            r"^((loading|正在加载|Загрузка|chargement|cargando)(…|\.\.\.)?)\Z",
            re.IGNORECASE,
        ),
    }

    UNLIKELY_ROLES = frozenset(
        [
            "menu",
            "menubar",
            "complementary",
            "navigation",
            "alert",
            "alertdialog",
            "dialog",
        ]
    )

    DIV_TO_P_ELEMS = frozenset(
        ["BLOCKQUOTE", "DL", "DIV", "IMG", "OL", "P", "PRE", "TABLE", "UL"]
    )

    ALTER_TO_DIV_EXCEPTIONS = frozenset(["DIV", "ARTICLE", "SECTION", "P", "OL", "UL"])

    PRESENTATIONAL_ATTRIBUTES = (
        "align",
        "background",
        "bgcolor",
        "border",
        "cellpadding",
        "cellspacing",
        "frame",
        "hspace",
        "rules",
        "style",
        "valign",
        "vspace",
    )

    DEPRECATED_SIZE_ATTRIBUTE_ELEMS = frozenset(["TABLE", "TH", "TD", "HR", "PRE"])

    # The commented out elements qualify as phrasing content but tend to be
    # removed by readability when put into paragraphs, so we ignore them here.
    PHRASING_ELEMS = frozenset(
        [
            # "CANVAS", "IFRAME", "SVG", "VIDEO",
            "ABBR",
            "AUDIO",
            "B",
            "BDO",
            "BR",
            "BUTTON",
            "CITE",
            "CODE",
            "DATA",
            "DATALIST",
            "DFN",
            "EM",
            "EMBED",
            "I",
            "IMG",
            "INPUT",
            "KBD",
            "LABEL",
            "MARK",
            "MATH",
            "METER",
            "NOSCRIPT",
            "OBJECT",
            "OUTPUT",
            "PROGRESS",
            "Q",
            "RUBY",
            "SAMP",
            "SCRIPT",
            "SELECT",
            "SMALL",
            "SPAN",
            "STRONG",
            "SUB",
            "SUP",
            "TEXTAREA",
            "TIME",
            "VAR",
            "WBR",
        ]
    )

    # These are the classes that readability sets itself.
    CLASSES_TO_PRESERVE = ("page",)

    # These are the list of HTML entities that need to be escaped.
    HTML_ESCAPE_MAP: ClassVar[dict[str, str]] = {
        "lt": "<",
        "gt": ">",
        "amp": "&",
        "quot": '"',
        "apos": "'",
    }

    def __init__(
        self,
        html: str | Document,
        url: str | None = None,
        *,
        debug: bool = False,
        max_elems_to_parse: int = 0,
        nb_top_candidates: int = 0,
        char_threshold: int = 0,
        classes_to_preserve: Iterable[str] = (),
        keep_classes: bool = False,
        serializer: Callable[[Element], str] | None = None,
        disable_json_ld: bool = False,
        allowed_video_regex: re.Pattern[str] | None = None,
        link_density_modifier: float = 0,
        unwrap_headings: bool = False,
        skip_junk_images: bool = False,
        skip_repeated_images: bool = False,
        find_lazy_images: bool = False,
        use_whole_page: bool = False,
        tidy_article: bool = False,
    ) -> None:
        self._doc = html if isinstance(html, Document) else parse_document(html, url)
        self._articleTitle = ""
        self._articleByline: str | None = None
        self._articleDir: str | None = None
        self._articleLang: str | None = None
        self._articleSiteName: str | None = None
        self._attempts: list[tuple[int, Element]] = []
        self._metadata: dict[str, str | None] = {}

        # Configurable options
        self._debug = debug
        self._maxElemsToParse = max_elems_to_parse or self.DEFAULT_MAX_ELEMS_TO_PARSE
        self._nbTopCandidates = nb_top_candidates or self.DEFAULT_N_TOP_CANDIDATES
        self._charThreshold = char_threshold or self.DEFAULT_CHAR_THRESHOLD
        self._classesToPreserve = {*self.CLASSES_TO_PRESERVE, *classes_to_preserve}
        self._keepClasses = keep_classes
        self._serializer = serializer or (lambda element: element.innerHTML)
        self._disableJSONLD = disable_json_ld
        self._allowedVideoRegex = allowed_video_regex or self.REGEXPS["videos"]
        self._linkDensityModifier = link_density_modifier

        # Options that upstream does not have
        self._unwrapHeadings = unwrap_headings
        self._skipJunkImages = skip_junk_images
        self._skipRepeatedImages = skip_repeated_images
        self._findLazyImages = find_lazy_images
        self._useWholePage = use_whole_page
        self._tidyArticle = tidy_article

        # Start with all flags set
        self._flags = (
            self.FLAG_STRIP_UNLIKELYS
            | self.FLAG_WEIGHT_CLASSES
            | self.FLAG_CLEAN_CONDITIONALLY
        )

    def log(self, *args: object) -> None:
        if not self._debug:
            return

        def logNode(arg: object) -> str:
            if isinstance(arg, Text):
                return f'#text ("{arg.data}")'
            if isinstance(arg, Element):
                pairs = " ".join(f'{k}="{v}"' for k, v in arg.attributes.items())
                return f"<{arg.localName} {pairs}>"
            return str(arg)

        logger.debug("%s", " ".join(map(logNode, args)))

    def _postProcessContent(self, articleContent: Element) -> None:
        """Run any post-process modifications to article content as necessary."""
        if self._skipJunkImages:
            skip_junk_images(articleContent)
        if self._skipRepeatedImages:
            skip_repeated_images(articleContent)
        if self._tidyArticle:
            trim_end(articleContent)

        # Readability cannot open relative uris so we convert them to absolute uris.
        self._fixRelativeUris(articleContent)

        self._simplifyNestedElements(articleContent)

        if not self._keepClasses:
            # Remove classes.
            self._cleanClasses(articleContent)

    def _removeNodes(
        self,
        nodeList: Sequence[Element],
        filterFn: Callable[[Element], bool] | None = None,
    ) -> None:
        """Remove the nodes for which `filterFn` returns true, or all of them."""
        for node in reversed(nodeList):
            if node.parentNode is not None and (filterFn is None or filterFn(node)):
                node.remove()

    def _replaceNodeTags(self, nodeList: Iterable[Element], newTagName: str) -> None:
        """Call _setNodeTag for each node."""
        for node in nodeList:
            self._setNodeTag(node, newTagName)

    # _forEachNode, _findNode, _someNode and _everyNode are Python's own for, next,
    # any and all.

    def _getAllNodesWithTag(
        self, node: ParentNode, tagNames: Sequence[str]
    ) -> list[Element]:
        return node.getElementsByTagName(*tagNames)

    def _cleanClasses(self, node: Element) -> None:
        """Remove the class attribute from every element in the given subtree,
        except the classes to preserve.
        """
        # JS: this function is recursive; in Python that has a low limit.
        for element in [node, *_elements(node)]:
            if "class" not in element.attributes:
                continue
            className = " ".join(
                cls
                for cls in re.split(f"{S}+", element.attributes["class"])
                if cls in self._classesToPreserve
            )
            if className:
                element.setAttribute("class", className)
            else:
                element.removeAttribute("class")

    def _isUrl(self, text: str) -> bool:
        """Test whether a string is a URL or not."""
        return resolve(text) is not None

    def _fixRelativeUris(self, articleContent: Element) -> None:
        """Convert each <a> and <img> uri in the given element to an absolute URI,
        ignoring #ref URIs.
        """
        baseURI = self._doc.baseURI
        documentURI = self._doc.documentURI

        def toAbsoluteURI(uri: str) -> str:
            # Leave hash links alone if the base URI matches the document URI:
            if baseURI == documentURI and uri.startswith("#"):
                return uri

            # Otherwise, resolve against base URI:
            absolute = resolve(uri, baseURI)
            # Something went wrong, just return the original:
            return uri if absolute is None else absolute

        for link in self._getAllNodesWithTag(articleContent, ["a"]):
            href = link.getAttribute("href")
            if not href:
                continue
            # Remove links with javascript: URIs, since
            # they won't work after scripts have been removed from the page.
            if href.startswith("javascript:"):
                assert link.parentNode is not None
                childNodes = link.childNodes
                # if the link only contains simple text content, it can be converted to
                # a text node
                if len(childNodes) == 1 and isinstance(childNodes[0], Text):
                    text = self._doc.createTextNode(link.textContent)
                    link.parentNode.replaceChild(text, link)
                else:
                    # if the link has multiple children, they should all be preserved
                    container = self._doc.createElement("span")
                    while link.firstChild:
                        container.appendChild(link.firstChild)
                    link.parentNode.replaceChild(container, link)
            else:
                link.setAttribute("href", toAbsoluteURI(href))

        medias = self._getAllNodesWithTag(
            articleContent, ["img", "picture", "figure", "video", "audio", "source"]
        )

        for media in medias:
            src = media.getAttribute("src")
            poster = media.getAttribute("poster")
            srcset = media.getAttribute("srcset")

            if src:
                media.setAttribute("src", toAbsoluteURI(src))

            if poster:
                media.setAttribute("poster", toAbsoluteURI(poster))

            if srcset:
                newSrcset = self.REGEXPS["srcsetUrl"].sub(
                    lambda m: toAbsoluteURI(m[1]) + (m[2] or "") + m[3], srcset
                )
                media.setAttribute("srcset", newSrcset)

    def _simplifyNestedElements(self, articleContent: Element) -> None:
        node: Element | None = articleContent

        while node:
            parent = node.parentNode
            if (
                parent
                and node.tagName in ("DIV", "SECTION")
                and not node.id.startswith("readability")
            ):
                if self._isElementWithoutContent(node):
                    node = self._removeAndGetNext(node)
                    continue
                if self._hasSingleTagInsideElement(
                    node, "DIV"
                ) or self._hasSingleTagInsideElement(node, "SECTION"):
                    child = node.children[0]
                    child.attributes.update(node.attributes)
                    parent.replaceChild(child, node)
                    node = child
                    continue

            node = self._getNextNode(node)

    def _getArticleTitle(self) -> str:
        """Get the article title as an H1."""
        doc = self._doc
        curTitle = origTitle = _trim(doc.title)

        titleHadHierarchicalSeparators = False

        def wordCount(text: str) -> int:
            return len(re.split(f"{S}+", text))

        # If there's a separator in the title, first remove the final part
        if re.search(r" [|\-\\/>»] ", curTitle):
            titleHadHierarchicalSeparators = bool(re.search(r" [\\/>»] ", curTitle))
            allSeparators = list(re.finditer(r" [|\-\\/>»] ", origTitle))
            curTitle = origTitle[: allSeparators[-1].start()]

            # If the resulting title is too short, remove the first part instead:
            if wordCount(curTitle) < 3:
                curTitle = re.sub(r"\A[^|\-\\/>»]*[|\-\\/>»]", "", origTitle)
        elif ": " in curTitle:
            # Check if we have an heading containing this exact string, so we
            # could assume it's the full title.
            headings = self._getAllNodesWithTag(doc, ["h1", "h2"])
            trimmedTitle = _trim(curTitle)
            match = any(_trim(h.textContent) == trimmedTitle for h in headings)

            # If we don't, let's extract the title out of the original title string.
            if not match:
                curTitle = origTitle[origTitle.rfind(":") + 1 :]

                # If the title is now too short, try the first colon instead:
                if wordCount(curTitle) < 3:
                    curTitle = origTitle[origTitle.find(":") + 1 :]
                    # But if we have too many words before the colon there's something
                    # weird with the titles and the H tags so let's just use the
                    # original title instead
                elif wordCount(origTitle[: origTitle.find(":")]) > 5:
                    curTitle = origTitle
        elif _length(curTitle) > 150 or _length(curTitle) < 15:
            hOnes = doc.getElementsByTagName("h1")

            if len(hOnes) == 1:
                curTitle = self._getInnerText(hOnes[0])

        curTitle = self.REGEXPS["normalize"].sub(" ", _trim(curTitle))
        # If we now have 4 words or fewer as our title, and either no
        # 'hierarchical' separators (\, /, > or ») were found in the original
        # title or we decreased the number of words by more than 1 word, use
        # the original title.
        curTitleWordCount = wordCount(curTitle)
        if curTitleWordCount <= 4 and (
            not titleHadHierarchicalSeparators
            or curTitleWordCount != wordCount(re.sub(r"[|\-\\/>»]+", "", origTitle)) - 1
        ):
            curTitle = origTitle

        return curTitle

    def _prepDocument(self) -> None:
        """Prepare the HTML document for readability to scrape it.

        This includes things like stripping javascript, CSS, and handling terrible
        markup.
        """
        doc = self._doc

        # Remove all style tags in head
        self._removeNodes(self._getAllNodesWithTag(doc, ["style"]))

        if doc.body:
            self._replaceBrs(doc.body)

        self._replaceNodeTags(self._getAllNodesWithTag(doc, ["font"]), "SPAN")

    def _nextNode(self, node: Node | None) -> Node | None:
        """Find the next element, starting from the given node, and ignoring
        whitespace in between. If the given node is an element, the same node is
        returned.
        """
        following = node
        while (
            following
            and following.nodeType != Node.ELEMENT_NODE
            and self.REGEXPS["whitespace"].search(following.textContent)
        ):
            following = following.nextSibling
        return following

    def _replaceBrs(self, elem: Element) -> None:
        """Replace 2 or more successive <br> elements with a single <p>.
        Whitespace between <br> elements are ignored. For example:
          <div>foo<br>bar<br> <br><br>abc</div>
        will become:
          <div>foo<br>bar<p>abc</p></div>
        """
        for br in self._getAllNodesWithTag(elem, ["br"]):
            following = br.nextSibling

            # Whether 2 or more <br> elements have been found and replaced with a
            # <p> block.
            replaced = False

            # If we find a <br> chain, remove the <br>s until we hit another node
            # or non-whitespace. This leaves behind the first <br> in the chain
            # (which will be replaced with a <p> later).
            while (
                following := self._nextNode(following)
            ) and following.tagName == "BR":
                replaced = True
                brSibling = following.nextSibling
                following.remove()
                following = brSibling

            # If we removed a <br> chain, replace the remaining <br> with a <p>. Add
            # all sibling nodes as children of the <p> until we hit another <br>
            # chain.
            if replaced:
                p = self._doc.createElement("p")
                assert br.parentNode is not None
                br.parentNode.replaceChild(p, br)

                following = p.nextSibling
                while following:
                    # If we've hit another <br><br>, we're done adding children to
                    # this <p>.
                    if following.tagName == "BR":
                        nextElem = self._nextNode(following.nextSibling)
                        if nextElem and nextElem.tagName == "BR":
                            break

                    if not self._isPhrasingContent(following):
                        break

                    # Otherwise, make this node a child of the new <p>.
                    sibling = following.nextSibling
                    p.appendChild(following)
                    following = sibling

                while p.lastChild and self._isWhitespace(p.lastChild):
                    p.lastChild.remove()

                if isinstance(p.parentNode, Element) and p.parentNode.tagName == "P":
                    self._setNodeTag(p.parentNode, "DIV")

    def _setNodeTag(self, node: Element, tag: str) -> Element:
        self.log("_setNodeTag", node, tag)
        replacement = self._doc.createElement(tag)
        while node.firstChild:
            replacement.appendChild(node.firstChild)
        assert node.parentNode is not None
        node.parentNode.replaceChild(replacement, node)
        replacement.contentScore = node.contentScore
        replacement.attributes.update(node.attributes)
        return replacement

    def _prepArticle(self, articleContent: Element) -> None:
        """Prepare the article node for display. Clean out any inline styles,
        iframes, forms, strip extraneous <p> tags, etc.
        """
        if self._unwrapHeadings:
            unwrap_headings(articleContent)

        self._cleanStyles(articleContent)

        # Check for data tables before we continue, to avoid removing items in
        # those tables, which will often be isolated even though they're
        # visually linked to other content-ful elements (text, images, etc.).
        self._markDataTables(articleContent)

        self._fixLazyImages(articleContent)

        # Clean out junk from the article content
        self._cleanConditionally(articleContent, "form")
        self._cleanConditionally(articleContent, "fieldset")
        self._clean(articleContent, "object")
        self._clean(articleContent, "embed")
        self._clean(articleContent, "footer")
        self._clean(articleContent, "link")
        self._clean(articleContent, "aside")

        # Clean out elements with little content that have "share" in their id/class
        # combinations from final top candidates, which means we don't remove the top
        # candidates even they have "share".

        shareElementThreshold = self.DEFAULT_CHAR_THRESHOLD

        for topCandidate in articleContent.children:
            self._cleanMatchedNodes(
                topCandidate,
                lambda node, matchString: (
                    bool(self.REGEXPS["shareElements"].search(matchString))
                    and _length(node.textContent) < shareElementThreshold
                ),
            )

        self._clean(articleContent, "iframe")
        self._clean(articleContent, "input")
        self._clean(articleContent, "textarea")
        self._clean(articleContent, "select")
        self._clean(articleContent, "button")
        self._cleanHeaders(articleContent)

        # Do these last as the previous stuff may have removed junk
        # that will affect these
        self._cleanConditionally(articleContent, "table")
        self._cleanConditionally(articleContent, "ul")
        self._cleanConditionally(articleContent, "div")

        # replace H1 with H2 as H1 should be only title that is displayed separately
        self._replaceNodeTags(self._getAllNodesWithTag(articleContent, ["h1"]), "h2")

        # Remove extra paragraphs
        self._removeNodes(
            self._getAllNodesWithTag(articleContent, ["p"]),
            # At this point, nasty iframes have been removed; only embedded video
            # ones remain.
            lambda paragraph: (
                not self._getAllNodesWithTag(
                    paragraph, ["img", "embed", "object", "iframe"]
                )
                and not self._getInnerText(paragraph, False)
            ),
        )

        for br in self._getAllNodesWithTag(articleContent, ["br"]):
            following = self._nextNode(br.nextSibling)
            if following and following.tagName == "P":
                br.remove()

        # Remove single-cell tables
        for table in self._getAllNodesWithTag(articleContent, ["table"]):
            tbody = (
                table.firstElementChild
                if self._hasSingleTagInsideElement(table, "TBODY")
                else table
            )
            if tbody and self._hasSingleTagInsideElement(tbody, "TR"):
                row = tbody.firstElementChild
                if row and self._hasSingleTagInsideElement(row, "TD"):
                    cell = row.firstElementChild
                    assert cell is not None and table.parentNode is not None
                    cell = self._setNodeTag(
                        cell,
                        "P"
                        if all(map(self._isPhrasingContent, cell.childNodes))
                        else "DIV",
                    )
                    table.parentNode.replaceChild(cell, table)

    def _initializeNode(self, node: Element) -> float:
        """Initialize a node with its content score. Also checks the
        className/id for special names to add to its score.
        """
        contentScore = 0

        match node.tagName:
            case "DIV":
                contentScore += 5
            case "PRE" | "TD" | "BLOCKQUOTE":
                contentScore += 3
            case "ADDRESS" | "OL" | "UL" | "DL" | "DD" | "DT" | "LI" | "FORM":
                contentScore -= 3
            case "H1" | "H2" | "H3" | "H4" | "H5" | "H6" | "TH":
                contentScore -= 5

        node.contentScore = contentScore + self._getClassWeight(node)
        return node.contentScore

    def _removeAndGetNext(self, node: Element) -> Element | None:
        nextNode = self._getNextNode(node, True)
        node.remove()
        return nextNode

    def _getNextNode(
        self, node: Element, ignoreSelfAndKids: bool = False
    ) -> Element | None:
        """Traverse the DOM from node to node, starting at the node passed in.
        Pass true for the second parameter to indicate this node itself
        (and its kids) are going away, and we want the next node over.

        Calling this in a loop will traverse the DOM depth-first.
        """
        # First check for kids if those aren't being ignored
        if not ignoreSelfAndKids:
            child = node.firstElementChild
            if child is not None:
                return child
        # Then for siblings, and finally, move up the parent chain *and* find a
        # sibling (because this is depth-first traversal, we will have already
        # seen the parent nodes themselves).
        current: Node | None = node
        while current is not None:
            sibling = current.nextElementSibling
            if sibling is not None:
                return sibling
            current = current.parentNode
        return None

    def _textSimilarity(self, textA: str, textB: str) -> float:
        """Compare second text to first one
        1 = same text, 0 = completely different text
        works the way that it splits both texts into words and then finds words that
        are unique in second text
        the result is given by the lower length of unique parts
        """
        tokensA = set(filter(None, self.REGEXPS["tokenize"].split(textA.lower())))
        tokensB = list(filter(None, self.REGEXPS["tokenize"].split(textB.lower())))
        if not tokensA or not tokensB:
            return 0
        uniqTokensB = [token for token in tokensB if token not in tokensA]
        distanceB = len(" ".join(uniqTokensB)) / len(" ".join(tokensB))
        return 1 - distanceB

    def _isValidByline(self, node: Element, matchString: str) -> bool:
        """Check whether an element node contains a valid byline."""
        itemprop = node.getAttribute("itemprop")
        if (
            node.getAttribute("rel") == "author"
            or (itemprop and "author" in itemprop)
            or self.REGEXPS["byline"].search(matchString)
        ):
            return 0 < _length(_trim(node.textContent)) < 100
        return False

    def _getNodeAncestors(self, node: Node, maxDepth: int = 0) -> list[ParentNode]:
        ancestors: list[ParentNode] = []
        while node.parentNode:
            ancestors.append(node.parentNode)
            if maxDepth and len(ancestors) == maxDepth:
                break
            node = node.parentNode
        return ancestors

    def _grabArticle(self) -> Element | None:
        """Using a variety of metrics (content score, classname, element types), find
        the content that is most likely to be the stuff a user wants to read. Then
        return it wrapped up in a div.
        """
        # Upstream has a `page` parameter that nobody uses.
        self.log("**** grabArticle ****")
        doc = self._doc
        page = doc.body

        # We can't grab an article if we don't have a page!
        if not page:
            self.log("No body found in document. Abort.")
            return None

        # JS: this is the HTML of the page, to be parsed again. A copy is faster and
        # gives the same nodes.
        pageCache = doc.createElement("body")
        pageCache.replaceChildren(reparsed_children(page))

        while True:
            self.log("Starting grabArticle loop")
            stripUnlikelyCandidates = self._flagIsActive(self.FLAG_STRIP_UNLIKELYS)

            # First, node prepping. Trash nodes that look cruddy (like ones with the
            # class name "comment", etc), and turn divs into P tags where they have been
            # used inappropriately (as in, where they contain no other block level
            # elements.)
            elementsToScore: list[Element] = []
            node = doc.documentElement

            shouldRemoveTitleHeader = True

            while node:
                if node.tagName == "HTML":
                    self._articleLang = node.getAttribute("lang")

                matchString = node.className + " " + node.id

                if not self._isProbablyVisible(node):
                    self.log("Removing hidden node - " + matchString)
                    node = self._removeAndGetNext(node)
                    continue

                # User is not able to see elements applied with both "aria-modal = true"
                # and "role = dialog"
                if (
                    node.getAttribute("aria-modal") == "true"
                    and node.getAttribute("role") == "dialog"
                ):
                    node = self._removeAndGetNext(node)
                    continue

                # If we don't have a byline yet check to see if this node is a byline;
                # if it is store the byline and remove the node.
                if (
                    not self._articleByline
                    and not self._metadata.get("byline")
                    and self._isValidByline(node, matchString)
                ):
                    # Find child node matching [itemprop="name"] and use that if it
                    # exists for a more accurate author name byline
                    endOfSearchMarkerNode = self._getNextNode(node, True)
                    following = self._getNextNode(node)
                    itemPropNameNode = None
                    while following and following is not endOfSearchMarkerNode:
                        itemprop = following.getAttribute("itemprop")
                        if itemprop and "name" in itemprop:
                            itemPropNameNode = following
                            break
                        following = self._getNextNode(following)
                    self._articleByline = _trim((itemPropNameNode or node).textContent)
                    node = self._removeAndGetNext(node)
                    continue

                if shouldRemoveTitleHeader and self._headerDuplicatesTitle(node):
                    self.log(
                        "Removing header: ",
                        _trim(node.textContent),
                        _trim(self._articleTitle),
                    )
                    shouldRemoveTitleHeader = False
                    node = self._removeAndGetNext(node)
                    continue

                # Remove unlikely candidates
                if stripUnlikelyCandidates:
                    if (
                        self.REGEXPS["unlikelyCandidates"].search(matchString)
                        and not self.REGEXPS["okMaybeItsACandidate"].search(matchString)
                        and not self._hasAncestorTag(node, "table")
                        and not self._hasAncestorTag(node, "code")
                        and node.tagName != "BODY"
                        and node.tagName != "A"
                    ):
                        self.log("Removing unlikely candidate - " + matchString)
                        node = self._removeAndGetNext(node)
                        continue

                    if node.getAttribute("role") in self.UNLIKELY_ROLES:
                        self.log(
                            "Removing content with role",
                            node.getAttribute("role"),
                            "-",
                            matchString,
                        )
                        node = self._removeAndGetNext(node)
                        continue

                # Remove DIV, SECTION, and HEADER nodes without any content(e.g. text,
                # image, video, or iframe).
                if node.tagName in (
                    "DIV",
                    "SECTION",
                    "HEADER",
                    "H1",
                    "H2",
                    "H3",
                    "H4",
                    "H5",
                    "H6",
                ) and self._isElementWithoutContent(node):
                    node = self._removeAndGetNext(node)
                    continue

                if node.tagName in self.DEFAULT_TAGS_TO_SCORE:
                    elementsToScore.append(node)

                # Turn all divs that don't have children block level elements into p's
                if node.tagName == "DIV":
                    # Put phrasing content into paragraphs.
                    p: Element | None = None
                    childNode = node.firstChild
                    while childNode:
                        nextSibling = childNode.nextSibling
                        if self._isPhrasingContent(childNode):
                            if p is not None:
                                p.appendChild(childNode)
                            elif not self._isWhitespace(childNode):
                                p = doc.createElement("p")
                                node.replaceChild(p, childNode)
                                p.appendChild(childNode)
                        elif p is not None:
                            while p.lastChild and self._isWhitespace(p.lastChild):
                                p.lastChild.remove()
                            p = None
                        childNode = nextSibling

                    # Sites like http://mobile.slate.com encloses each paragraph with a
                    # DIV element. DIVs with only a P element inside and no text content
                    # can be safely converted into plain P elements to avoid confusing
                    # the scoring algorithm with DIVs with are, in practice, paragraphs.
                    if (
                        self._hasSingleTagInsideElement(node, "P")
                        and self._getLinkDensity(node) < 0.25
                    ):
                        newNode = node.children[0]
                        assert node.parentNode is not None
                        node.parentNode.replaceChild(newNode, node)
                        node = newNode
                        elementsToScore.append(node)
                    elif not self._hasChildBlockElement(node):
                        node = self._setNodeTag(node, "P")
                        elementsToScore.append(node)
                node = self._getNextNode(node)

            # Loop through all paragraphs, and assign a score to them based on how
            # content-y they look. Then add their score to their parent node.
            #
            # A score is determined by things like number of commas, class names, etc.
            # Maybe eventually link density.
            candidates: list[Element] = []
            for elementToScore in elementsToScore:
                if not isinstance(elementToScore.parentNode, Element):
                    continue

                # If this paragraph is less than 25 characters, don't even count it.
                innerText = self._getInnerText(elementToScore)
                innerTextLength = _length(innerText)
                if innerTextLength < 25:
                    continue

                # Exclude nodes with no ancestor.
                ancestors = self._getNodeAncestors(elementToScore, 5)
                if not ancestors:
                    continue

                contentScore = 0

                # Add a point for the paragraph itself as a base.
                contentScore += 1

                # Add points for any commas within this paragraph.
                contentScore += len(self.REGEXPS["commas"].split(innerText))

                # For every 100 characters in this paragraph, add another point. Up to 3
                # points.
                contentScore += min(innerTextLength // 100, 3)

                # Initialize and score ancestors.
                for level, ancestor in enumerate(ancestors):
                    if not isinstance(ancestor, Element) or not isinstance(
                        ancestor.parentNode, Element
                    ):
                        continue

                    if ancestor.contentScore is None:
                        ancestor.contentScore = self._initializeNode(ancestor)
                        candidates.append(ancestor)

                    # Node score divider:
                    # - parent:             1 (no division)
                    # - grandparent:        2
                    # - great grandparent+: ancestor level * 3
                    if level == 0:
                        scoreDivider = 1
                    elif level == 1:
                        scoreDivider = 2
                    else:
                        scoreDivider = level * 3
                    ancestor.contentScore += contentScore / scoreDivider

            # After we've calculated scores, loop through all of the possible
            # candidate nodes we found and find the one with the highest score.
            topCandidates: list[Element] = []
            for candidate in candidates:
                # Scale the final candidates score based on link density. Good content
                # should have a relatively small link density (5% or less) and be mostly
                # unaffected by this operation.
                candidateScore = _score(candidate) * (
                    1 - self._getLinkDensity(candidate)
                )
                candidate.contentScore = candidateScore

                self.log("Candidate:", candidate, f"with score {candidateScore}")

                for t in range(self._nbTopCandidates):
                    if t >= len(topCandidates) or candidateScore > _score(
                        topCandidates[t]
                    ):
                        topCandidates.insert(t, candidate)
                        if len(topCandidates) > self._nbTopCandidates:
                            topCandidates.pop()
                        break

            topCandidate = topCandidates[0] if topCandidates else None
            neededToCreateTopCandidate = False

            # If we still have no top candidate, just use the body as a last resort.
            # We also have to copy the body node so it is something we can modify.
            if topCandidate is None or topCandidate.tagName == "BODY":
                # Move all of the page's children into topCandidate
                topCandidate = doc.createElement("DIV")
                neededToCreateTopCandidate = True
                # Move everything (not just elements, also text nodes etc.) into the
                # container so we even include text directly in the body:
                while page.firstChild:
                    self.log("Moving child out:", page.firstChild)
                    topCandidate.appendChild(page.firstChild)

                page.appendChild(topCandidate)

                self._initializeNode(topCandidate)
            else:
                # Find a better top candidate node if it contains (at least three) nodes
                # which belong to `topCandidates` array and whose scores are quite
                # closed with current `topCandidate` node.
                alternativeCandidateAncestors = [
                    self._getNodeAncestors(alternative)
                    for alternative in topCandidates[1:]
                    if _divide(_score(alternative), _score(topCandidate)) >= 0.75
                ]
                MINIMUM_TOPCANDIDATES = 3
                if len(alternativeCandidateAncestors) >= MINIMUM_TOPCANDIDATES:
                    parentOfTopCandidate = _parent(topCandidate)
                    while parentOfTopCandidate.tagName != "BODY":
                        listsContainingThisAncestor = sum(
                            any(parentOfTopCandidate is a for a in candidateAncestors)
                            for candidateAncestors in alternativeCandidateAncestors
                        )
                        if listsContainingThisAncestor >= MINIMUM_TOPCANDIDATES:
                            topCandidate = parentOfTopCandidate
                            break
                        parentOfTopCandidate = _parent(parentOfTopCandidate)
                if topCandidate.contentScore is None:
                    self._initializeNode(topCandidate)

                # Because of our bonus system, parents of candidates might have scores
                # themselves. They get half of the node. There won't be nodes with
                # higher scores than our topCandidate, but if we see the score going
                # *up* in the first few steps up the tree, that's a decent sign that
                # there might be more content lurking in other places that we want to
                # unify in. The sibling stuff below does some of that - but only if
                # we've looked high enough up the DOM tree.
                parentOfTopCandidate = _parent(topCandidate)
                lastScore = _score(topCandidate)
                # The scores shouldn't get too low.
                scoreThreshold = lastScore / 3
                while parentOfTopCandidate.tagName != "BODY":
                    if parentOfTopCandidate.contentScore is None:
                        parentOfTopCandidate = _parent(parentOfTopCandidate)
                        continue
                    parentScore = parentOfTopCandidate.contentScore
                    if parentScore < scoreThreshold:
                        break
                    if parentScore > lastScore:
                        # Alright! We found a better parent to use.
                        topCandidate = parentOfTopCandidate
                        break
                    lastScore = parentScore
                    parentOfTopCandidate = _parent(parentOfTopCandidate)

                # If the top candidate is the only child, use parent instead. This will
                # help sibling joining logic when adjacent content is actually located
                # in parent's sibling node.
                parentOfTopCandidate = _parent(topCandidate)
                while (
                    parentOfTopCandidate.tagName != "BODY"
                    and len(parentOfTopCandidate.children) == 1
                ):
                    topCandidate = parentOfTopCandidate
                    parentOfTopCandidate = _parent(topCandidate)
                if topCandidate.contentScore is None:
                    self._initializeNode(topCandidate)

            # Now that we have the top candidate, look through its siblings for content
            # that might also be related. Things like preambles, content split by ads
            # that we removed, etc.
            articleContent = doc.createElement("DIV")
            articleContent.setAttribute("id", "readability-content")

            topCandidateScore = _score(topCandidate)
            siblingScoreThreshold = max(10, topCandidateScore * 0.2)
            # Keep potential top candidate's parent node to try to get text direction of
            # it later.
            parentOfTopCandidate = _parent(topCandidate)
            # Not in the next attempts, which leave in menus, forms and the like.
            joinText = (
                self._tidyArticle and not self._attempts and is_text_box(topCandidate)
            )

            # JS: `children` is live and the index goes back when a sibling is moved;
            # going through a copy visits the same elements.
            for sibling in parentOfTopCandidate.children:
                append = False

                self.log(
                    "Looking at sibling node:",
                    sibling,
                    "with score",
                    "Unknown" if sibling.contentScore is None else sibling.contentScore,
                )

                if sibling is topCandidate:
                    append = True
                else:
                    contentBonus = 0.0

                    # Give a bonus if sibling nodes and top candidates have the example
                    # same classname
                    if (
                        sibling.className == topCandidate.className
                        and topCandidate.className != ""
                    ):
                        contentBonus += topCandidateScore * 0.2

                    if (
                        sibling.contentScore is not None
                        and sibling.contentScore + contentBonus >= siblingScoreThreshold
                    ):
                        append = True
                    elif sibling.nodeName == "P":
                        linkDensity = self._getLinkDensity(sibling)
                        nodeContent = self._getInnerText(sibling)
                        nodeLength = _length(nodeContent)

                        if (nodeLength > 80 and linkDensity < 0.25) or (
                            nodeLength < 80
                            and nodeLength > 0
                            and linkDensity == 0
                            and re.search(r"\.( |\Z)", nodeContent)
                        ):
                            append = True

                    if joinText and not append:
                        append = is_more_text(sibling, topCandidate)

                if append:
                    self.log("Appending node:", sibling)

                    if sibling.nodeName not in self.ALTER_TO_DIV_EXCEPTIONS:
                        # We have a node that isn't a common block level element, like a
                        # form or td tag. Turn it into a div so it doesn't get filtered
                        # out later by accident.
                        self.log("Altering sibling:", sibling, "to div.")

                        sibling = self._setNodeTag(sibling, "DIV")

                    articleContent.appendChild(sibling)

            if self._debug:
                self.log("Article content pre-prep: " + articleContent.innerHTML)
            # So we have all of the content that we need. Now we clean it up for
            # presentation.
            self._prepArticle(articleContent)
            if self._debug:
                self.log("Article content post-prep: " + articleContent.innerHTML)

            if neededToCreateTopCandidate:
                # We already created a fake div thing, and there wouldn't have been any
                # siblings left for the previous loop, so there's no point trying to
                # create a new div, and then move all the children over. Just assign IDs
                # and class names here. No need to append because that already happened
                # anyway.
                topCandidate.setAttribute("id", "readability-page-1")
                topCandidate.setAttribute("class", "page")
            else:
                div = doc.createElement("DIV")
                div.setAttribute("id", "readability-page-1")
                div.setAttribute("class", "page")
                while articleContent.firstChild:
                    div.appendChild(articleContent.firstChild)
                articleContent.appendChild(div)

            if self._debug:
                self.log("Article content after paging: " + articleContent.innerHTML)

            parseSuccessful = True

            # Now that we've gone through the full algorithm, check to see if
            # we got any meaningful content. If we didn't, we may need to re-run
            # grabArticle with different flags set. This gives us a higher likelihood of
            # finding the content, and the sieve approach gives us a higher likelihood
            # of finding the -right- content.
            textLength = self._getInnerTextLength(articleContent)
            if textLength < self._charThreshold:
                parseSuccessful = False
                page.replaceChildren(reparsed_children(pageCache))

                self._attempts.append((textLength, articleContent))

                if self._flagIsActive(self.FLAG_STRIP_UNLIKELYS):
                    self._removeFlag(self.FLAG_STRIP_UNLIKELYS)
                elif self._flagIsActive(self.FLAG_WEIGHT_CLASSES):
                    self._removeFlag(self.FLAG_WEIGHT_CLASSES)
                elif self._flagIsActive(self.FLAG_CLEAN_CONDITIONALLY):
                    self._removeFlag(self.FLAG_CLEAN_CONDITIONALLY)
                else:
                    # No luck after removing flags, just return the longest text we
                    # found during the different loops
                    textLength, articleContent = max(
                        self._attempts, key=lambda attempt: attempt[0]
                    )

                    # But first check if we actually have something
                    if not textLength:
                        return None

                    parseSuccessful = True

            if parseSuccessful:
                # Find out text direction from ancestors of final top candidate.
                for ancestor in (
                    parentOfTopCandidate,
                    topCandidate,
                    *self._getNodeAncestors(parentOfTopCandidate),
                ):
                    if isinstance(ancestor, Element):
                        articleDir = ancestor.getAttribute("dir")
                        if articleDir:
                            self._articleDir = articleDir
                            break
                return articleContent

    def _unescapeHtmlEntities(self, text: str | None) -> str | None:
        """Convert some of the common HTML entities in string to their corresponding
        characters.
        """
        if not text:
            return text

        def fromCodePoint(match: re.Match[str]) -> str:
            num = int(match[1][:9], 16) if match[1] else int(match[2][:9])

            # these character references are replaced by a conforming HTML parser
            if num == 0 or num > 0x10FFFF or 0xD800 <= num <= 0xDFFF:
                num = 0xFFFD

            return chr(num)

        text = re.sub(
            r"&(quot|amp|apos|lt|gt);", lambda m: self.HTML_ESCAPE_MAP[m[1]], text
        )
        return re.sub(
            r"&#(?:x0*([0-9a-f]+)|0*([0-9]+));", fromCodePoint, text, flags=re.I | re.A
        )

    def _getJSONLD(self, doc: Document) -> dict[str, str]:
        """Try to extract metadata from JSON-LD object.
        For now, only Schema.org objects of type Article or its subtypes are supported.
        """
        articleTypes = self.REGEXPS["jsonLdArticleTypes"]
        metadata: dict[str, str] | None = None

        for jsonLdElement in self._getAllNodesWithTag(doc, ["script"]):
            if (
                metadata is not None
                or jsonLdElement.getAttribute("type") != "application/ld+json"
            ):
                continue
            try:
                # Strip CDATA markers if present
                content = re.sub(
                    rf"\A{S}*<!\[CDATA\[|\]\]>{S}*\Z", "", jsonLdElement.textContent
                )
                parsed = json.loads(content, parse_constant=_no_constant)

                if isinstance(parsed, list):
                    parsed = next(
                        (
                            it
                            for it in parsed
                            if _is_truthy(_get(it, "@type"))
                            and _match(_get(it, "@type"), articleTypes)
                        ),
                        None,
                    )
                    if parsed is None:
                        continue

                schemaDotOrgRegex = re.compile(r"^https?://schema\.org/?\Z")
                context = _get(parsed, "@context")
                if isinstance(context, dict):
                    context = context.get("@vocab")

                if not isinstance(context, str) or not schemaDotOrgRegex.search(
                    context
                ):
                    continue

                if not _is_truthy(_get(parsed, "@type")) and isinstance(
                    _get(parsed, "@graph"), list
                ):
                    parsed = next(
                        (
                            it
                            for it in parsed["@graph"]
                            if _is_truthy(_get(it, "@type"))
                            and _match(_get(it, "@type"), articleTypes)
                        ),
                        None,
                    )

                if (
                    parsed is None
                    or not _is_truthy(_get(parsed, "@type"))
                    or not _match(_get(parsed, "@type"), articleTypes)
                ):
                    continue

                metadata = {}

                name, headline = parsed.get("name"), parsed.get("headline")
                if (
                    isinstance(name, str)
                    and isinstance(headline, str)
                    and name != headline
                ):
                    # we have both name and headline element in the JSON-LD. They should
                    # both be the same but some websites like aktualne.cz put their own
                    # name into "name" and the article title to "headline" which
                    # confuses Readability. So we try to check if either "name" or
                    # "headline" closely matches the html title, and if so, use that
                    # one. If not, then we use "name" by default.

                    title = self._getArticleTitle()
                    nameMatches = self._textSimilarity(name, title) > 0.75
                    headlineMatches = self._textSimilarity(headline, title) > 0.75

                    if headlineMatches and not nameMatches:
                        metadata["title"] = headline
                    else:
                        metadata["title"] = name
                elif isinstance(name, str):
                    metadata["title"] = _trim(name)
                elif isinstance(headline, str):
                    metadata["title"] = _trim(headline)

                author = parsed.get("author")
                if isinstance(author, dict) and isinstance(author.get("name"), str):
                    metadata["byline"] = _trim(author["name"])
                elif isinstance(author, list):
                    names = [
                        it["name"] if isinstance(it, dict) and "name" in it else None
                        for it in author
                    ]
                    if names and isinstance(names[0], str):
                        metadata["byline"] = ", ".join(
                            _trim(it) for it in names if isinstance(it, str)
                        )
                if isinstance(parsed.get("description"), str):
                    metadata["excerpt"] = _trim(parsed["description"])
                publisher = parsed.get("publisher")
                if isinstance(publisher, dict) and isinstance(
                    publisher.get("name"), str
                ):
                    metadata["siteName"] = _trim(publisher["name"])
                if isinstance(parsed.get("datePublished"), str):
                    metadata["datePublished"] = _trim(parsed["datePublished"])
            except (TypeError, ValueError, RecursionError) as err:
                self.log(err)
        return metadata or {}

    def _getArticleMetadata(self, jsonld: dict[str, str]) -> dict[str, str | None]:
        """Attempt to get excerpt and byline metadata for the article."""
        metadata: dict[str, str | None] = {}
        values: dict[str, str] = {}
        metaElements = self._doc.getElementsByTagName("meta")

        # property is a space-separated list of values
        propertyPattern = _regex(
            r"\s*(article|dc|dcterm|og|twitter)\s*:\s*"
            r"(author|creator|description|published_time|title|site_name)\s*"
        )

        # name is a single value
        namePattern = _regex(
            r"^\s*(?:(dc|dcterm|og|twitter|parsely|weibo:(article|webpage))\s*[-.:]\s*)?"
            r"(author|creator|pub-date|description|title|site_name)\s*\Z"
        )

        # Find description tags.
        for element in metaElements:
            elementName = element.getAttribute("name")
            elementProperty = element.getAttribute("property")
            content = element.getAttribute("content")
            if not content:
                continue
            matches = None

            if elementProperty:
                matches = propertyPattern.search(elementProperty)
                if matches:
                    # Convert to lowercase, and remove any whitespace
                    # so we can match below.
                    name = re.sub(S, "", matches[0].lower())
                    # multiple authors
                    values[name] = _trim(content)
            if not matches and elementName and namePattern.search(elementName):
                # Convert to lowercase, remove any whitespace, and convert dots
                # to colons so we can match below.
                name = re.sub(S, "", elementName.lower()).replace(".", ":")
                values[name] = _trim(content)

        # get title
        metadata["title"] = (
            jsonld.get("title")
            or values.get("dc:title")
            or values.get("dcterm:title")
            or values.get("og:title")
            or values.get("weibo:article:title")
            or values.get("weibo:webpage:title")
            or values.get("title")
            or values.get("twitter:title")
            or values.get("parsely-title")
        )

        if not metadata["title"]:
            metadata["title"] = self._getArticleTitle()

        articleAuthor = values.get("article:author")
        if articleAuthor is not None and self._isUrl(articleAuthor):
            articleAuthor = None

        # get author
        metadata["byline"] = (
            jsonld.get("byline")
            or values.get("dc:creator")
            or values.get("dcterm:creator")
            or values.get("author")
            or values.get("parsely-author")
            or articleAuthor
        )

        # get description
        metadata["excerpt"] = (
            jsonld.get("excerpt")
            or values.get("dc:description")
            or values.get("dcterm:description")
            or values.get("og:description")
            or values.get("weibo:article:description")
            or values.get("weibo:webpage:description")
            or values.get("description")
            or values.get("twitter:description")
        )

        # get site name
        metadata["siteName"] = jsonld.get("siteName") or values.get("og:site_name")

        # get article published time
        metadata["publishedTime"] = (
            jsonld.get("datePublished")
            or values.get("article:published_time")
            or values.get("parsely-pub-date")
            or None
        )

        # in many sites the meta value is escaped with HTML entities,
        # so here we need to unescape it
        return {
            name: self._unescapeHtmlEntities(value) for name, value in metadata.items()
        }

    def _isSingleImage(self, node: Element) -> bool:
        """Check if node is image, or if node contains exactly only one image
        whether as a direct child or as its descendants.
        """
        while True:
            if node.tagName == "IMG":
                return True
            children = node.children
            if len(children) != 1 or _trim(node.textContent) != "":
                return False
            node = children[0]

    def _unwrapNoscriptImages(self, doc: Document) -> None:
        """Find all <noscript> that are located after <img> nodes, and which contain
        only one <img> element. Replace the first image with the image from inside the
        <noscript> tag, and remove the <noscript> tag. This improves the quality of the
        images we use on some sites (e.g. Medium).
        """
        imageName = re.compile(r"\.(jpg|jpeg|png|webp)", re.I | re.A)

        # Find img without source or attributes that might contains image, and remove
        # it. This is done to prevent a placeholder img is replaced by img from
        # noscript in next step.
        for img in doc.getElementsByTagName("img"):
            if not any(
                name in ("src", "srcset", "data-src", "data-srcset")
                or imageName.search(value)
                for name, value in img.attributes.items()
            ):
                img.remove()

        # Next find noscript and try to extract its image
        for noscript in doc.getElementsByTagName("noscript"):
            # Parse content of noscript and make sure it only contains image
            if not self._isSingleImage(noscript):
                continue
            tmp = doc.createElement("div")
            tmp.replaceChildren(reparsed_children(noscript))

            # If noscript has previous sibling and it only contains image,
            # replace it with noscript content. However we also keep old
            # attributes that might contains image.
            prevElement = noscript.previousElementSibling
            if prevElement and self._isSingleImage(prevElement):
                prevImg = prevElement
                if prevImg.tagName != "IMG":
                    prevImg = prevElement.getElementsByTagName("img")[0]

                newImg = tmp.getElementsByTagName("img")[0]
                for name, value in prevImg.attributes.items():
                    if value == "":
                        continue

                    if name in ("src", "srcset") or imageName.search(value):
                        if newImg.getAttribute(name) == value:
                            continue

                        attrName = name
                        if newImg.hasAttribute(attrName):
                            attrName = "data-old-" + attrName

                        newImg.setAttribute(attrName, value)

                replacement = tmp.firstElementChild
                assert noscript.parentNode is not None and replacement is not None
                noscript.parentNode.replaceChild(replacement, prevElement)

    def _removeScripts(self, doc: Document) -> None:
        """Remove script tags from the document."""
        self._removeNodes(self._getAllNodesWithTag(doc, ["script", "noscript"]))

    def _hasSingleTagInsideElement(self, element: Element, tag: str) -> bool:
        """Check if this node has only whitespace and a single element with given tag
        Returns false if the DIV node contains non-empty text nodes
        or if it contains no element with given tag or more than 1 element.
        """
        # There should be exactly 1 element child with given tag
        child = element.firstElementChild
        if child is None or child.tagName != tag or child.nextElementSibling:
            return False

        # And there should be no text nodes with real content
        return not any(
            isinstance(node, Text) and self.REGEXPS["hasContent"].search(node.data)
            for node in element.childNodes
        )

    def _isElementWithoutContent(self, node: Element) -> bool:
        if _trim(node.textContent):
            return False
        children = node.children
        return not children or len(children) == len(
            node.getElementsByTagName("br", "hr")
        )

    def _hasChildBlockElement(self, element: Element) -> bool:
        """Determine whether element has any children block level elements."""
        # JS: this function is recursive.
        return any(node.tagName in self.DIV_TO_P_ELEMS for node in _elements(element))

    def _isPhrasingContent(self, node: Node) -> bool:
        """Determine if a node qualifies as phrasing content.
        https://developer.mozilla.org/en-US/docs/Web/Guide/HTML/Content_categories#Phrasing_content
        """
        # JS: this function is recursive.
        pending = [node]
        while pending:
            node = pending.pop()
            if (
                node.nodeType == Node.TEXT_NODE
                or (tagName := node.tagName) in self.PHRASING_ELEMS
            ):
                continue
            if tagName not in ("A", "DEL", "INS"):
                return False
            pending.extend(node.childNodes)
        return True

    def _isWhitespace(self, node: Node) -> bool:
        return (
            node.nodeType == Node.TEXT_NODE and not _trim(node.textContent)
        ) or node.tagName == "BR"

    def _getInnerText(self, e: Element, normalizeSpaces: bool = True) -> str:
        """Get the inner text of a node - cross browser compatibly.
        This also strips out any excess whitespace to be found.
        """
        if not normalizeSpaces:
            return _trim(e.textContent)
        return self._getInnerTextAndLength(e)[0]

    def _getInnerTextAndLength(self, e: Element) -> tuple[str, int]:
        """The inner text and its length, that readerly remembers in the node."""
        if e.innerText is not None:
            return e.innerText
        text = self.REGEXPS["normalize"].sub(" ", _trim(e.textContent))
        result = text, _length(text)
        if len(text) <= e.MAX_REMEMBERED:
            e.innerText = result
        return result

    def _getInnerTextLength(self, e: Element) -> int:
        return self._getInnerTextAndLength(e)[1]

    def _getCharCount(self, e: Element, s: str = ",") -> int:
        """Get the number of times a string s appears in the node e."""
        return self._getInnerText(e).count(s)

    def _cleanStyles(self, e: Element) -> None:
        """Remove the style attribute on every e and under."""
        # JS: this function is recursive.
        end = self._getNextNode(e, True)
        node: Element | None = e
        while node is not None and node is not end:
            if node.tagName.lower() == "svg":
                node = self._getNextNode(node, True)
                continue

            # Remove `style` and deprecated presentational attributes
            if node.attributes:
                for name in self.PRESENTATIONAL_ATTRIBUTES:
                    node.removeAttribute(name)

                if node.tagName in self.DEPRECATED_SIZE_ATTRIBUTE_ELEMS:
                    node.removeAttribute("width")
                    node.removeAttribute("height")

            node = self._getNextNode(node)

    def _getLinkDensity(self, element: Element) -> float:
        """Get the density of links as a percentage of the content
        This is the amount of text that is inside a link divided by the total text in
        the node.
        """
        textLength = self._getInnerTextLength(element)
        if textLength == 0:
            return 0

        linkLength = 0.0

        for linkNode in element.getElementsByTagName("a"):
            href = linkNode.getAttribute("href")
            coefficient = 0.3 if href and self.REGEXPS["hashUrl"].search(href) else 1
            linkLength += self._getInnerTextLength(linkNode) * coefficient

        return linkLength / textLength

    def _getClassWeight(self, e: Element) -> int:
        """Get an elements class/id weight. Uses regular expressions to tell if this
        element looks good or bad.
        """
        if not self._flagIsActive(self.FLAG_WEIGHT_CLASSES):
            return 0

        weight = 0

        # Look for a special classname
        # JS: the className of an SVG element is not a string.
        className = "" if e.namespace == "svg" else e.className
        if className:
            if self.REGEXPS["negative"].search(className):
                weight -= 25

            if self.REGEXPS["positive"].search(className):
                weight += 25

        # Look for a special ID
        if e.id:
            if self.REGEXPS["negative"].search(e.id):
                weight -= 25

            if self.REGEXPS["positive"].search(e.id):
                weight += 25

        return weight

    def _clean(self, e: Element, tag: str) -> None:
        """Clean a node of all elements of type "tag".
        (Unless it's a youtube/vimeo video. People love movies.)
        """
        isEmbed = tag in ("object", "embed", "iframe")

        def shouldRemove(element: Element) -> bool:
            # Allow youtube and vimeo videos through as people usually want to see
            # those.
            # Upstream also looks at the inner HTML of an <object>, but it compares its
            # tag name in lowercase, so that never happens.
            return not (isEmbed and self._hasAllowedVideo(element))

        self._removeNodes(self._getAllNodesWithTag(e, [tag]), shouldRemove)

    def _hasAllowedVideo(self, element: Element) -> bool:
        """Check the attributes of an embed to see if any of them contain a video."""
        return any(map(self._allowedVideoRegex.search, element.attributes.values()))

    def _hasAncestorTag(
        self,
        node: Node,
        tagName: str,
        maxDepth: int = 3,
        filterFn: Callable[[Element], bool] | None = None,
    ) -> bool:
        """Check if a given node has one of its ancestor tag name matching the
        provided one.
        """
        tagName = tagName.upper()
        depth = 0
        parent = node.parentNode
        while parent is not None:
            if maxDepth > 0 and depth > maxDepth:
                return False
            if (
                isinstance(parent, Element)
                and parent.tagName == tagName
                and (filterFn is None or filterFn(parent))
            ):
                return True
            parent = parent.parentNode
            depth += 1
        return False

    def _getRowAndColumnCount(self, table: Element) -> tuple[int, int]:
        """Return how many rows and columns this table has."""
        rows = 0
        columns = 0
        for tr in table.getElementsByTagName("tr"):
            rows += _parse_int(tr.getAttribute("rowspan")) or 1

            # Now look for column-related info
            columnsInThisRow = 0
            for cell in tr.getElementsByTagName("td"):
                columnsInThisRow += _parse_int(cell.getAttribute("colspan")) or 1
            columns = max(columns, columnsInThisRow)
        return rows, columns

    def _markDataTables(self, root: Element) -> None:
        """Look for 'data' (as opposed to 'layout') tables, for which we use
        similar checks as
        https://searchfox.org/mozilla-central/rev/f82d5c549f046cb64ce5602bfd894b7ae807c8f8/accessible/generic/TableAccessible.cpp#19
        """
        for table in root.getElementsByTagName("table"):
            role = table.getAttribute("role")
            if role == "presentation":
                table.isDataTable = False
                continue
            datatable = table.getAttribute("datatable")
            if datatable == "0":
                table.isDataTable = False
                continue
            summary = table.getAttribute("summary")
            if summary:
                table.isDataTable = True
                continue

            captions = table.getElementsByTagName("caption")
            if captions and captions[0].firstChild:
                table.isDataTable = True
                continue

            # If the table has a descendant with any of these tags, consider a data
            # table:
            if table.getElementsByTagName("col", "colgroup", "tfoot", "thead", "th"):
                self.log("Data table because found data-y descendant")
                table.isDataTable = True
                continue

            # Nested tables indicate a layout table:
            if table.getElementsByTagName("table"):
                table.isDataTable = False
                continue

            rows, columns = self._getRowAndColumnCount(table)

            if columns == 1 or rows == 1:
                # single colum/row tables are commonly used for page layout purposes.
                table.isDataTable = False
                continue

            if rows >= 10 or columns > 4:
                table.isDataTable = True
                continue
            # Now just go by size entirely:
            table.isDataTable = rows * columns > 10

    def _fixLazyImages(self, root: Element) -> None:
        """Convert images and figures that have properties like data-src into images
        that can be loaded without JS.
        """
        for elem in self._getAllNodesWithTag(root, ["img", "picture", "figure"]):
            src = elem.src
            # In some sites (e.g. Kotaku), they put 1px square image as base64 data uri
            # in the src attribute. So, here we check if the data uri is too short, just
            # might as well remove it.
            parts = self.REGEXPS["b64DataUrl"].search(src)
            if parts:
                # Make sure it's not SVG, because SVG can have a meaningful image in
                # under 133 bytes.
                if parts[1] == "image/svg+xml":
                    continue

                # Make sure this element has other attributes which contains image.
                # If it doesn't, then this src is important and shouldn't be removed.
                srcCouldBeRemoved = any(
                    name != "src"
                    and re.search(r"\.(jpg|jpeg|png|webp)", value, re.I | re.A)
                    for name, value in elem.attributes.items()
                )

                # Here we assume if image is less than 100 bytes (or 133 after encoded
                # to base64) it will be too small, therefore it might be placeholder
                # image.
                if srcCouldBeRemoved:
                    b64starts = len(parts[0])
                    b64length = len(src) - b64starts
                    if b64length < 133:
                        elem.removeAttribute("src")
                        src = ""

            # also check for "null" to work around
            # https://github.com/jsdom/jsdom/issues/2580
            if (
                src or (elem.srcset and elem.srcset != "null")
            ) and "lazy" not in elem.className.lower():
                continue

            # JS: `attributes` is live, but what is added here is skipped below.
            for name, value in list(elem.attributes.items()):
                if name in ("src", "srcset", "alt"):
                    continue
                copyTo = None
                if self._LAZY_SRCSET.search(value):
                    copyTo = "srcset"
                elif self._LAZY_SRC.search(value):
                    copyTo = "src"
                if copyTo:
                    # if this is an img or picture, set the attribute directly
                    if elem.tagName in ("IMG", "PICTURE"):
                        elem.setAttribute(copyTo, value)
                    elif elem.tagName == "FIGURE" and not self._getAllNodesWithTag(
                        elem, ["img", "picture"]
                    ):
                        # if the item is a <figure> that does not contain an image or
                        # picture, create one and place it inside the figure
                        # see the nytimes-3 testcase for an example
                        img = self._doc.createElement("img")
                        img.setAttribute(copyTo, value)
                        elem.appendChild(img)

    _LAZY_SRCSET = _regex(r"\.(jpg|jpeg|png|webp)\s+\d", re.ASCII)
    _LAZY_SRC = _regex(r"^\s*\S+\.(jpg|jpeg|png|webp)\S*\s*\Z", re.ASCII)

    def _getTextDensity(self, e: Element, tags: Sequence[str]) -> float:
        textLength = self._getInnerTextLength(e)
        if textLength == 0:
            return 0
        childrenLength = sum(
            self._getInnerTextLength(child)
            for child in self._getAllNodesWithTag(e, tags)
        )
        return childrenLength / textLength

    def _cleanConditionally(self, e: Element, tag: str) -> None:
        """Clean an element of all tags of type "tag" if they look fishy.
        "Fishy" is an algorithm based on content length, classnames, link density,
        number of images & embeds, etc.
        """
        if not self._flagIsActive(self.FLAG_CLEAN_CONDITIONALLY):
            return

        def isDataTable(t: Element) -> bool:
            return t.isDataTable

        def shouldClean(node: Element) -> bool:
            # First check if this node IS data table, in which case don't remove it.
            isList = tag in ("ul", "ol")
            if not isList:
                listLength = sum(
                    self._getInnerTextLength(element)
                    for element in self._getAllNodesWithTag(node, ["ul", "ol"])
                )
                isList = _divide(listLength, self._getInnerTextLength(node)) > 0.9

            if tag == "table" and isDataTable(node):
                return False

            # Next check if we're inside a data table, in which case don't remove it as
            # well.
            if self._hasAncestorTag(node, "table", -1, isDataTable):
                return False

            if self._hasAncestorTag(node, "code"):
                return False

            # keep element if it has a data tables
            if any(map(isDataTable, node.getElementsByTagName("table"))):
                return False

            weight = self._getClassWeight(node)

            self.log("Cleaning Conditionally", node)

            contentScore = 0

            if weight + contentScore < 0:
                return True

            if self._getCharCount(node, ",") >= 10:
                return False

            # If there are not very many commas, and the number of
            # non-paragraph elements is more than paragraphs or other
            # ominous signs, remove the element.
            p = len(node.getElementsByTagName("p"))
            img = len(node.getElementsByTagName("img"))
            li = len(node.getElementsByTagName("li")) - 100
            inputs = len(node.getElementsByTagName("input"))
            headingDensity = self._getTextDensity(
                node, ["h1", "h2", "h3", "h4", "h5", "h6"]
            )

            embedCount = 0
            for embed in self._getAllNodesWithTag(node, ["object", "embed", "iframe"]):
                # If this embed has attribute that matches video regex, don't delete it.
                if self._hasAllowedVideo(embed):
                    return False

                embedCount += 1

            innerText = self._getInnerText(node)

            # toss any node whose inner text contains nothing but suspicious words
            if self.REGEXPS["adWords"].search(innerText) or self.REGEXPS[
                "loadingWords"
            ].search(innerText):
                return True

            contentLength = _length(innerText)
            linkDensity = self._getLinkDensity(node)
            # JS: upstream asks for these names in uppercase, which finds HTML
            # elements only; the selector does not mind the case.
            textishTags = [
                name.lower() for name in ("SPAN", "LI", "TD", *self.DIV_TO_P_ELEMS)
            ]
            textDensity = self._getTextDensity(node, textishTags)
            isFigureChild = self._hasAncestorTag(node, "figure")

            # apply shadiness checks, then check for exceptions
            errs = []
            if not isFigureChild and img > 1 and p / img < 0.5:
                errs.append(f"Bad p to img ratio (img={img}, p={p})")
            if not isList and li > p:
                errs.append(f"Too many li's outside of a list. (li={li} > p={p})")
            if inputs > p // 3:
                errs.append(f"Too many inputs per p. (input={inputs}, p={p})")
            if (
                not isList
                and not isFigureChild
                and headingDensity < 0.9
                and contentLength < 25
                and (img == 0 or img > 2)
                and linkDensity > 0
            ):
                errs.append(
                    f"Suspiciously short. (headingDensity={headingDensity}, "
                    f"img={img}, linkDensity={linkDensity})"
                )
            if (
                not isList
                and weight < 25
                and linkDensity > 0.2 + self._linkDensityModifier
            ):
                errs.append(
                    f"Low weight and a little linky. (linkDensity={linkDensity})"
                )
            if weight >= 25 and linkDensity > 0.5 + self._linkDensityModifier:
                errs.append(
                    f"High weight and mostly links. (linkDensity={linkDensity})"
                )
            if (embedCount == 1 and contentLength < 75) or embedCount > 1:
                errs.append(
                    f"Suspicious embed. (embedCount={embedCount}, "
                    f"contentLength={contentLength})"
                )
            if img == 0 and textDensity == 0:
                errs.append(
                    f"No useful content. (img={img}, textDensity={textDensity})"
                )

            if errs:
                self.log("Checks failed", errs)
            haveToRemove = bool(errs)

            # Allow simple lists of images to remain in pages
            if isList and haveToRemove:
                for child in node.children:
                    # Don't filter in lists with li's that contain more than one child
                    if len(child.children) > 1:
                        return haveToRemove
                # Only allow the list to remain if every li contains an image
                if img == len(node.getElementsByTagName("li")):
                    return False
            return haveToRemove

        # Gather counts for other typical elements embedded within.
        # Traverse backwards so we can remove nodes at the same time
        # without effecting the traversal.
        self._removeNodes(self._getAllNodesWithTag(e, [tag]), shouldClean)

    def _cleanMatchedNodes(
        self, e: Element, filterFn: Callable[[Element, str], bool]
    ) -> None:
        """Clean out elements that match the specified conditions."""
        endOfSearchMarkerNode = self._getNextNode(e, True)
        following = self._getNextNode(e)
        while following and following is not endOfSearchMarkerNode:
            if filterFn(following, following.className + " " + following.id):
                following = self._removeAndGetNext(following)
            else:
                following = self._getNextNode(following)

    def _cleanHeaders(self, e: Element) -> None:
        """Clean out spurious headers from an Element."""

        def shouldRemove(node: Element) -> bool:
            remove = self._getClassWeight(node) < 0
            if remove:
                self.log("Removing header with low class weight:", node)
            return remove

        self._removeNodes(self._getAllNodesWithTag(e, ["h1", "h2"]), shouldRemove)

    def _headerDuplicatesTitle(self, node: Element) -> bool:
        """Check if this node is an H1 or H2 element whose content is mostly
        the same as the article title.
        """
        if node.tagName not in ("H1", "H2"):
            return False
        heading = self._getInnerText(node, False)
        self.log("Evaluating similarity of header:", heading, self._articleTitle)
        return self._textSimilarity(self._articleTitle, heading) > 0.75

    def _flagIsActive(self, flag: int) -> bool:
        return (self._flags & flag) > 0

    def _removeFlag(self, flag: int) -> None:
        self._flags = self._flags & ~flag

    def _isProbablyVisible(self, node: Element) -> bool:
        if not node.attributes:
            return True
        return (
            node.style("display") != "none"
            and node.style("visibility") != "hidden"
            and not node.hasAttribute("hidden")
            # check for "fallback-image" so that wikimedia math images are displayed
            and (
                node.getAttribute("aria-hidden") != "true"
                or "fallback-image" in node.className
            )
        )

    def _wholePageIfBetter(
        self, articleContent: Element | None, body: Element
    ) -> Element | None:
        whole = whole_page(body, articleContent)
        chosen = choose_page(
            articleContent, whole, self._charThreshold, tidy=self._tidyArticle
        )
        if chosen is not whole:
            return chosen
        self._cleanStyles(whole)
        self._fixLazyImages(whole)
        page = self._doc.createElement("DIV")
        page.setAttribute("id", "readability-page-1")
        page.setAttribute("class", "page")
        while whole.firstChild:
            page.appendChild(whole.firstChild)
        content = self._doc.createElement("DIV")
        content.appendChild(page)
        return content

    def parse(self) -> Article | None:
        """Run readability.

        Workflow:
         1. Prep the document by removing script tags, css, etc.
         2. Build readability's DOM tree.
         3. Grab the article content from the current dom tree.
         4. Replace the current DOM tree with the new one.
         5. Read peacefully.

        It returns None if it finds no article. It changes the document, so it can
        be called only once.
        """
        # Avoid parsing too large documents, as per configuration option
        if self._maxElemsToParse > 0:
            numTags = sum(1 for _ in _elements(self._doc))
            if numTags > self._maxElemsToParse:
                raise ValueError(f"Aborting parsing document; {numTags} elements found")

        # Unwrap image from noscript
        self._unwrapNoscriptImages(self._doc)

        # Extract JSON-LD metadata before removing scripts
        jsonLd = {} if self._disableJSONLD else self._getJSONLD(self._doc)

        # Remove script tags from the document.
        self._removeScripts(self._doc)

        self._prepDocument()

        if self._findLazyImages:
            find_lazy_images(self._doc)

        metadata = self._getArticleMetadata(jsonLd)
        self._metadata = metadata
        self._articleTitle = metadata["title"] or ""

        body = self._doc.body
        copy = None
        if self._tidyArticle and body:
            remove_tickers(body)
        if self._useWholePage and body:
            copy = self._doc.createElement("body")
            copy.replaceChildren(reparsed_children(body))
        articleContent = self._grabArticle()
        if self._tidyArticle and articleContent:
            attempts = [attempt for _, attempt in self._attempts]
            articleContent = choose_attempt(attempts, articleContent)
        if copy is not None:
            articleContent = self._wholePageIfBetter(articleContent, copy)
        elif self._tidyArticle and articleContent:
            articleContent = tidy_article(articleContent)
        if not articleContent:
            return None

        if self._debug:
            self.log("Grabbed: " + articleContent.innerHTML)

        self._postProcessContent(articleContent)

        # If we haven't found an excerpt in the article's metadata, use the article's
        # first paragraph as the excerpt. This is used for displaying a preview of
        # the article's content.
        if not metadata["excerpt"]:
            paragraphs = articleContent.getElementsByTagName("p")
            if paragraphs:
                metadata["excerpt"] = _trim(paragraphs[0].textContent)

        textContent = articleContent.textContent
        return Article(
            title=self._articleTitle,
            byline=metadata["byline"] or self._articleByline,
            dir=self._articleDir,
            lang=self._articleLang,
            content=self._serializer(articleContent),
            text_content=textContent,
            length=_length(textContent),
            excerpt=metadata["excerpt"],
            site_name=metadata["siteName"] or self._articleSiteName,
            published_time=metadata["publishedTime"],
        )


def _elements(node: ParentNode) -> Iterable[Element]:
    return (n for n in node.descendants() if isinstance(n, Element))


def _score(node: Element) -> float:
    assert node.contentScore is not None
    return node.contentScore


def _parent(node: Element) -> Element:
    assert isinstance(node.parentNode, Element)
    return node.parentNode


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")
