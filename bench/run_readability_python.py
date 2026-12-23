"""readability-python (a port of go-readability) in its own venv, because it
takes the same module name as readability-lxml.
run_readability_python.py CORPUS_DIR OUT_DIR"""

import json
import sys
import time
from pathlib import Path

from readability import Readability

sys.path.insert(0, str(Path(__file__).parent))
from common import describe
from run_py import read


def main(corpus: Path, out: Path):
    urls = json.loads((corpus / "urls.json").read_text())
    result, started = {}, time.perf_counter()
    for key, url in urls.items():
        html = read(next(corpus.glob(f"html/{key}.html*")))
        try:
            article, _ = Readability().parse(html, url=url)
            result[key] = describe(article.content if article else "")
        except Exception as exc:
            result[key] = describe("") | {"error": str(exc)[:200]}
    result["_seconds"] = round(time.perf_counter() - started, 2)
    out.mkdir(parents=True, exist_ok=True)
    (out / "readability_python.json").write_text(json.dumps(result))
    print("readability_python", result["_seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
