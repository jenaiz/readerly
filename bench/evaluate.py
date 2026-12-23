"""Score extractors: evaluate.py CORPUS_DIR OUT_DIR.

Text: Zyte's article-extraction-benchmark metric (4-word shingles, per-page
normalised precision/recall), when the corpus has truth.json.
Headings: h2-h4 of the original page whose text is a paragraph of the truth
(the article's own section titles); recall = kept as headings.
Images: no truth exists, so an image counts as the article's when at least
two extractors keep it; recall over those, and "solo" = kept by this one only.
"""

import gzip
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent))
from common import norm

TOKEN = re.compile(r"\w+", re.UNICODE)


def shingles(text, n=4):
    tokens = TOKEN.findall(text or "")
    return Counter(
        tuple(tokens[i : i + n])
        for i in range(max(1, len(tokens) - n + 1))
        if tokens[i : i + n]
    )


def prf(true, pred):
    t, p = shingles(true), shingles(pred)
    tp = sum((t & p).values())
    fp, fn = sum(p.values()) - tp, sum(t.values()) - tp
    if fp == fn == 0:
        return 1.0, 1.0
    return (tp / (tp + fp) if tp + fp else 0.0), (tp / (tp + fn) if tp + fn else 0.0)


def expected_headings(html, truth):
    lines = {norm(line) for line in truth.split("\n") if line.strip()}
    soup = BeautifulSoup(html, "html.parser")
    return {norm(h.get_text(" ")) for h in soup.find_all(["h2", "h3", "h4"])} & lines


def read(path):
    raw = path.read_bytes()
    return (gzip.decompress(raw) if path.suffix == ".gz" else raw).decode(
        "utf-8", "replace"
    )


def main(corpus, out):
    truth = (
        json.loads((corpus / "truth.json").read_text())
        if (corpus / "truth.json").exists()
        else {}
    )
    results = {
        p.stem: json.loads(p.read_text())
        for p in sorted(out.glob("*.json"))
        if ".raw" not in p.name
    }
    for r in results.values():
        r.pop("_seconds_", None)
    keys = [k for k in next(iter(results.values())) if not k.startswith("_")]
    struct_path = corpus / "truth_struct.json"
    if struct_path.exists():  # annotated main content: real truth for both
        struct = json.loads(struct_path.read_text())
        heads = {k: set(struct[k]["headings"]) for k in keys}
        agreed = {k: set(struct[k]["images"]) for k in keys}
    else:
        heads = (
            {
                k: expected_headings(
                    read(next(corpus.glob(f"html/{k}.html*"))), truth[k]
                )
                for k in keys
            }
            if truth
            else {}
        )
        votes = {
            k: Counter(i for r in results.values() for i in set(r[k]["images"]))
            for k in keys
        }
        agreed = {k: {i for i, n in v.items() if n >= 2} for k, v in votes.items()}
    meta = (
        json.loads((corpus / "meta.json").read_text())
        if (corpus / "meta.json").exists()
        else {}
    )
    rows = []
    for name, r in results.items():
        row = {"extractor": name, "seconds": r["_seconds"]}
        if truth:
            ps, rs = zip(
                *(prf(truth[k], r[k]["articleBody"]) for k in keys), strict=True
            )
            p, rc = statistics.mean(ps), statistics.mean(rs)
            f1s = [
                2 * a * b / (a + b) if a + b else 0 for a, b in zip(ps, rs, strict=True)
            ]
            row |= {
                "F1": 2 * p * rc / (p + rc),
                "precision": p,
                "recall": rc,
                "pages_F1<0.5": sum(f < 0.5 for f in f1s),
                "pages_F1>0.9": sum(f > 0.9 for f in f1s),
            }
            exp = sum(len(h) for h in heads.values())
            kept = sum(len(heads[k] & set(r[k]["headings"])) for k in keys)
            row["headings_recall"] = kept / exp if exp else None
            got = sum(len(set(r[k]["headings"])) for k in keys)
            row["headings_precision"] = kept / got if got else None
            long_idx = [
                i for i, k in enumerate(keys) if len(TOKEN.findall(truth[k])) >= 250
            ]
            if long_idx and len(long_idx) < len(keys):
                gp = statistics.mean(ps[i] for i in long_idx)
                gr = statistics.mean(rs[i] for i in long_idx)
                row[f"F1_articles({len(long_idx)})"] = (
                    2 * gp * gr / (gp + gr) if gp + gr else 0.0
                )
            for group in sorted(
                {m.get("language") for m in meta.values()}
                | {m.get("level") for m in meta.values()} - {None}
            ):
                idx = [
                    i
                    for i, k in enumerate(keys)
                    if group in (meta[k].get("language"), meta[k].get("level"))
                ]
                gp, gr = (
                    statistics.mean(ps[i] for i in idx),
                    statistics.mean(rs[i] for i in idx),
                )
                row[f"F1_{group}"] = 2 * gp * gr / (gp + gr) if gp + gr else 0.0
        exp = sum(len(a) for a in agreed.values())
        row["images_recall"] = (
            sum(len(agreed[k] & set(r[k]["images"])) for k in keys) / exp
            if exp
            else None
        )
        row["images_solo"] = sum(len(set(r[k]["images"]) - agreed[k]) for k in keys)
        got = sum(len(set(r[k]["images"])) for k in keys)
        row["images_precision"] = (got - row["images_solo"]) / got if got else None
        row["captions"] = sum(r[k]["captions"] for k in keys)
        row["links"] = sum(r[k]["links"] for k in keys)
        row["empty_pages"] = sum(not r[k]["articleBody"].strip() for k in keys)
        rows.append(row)
    print(
        f"pages={len(keys)} expected_headings={sum(len(h) for h in heads.values())} agreed_images={sum(len(a) for a in agreed.values())}"
    )
    for row in sorted(rows, key=lambda x: -x.get("F1", 0)):
        print(
            "  ".join(
                f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
                for k, v in row.items()
            )
        )
    (out / "_scores.txt").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
