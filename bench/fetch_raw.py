"""Download pages as servers send them: fetch_raw.py CORPUS_DIR OUT_DIR [N]

WebMainBench has the HTML that a browser writes back, already repaired. This gets
the source of N of its pages, one per site, to see how the parser does with that.
"""

import json
import random
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlsplit

MAX_BYTES = 3_000_000


def fetch(url: str) -> str | None:
    request = urllib.request.Request(
        quote(url, safe=":/?#[]@!$&'()*+,;=%~"),
        headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            if response.headers.get_content_type() != "text/html":
                return None
            data = response.read(MAX_BYTES + 1)
            charset = response.headers.get_content_charset()
    except Exception:
        return None
    if len(data) > MAX_BYTES or len(data) < 2000:
        return None
    if charset is None:
        meta = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", data[:4096], re.I)
        charset = meta[1].decode() if meta else "utf-8"
    try:
        return data.decode(charset, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


def main(corpus: Path, out: Path, size: int) -> None:
    urls = json.loads((corpus / "urls.json").read_text())
    sites = {urlsplit(url).netloc: (key, url) for key, url in urls.items()}
    random.seed(20261223)
    sample = random.sample(sorted(sites.values()), min(size, len(sites)))
    (out / "html").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(24) as pool:
        pages = list(pool.map(fetch, [url for _, url in sample]))
    kept = {}
    for (key, url), html in zip(sample, pages, strict=True):
        if html is not None:
            (out / "html" / f"{key}.html").write_text(html, encoding="utf-8")
            kept[key] = url
    (out / "urls.json").write_text(json.dumps(kept))
    # The pages may have changed since they were annotated: good enough to compare two
    # results, but not to say how good one is.
    for name in ("truth", "truth_struct", "meta"):
        if (corpus / f"{name}.json").exists():
            data = json.loads((corpus / f"{name}.json").read_text())
            (out / f"{name}.json").write_text(json.dumps({k: data[k] for k in kept}))
    print(len(kept), "of", len(sample), "pages")


if __name__ == "__main__":
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        int(sys.argv[3:4][0]) if sys.argv[3:] else 500,
    )
