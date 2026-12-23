"""What each option of readerly does to every metric:

    options.py CORPUS_DIR [-p PROCESSES] [-v] OPTIONS...

OPTIONS are names joined by commas, such as `unwrap_headings,skip_junk_images`; each
is compared with readerly without options. An option is only good if no metric gets
worse. -v lists the pages that change most.
"""

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bs4 import BeautifulSoup
from common import describe, img_key
from evaluate import TOKEN, expected_headings, prf
from run_py import read

from readerly import Readability


def loadable_images(html: str) -> set[str]:
    """The images that a reader would see: describe() also counts those that still
    have their address in `data-src`, where only a script can find it.
    """
    images = set()
    for image in BeautifulSoup(html, "html.parser").find_all("img"):
        src = (image.get("src") or "").strip()
        if not src or src.startswith("data:"):
            src = (image.get("srcset") or "").strip().split(" ")[0]
        if src and not src.startswith("data:"):
            images.add(img_key(src))
    return images


def agreed_images(corpus: Path, keys: list[str]) -> dict[str, list[str]]:
    """Without a truth for images, those that two other extractors keep."""
    votes: dict[str, dict[str, int]] = {key: {} for key in keys}
    for path in (corpus.parent.parent / "out" / corpus.name).glob("*.json"):
        if ".raw" in path.name or path.stem == "readerly":
            continue
        result = json.loads(path.read_text())
        for key in keys:
            for image in set(result[key]["images"]):
                votes[key][image] = votes[key].get(image, 0) + 1
    return {
        key: [i for i, n in found.items() if n >= 2] for key, found in votes.items()
    }


def run(job: tuple) -> list[dict]:
    """The scores of a page with each set of options."""
    path, url, truth, headings, images, variants = job
    html = read(Path(path))
    if headings is None:
        headings = expected_headings(html, truth)
    scores = []
    for options in variants:
        started = time.perf_counter()
        article = Readability(html, url, **dict.fromkeys(options, True)).parse()
        seconds = time.perf_counter() - started
        got = describe(article.content if article else "")
        precision, recall = prf(truth, got["articleBody"])
        found = {
            "headings": set(got["headings"]),
            "images": loadable_images(article.content if article else ""),
        }
        scores.append(
            {
                "precision": precision,
                "recall": recall,
                "headings_right": len(found["headings"] & set(headings)),
                "headings_got": len(found["headings"]),
                "headings_all": len(set(headings)),
                "images_right": len(found["images"] & set(images)),
                "images_got": len(found["images"]),
                "images_all": len(set(images)),
                "captions": got["captions"],
                "empty": not got["articleBody"].strip(),
                "seconds": seconds,
            }
        )
    return scores


def f1(precision: float, recall: float) -> float:
    both = precision + recall
    return 2 * precision * recall / both if both else 0.0


def summary(pages: list[dict], groups: dict[str, list[int]]) -> dict[str, float]:
    def total(name: str) -> float:
        return sum(page[name] for page in pages)

    row = {}
    for name, members in groups.items():
        p = statistics.mean(pages[i]["precision"] for i in members)
        r = statistics.mean(pages[i]["recall"] for i in members)
        row[f"F1 {name}"] = f1(p, r)
        if name in ("all", "articles"):
            row |= {f"precision {name}": p, f"recall {name}": r}
    for name in ("headings", "images"):
        right = total(f"{name}_right")
        row[f"{name} recall"] = right / (total(f"{name}_all") or 1)
        row[f"{name} precision"] = right / (total(f"{name}_got") or 1)
    return row | {
        "pages F1>0.9": sum(f1(p["precision"], p["recall"]) > 0.9 for p in pages),
        "pages F1>=0.5": sum(f1(p["precision"], p["recall"]) >= 0.5 for p in pages),
        "pages with text": sum(not p["empty"] for p in pages),
        "captions": total("captions"),
        "ms per page": 1000 * total("seconds") / len(pages),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("options", nargs="+")
    parser.add_argument("-p", type=int, default=5)
    parser.add_argument("-v", action="store_true")
    args = parser.parse_args()
    corpus = args.corpus

    def load(name: str) -> dict:
        path = corpus / f"{name}.json"
        return json.loads(path.read_text()) if path.exists() else {}

    urls, truth, struct, meta = map(load, ("urls", "truth", "truth_struct", "meta"))
    keys = list(urls)
    images = {} if struct else agreed_images(corpus, keys)
    variants = [[], *(names.split(",") for names in args.options)]
    jobs = [
        (
            str(next(corpus.glob(f"html/{key}.html*"))),
            urls[key],
            truth[key],
            struct[key]["headings"] if struct else None,
            struct[key]["images"] if struct else images[key],
            variants,
        )
        for key in keys
    ]
    with ProcessPoolExecutor(args.p) as pool:
        results = list(pool.map(run, jobs, chunksize=8))

    groups = {"all": list(range(len(keys)))}
    long = [i for i, key in enumerate(keys) if len(TOKEN.findall(truth[key])) >= 250]
    groups["articles"] = long
    groups["others"] = sorted(set(groups["all"]) - set(long))
    for field in ("language", "level"):
        for value in sorted({m[field] for m in meta.values()}):
            groups[value] = [i for i, k in enumerate(keys) if meta[k][field] == value]
    rows = [
        summary([page[i] for page in results], groups) for i in range(len(variants))
    ]
    print(f"{corpus.name}: {len(keys)} pages, {len(long)} articles")
    print(f"{'':20}{'base':>9}" + "".join(f"{o[:22]:>24}" for o in args.options))
    for metric, base in rows[0].items():
        line = f"{metric:20}{base:9.4f}"
        for row in rows[1:]:
            change = row[metric] - base
            worse = change < -1e-9 and metric != "ms per page"
            line += f"{row[metric]:14.4f} {change:+.4f}{' !' if worse else '  '}"
        print(line)
    for i, names in enumerate(args.options, start=1):
        change = {
            key: f1(page[i]["precision"], page[i]["recall"])
            - f1(page[0]["precision"], page[0]["recall"])
            for key, page in zip(keys, results, strict=True)
        }
        order = sorted((k for k in keys if abs(change[k]) > 0.005), key=change.get)
        better = sum(change[k] > 0 for k in order)
        print(f"{names}: text better in {better} pages, worse in {len(order) - better}")
        if args.v:
            for key in order[:12] + order[-12:]:
                print(f"  {change[key]:+.3f} {key} {urls[key][:90]}")


if __name__ == "__main__":
    main()
