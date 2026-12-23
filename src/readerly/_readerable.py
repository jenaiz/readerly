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
# This file is a translation to Python, with changes, of
# Readability-readerable.js 0.6.0 (https://github.com/mozilla/readability).
"""The port of Readability-readerable.js."""

from __future__ import annotations

import math
from collections.abc import Callable

from readerly._dom import Document, Element
from readerly._parser import parse_document
from readerly._readability import Readability, _length, _trim


def is_node_visible(node: Element) -> bool:
    return (
        node.style("display") != "none"
        and not node.hasAttribute("hidden")
        # check for "fallback-image" so that wikimedia math images are displayed
        and (
            node.getAttribute("aria-hidden") != "true"
            or "fallback-image" in node.className
        )
    )


def is_probably_readerable(
    html: str | Document,
    *,
    min_content_length: int = 140,
    min_score: float = 20,
    visibility_checker: Callable[[Element], bool] = is_node_visible,
) -> bool:
    """Decide whether or not the document is reader-able without extracting it.

    - `min_content_length`: the minimum node content length used to decide if the
      document is readerable.
    - `min_score`: the minimum cumulated 'score' used to determine if the document is
      readerable.
    - `visibility_checker`: the function used to determine if a node is visible.
    """
    doc = html if isinstance(html, Document) else parse_document(html)
    nodes = doc.getElementsByTagName("p", "pre", "article")

    # Get <div> nodes which have <br> node(s) and append them into the `nodes` variable.
    # Some articles' DOM structures might look like
    # <div>
    #   Sentences<br>
    #   <br>
    #   Sentences<br>
    # </div>
    seen = set(map(id, nodes))
    for br in doc.getElementsByTagName("br"):
        parent = br.parentNode
        if (
            isinstance(parent, Element)
            and parent.localName == "div"
            and id(parent) not in seen
        ):
            seen.add(id(parent))
            nodes.append(parent)

    unlikelyCandidates = Readability.REGEXPS["unlikelyCandidates"]
    okMaybeItsACandidate = Readability.REGEXPS["okMaybeItsACandidate"]
    score = 0.0
    for node in nodes:
        if not visibility_checker(node):
            continue

        matchString = node.className + " " + node.id
        if unlikelyCandidates.search(matchString) and not okMaybeItsACandidate.search(
            matchString
        ):
            continue

        if node.localName == "p" and _is_inside_list_item(node):
            continue

        textContentLength = _length(_trim(node.textContent))
        if textContentLength < min_content_length:
            continue

        score += math.sqrt(textContentLength - min_content_length)

        if score > min_score:
            return True
    return False


def _is_inside_list_item(node: Element) -> bool:
    parent = node.parentNode
    while parent is not None:
        if isinstance(parent, Element) and parent.localName == "li":
            return True
        parent = parent.parentNode
    return False
