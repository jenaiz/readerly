"""Run the Python extractors over a corpus: run_py.py CORPUS_DIR OUT_DIR."""

import gzip
import json
import sys
import time
from pathlib import Path

try:
    import trafilatura
except ImportError:  # the readability-python venv
    trafilatura = None
try:
    from readability import Document
except ImportError:
    Document = None

sys.path.insert(0, str(Path(__file__).parent))
from common import describe


def read(path: Path) -> str:
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


EXTRACTORS = {
    "readability_lxml": lambda html, url: Document(html).summary(html_partial=True),
    "trafilatura": lambda html, url: trafilatura.extract(
        html,
        url=url,
        output_format="html",
        include_images=True,
        include_links=True,
        include_tables=True,
        include_comments=False,
    ),
}


def main(corpus: Path, out: Path):
    urls = json.loads((corpus / "urls.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in EXTRACTORS.items():
        result, started = {}, time.perf_counter()
        for key, url in urls.items():
            html = read(next(corpus.glob(f"html/{key}.html*")))
            try:
                result[key] = describe(fn(html, url) or "")
            except Exception as exc:
                result[key] = describe("") | {"error": str(exc)[:200]}
        result["_seconds"] = round(time.perf_counter() - started, 2)
        (out / f"{name}.json").write_text(json.dumps(result))
        print(name, result["_seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
