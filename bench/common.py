"""Shared helpers: turn an extractor's HTML into text + structure stats."""

import re

from bs4 import BeautifulSoup

BLOCKS = "p h1 h2 h3 h4 h5 h6 li blockquote pre figcaption td th dt dd".split()


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def img_key(src: str) -> str:
    """Compare images by file name: extractors rewrite hosts and sizes."""
    name = (src or "").split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"[-_]?\d{2,4}x\d{2,4}", "", name).lower()


def describe(html: str) -> dict:
    soup = BeautifulSoup(html or "", "html.parser")
    parts = [
        el.get_text(" ", strip=True)
        for el in soup.find_all(BLOCKS)
        if not el.find_parent(BLOCKS)
    ]
    text = "\n\n".join(p for p in parts if p) or soup.get_text("\n", strip=True)
    imgs = []
    for img in soup.find_all(["img", "graphic"]):
        src = img.get("src") or img.get("data-src") or ""
        if src and not src.startswith("data:"):
            imgs.append(img_key(src))
    return {
        "articleBody": text,
        "headings": [
            norm(h.get_text(" ")) for h in soup.find_all(["h1", "h2", "h3", "h4"])
        ],
        "images": imgs,
        "captions": len(soup.find_all("figcaption")),
        "links": len(soup.find_all("a", href=True)),
        "lists": len(soup.find_all(["ul", "ol"])),
        "code": len(soup.find_all("pre")),
        "tables": len(soup.find_all("table")),
    }
