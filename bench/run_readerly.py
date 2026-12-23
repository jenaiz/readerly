"""Run readerly over a corpus: run_readerly.py CORPUS_DIR OUT_DIR."""

import json
import sys
import time
from pathlib import Path

from readerly import Readability

sys.path.insert(0, str(Path(__file__).parent))
from common import describe
from run_py import read


def main(corpus: Path, out: Path):
    urls = json.loads((corpus / "urls.json").read_text())
    result, seconds = {}, 0.0
    for key, url in urls.items():
        html = read(next(corpus.glob(f"html/{key}.html*")))
        # Like in run_js.mjs, only the extraction is timed.
        started = time.perf_counter()
        article = Readability(html, url).parse()
        seconds += time.perf_counter() - started
        result[key] = describe(article.content if article else "")
    result["_seconds"] = round(seconds, 2)
    out.mkdir(parents=True, exist_ok=True)
    (out / "readerly.json").write_text(json.dumps(result))
    print("readerly", result["_seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
