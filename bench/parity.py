"""Compare readerly with Readability.js, field by field, over a corpus.

    parity.py CORPUS_DIR [PROCESSES]

It needs the packages of tests/parity (`npm ci --ignore-scripts` there). Exact
equality is the goal; the F1 of the words says how far the others are.
"""

import json
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from readerly import Readability, is_probably_readerable

sys.path.insert(0, str(Path(__file__).parent))
from run_py import read

REFERENCE = Path(__file__).parent.parent / "tests/parity/readability.mjs"
BATCH = 20


def words_f1(a: str, b: str) -> float:
    counts = [Counter(re.findall(r"\w+", text)) for text in (a, b)]
    total = sum(counts[0].values()) + sum(counts[1].values())
    return 2 * sum((counts[0] & counts[1]).values()) / total if total else 1.0


def compare(html: str, url: str, expected: dict) -> tuple[list[str], float, float]:
    """The fields that differ, the F1 of the text and the seconds of readerly."""
    started = time.perf_counter()
    readerable = is_probably_readerable(html)
    article = Readability(html, url).parse()
    seconds = time.perf_counter() - started
    differ = [] if readerable == expected["readerable"] else ["readerable"]
    reference = expected["article"]
    if article is None or reference is None:
        same = article is reference
        return differ + ([] if same else ["no article"]), float(same), seconds
    for name, value in reference.items():
        attribute = re.sub(r"(?=[A-Z])", "_", name).lower()
        if getattr(article, attribute) != value:
            differ.append(name)
    return differ, words_f1(article.text_content, reference["textContent"]), seconds


def run(batch: list[tuple[str, str, str]]) -> list[tuple]:
    pages = [{"html": read(Path(path)), "url": url} for _, path, url in batch]
    done = subprocess.run(
        ["node", "--max-old-space-size=3000", str(REFERENCE)],
        input=json.dumps(pages),
        capture_output=True,
        check=True,
        encoding="utf-8",
    )
    rows = []
    for (key, _, _), page, expected in zip(
        batch, pages, json.loads(done.stdout), strict=True
    ):
        if "error" in expected:
            rows.append((key, None, 0.0, 0.0, 0.0))
            continue
        differ, f1, seconds = compare(page["html"], page["url"], expected)
        rows.append((key, differ, f1, seconds, expected["seconds"]))
    return rows


def main(corpus: Path, processes: int) -> None:
    urls = json.loads((corpus / "urls.json").read_text())
    pages = [
        (key, str(next(corpus.glob(f"html/{key}.html*"))), url)
        for key, url in urls.items()
    ]
    batches = [pages[i : i + BATCH] for i in range(0, len(pages), BATCH)]
    with ProcessPoolExecutor(processes) as pool:
        rows = [row for result in pool.map(run, batches) for row in result]
    compared = [row for row in rows if row[1] is not None]
    different = sorted((row for row in compared if row[1]), key=lambda row: row[2])
    total = len(compared)
    print(
        f"{total - len(different)} of {total} pages with the same result "
        f"({len(rows) - total} more that the reference cannot read)"
    )
    print("fields:", dict(Counter(f for row in different for f in row[1])))
    for limit in (0.99, 0.9, 0.5):
        print(f"text with F1 < {limit}:", sum(row[2] < limit for row in different))
    mean = [1000 * sum(row[i] for row in compared) / total for i in (3, 4)]
    print(f"ms per page: readerly {mean[0]:.0f}, Readability.js {mean[1]:.0f}")
    for key, differ, f1, *_ in different[:30]:
        print(f"  {f1:.3f} {key} {','.join(differ)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 6)
