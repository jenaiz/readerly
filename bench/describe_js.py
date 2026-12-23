"""Turn the *.raw.json written by run_js.mjs into stats: describe_js.py OUT_DIR.

Slices (NAME.partN.raw.json) are joined into NAME.json; their times add up.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import describe

groups = defaultdict(list)
for raw in sorted(Path(sys.argv[1]).glob("*.raw.json")):
    groups[raw.name.split(".")[0]].append(raw)
for name, files in groups.items():
    result, seconds = {}, 0.0
    for raw in files:
        data = json.loads(raw.read_text())
        seconds += data.pop("_seconds")
        result |= {k: describe(v) for k, v in data.items()}
    result["_seconds"] = round(seconds, 2)
    (raw.parent / f"{name}.json").write_text(json.dumps(result))
