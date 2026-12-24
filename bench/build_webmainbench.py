"""Sample WebMainBench into a corpus folder:
build_webmainbench.py webmainbench.jsonl CORPUS_DIR [N [OTHER_CORPUS...]]

Its truth is the human-annotated main_html, so text, headings and images
all have a real reference. Up to a third of the pages are in other languages
than English; the rest are English ones. Both are chosen at random.
The pages of each OTHER_CORPUS are left out: improvements are made with one
sample and judged with another.
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import describe

source, corpus = Path(sys.argv[1]), Path(sys.argv[2])
size = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
used: set[str] = set()
for other_corpus in sys.argv[4:]:
    used |= set(json.loads((Path(other_corpus) / "urls.json").read_text()))
rows = [row for row in map(json.loads, source.open()) if row["track_id"] not in used]
random.seed(20261223)
other = [r for r in rows if r["meta"]["language"] != "en"]
english = [r for r in rows if r["meta"]["language"] == "en"]
sample = random.sample(other, min(len(other), size // 3))
sample += random.sample(english, size - len(sample))
(corpus / "html").mkdir(parents=True, exist_ok=True)
urls, truth, struct, meta = {}, {}, {}, {}
for row in sample:
    key = row["track_id"]
    (corpus / "html" / f"{key}.html").write_text(row["html"])
    urls[key] = row["url"]
    described = describe(row["main_html"])
    truth[key] = described["articleBody"]
    struct[key] = {"headings": described["headings"], "images": described["images"]}
    meta[key] = row["meta"]
for name, data in (
    ("urls", urls),
    ("truth", truth),
    ("truth_struct", struct),
    ("meta", meta),
):
    (corpus / f"{name}.json").write_text(json.dumps(data))
print(len(sample), "pages")
