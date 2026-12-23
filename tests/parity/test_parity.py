"""readerly must return what Readability.js returns for the same page.

Needs Node: `npm ci --ignore-scripts` in this folder. Without it the tests are
skipped, unless READERLY_REQUIRE_PARITY is set, as in CI.
"""

import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from readerly import Readability, is_probably_readerable

HERE = Path(__file__).parent
URL = "https://example.com/articles/page.html"
# The test pages of Readability.js are here if conformance/fetch.py has been run.
UPSTREAM_PAGES = HERE.parent / "conformance/upstream/test/test-pages"
PAGES = {path.stem: path for path in sorted((HERE / "pages").glob("*.html"))} | {
    f"mozilla-{path.parent.name}": path
    for path in sorted(UPSTREAM_PAGES.glob("*/source.html"))
}
PROCESSES = 4


def snake_case(name: str) -> str:
    return re.sub(r"(?=[A-Z])", "_", name).lower()


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    """What Readability.js returns for each page, by file name."""
    node = shutil.which("node")
    if node is None or not (HERE / "node_modules").is_dir():
        if os.environ.get("READERLY_REQUIRE_PARITY"):
            pytest.fail("Node or the parity packages are not installed")
        pytest.skip("run `npm ci --ignore-scripts` in tests/parity")

    def run(names: list[str]) -> list[Any]:
        pages = [
            {"html": PAGES[name].read_text(encoding="utf-8"), "url": URL}
            for name in names
        ]
        done = subprocess.run(
            [node, str(HERE / "readability.mjs")],
            input=json.dumps(pages),
            capture_output=True,
            check=True,
            encoding="utf-8",
            timeout=300,
        )
        results: list[Any] = json.loads(done.stdout)
        return results

    slices = [list(PAGES)[i::PROCESSES] for i in range(PROCESSES)]
    with ThreadPoolExecutor(PROCESSES) as pool:
        return {
            name: result
            for names, results in zip(slices, pool.map(run, slices), strict=True)
            for name, result in zip(names, results, strict=True)
        }


def test_reference_is_the_pinned_version(reference: dict[str, Any]) -> None:
    installed = HERE / "node_modules/@mozilla/readability/package.json"
    package = json.loads((HERE / "package.json").read_text("utf-8"))
    version = json.loads(installed.read_text("utf-8"))["version"]
    assert version == package["dependencies"]["@mozilla/readability"]


def test_reference_extracts_the_article(reference: dict[str, Any]) -> None:
    result = reference["article"]
    assert result["readerable"] is True
    assert result["article"]["title"] == "How bees find their way home"
    assert result["article"]["byline"] == "Ada Example"
    assert "https://example.com/articles/img/bee.jpg" in result["article"]["content"]
    assert "newsletter" not in result["article"]["textContent"]


@pytest.mark.parametrize("name", PAGES)
def test_same_result_as_readability_js(name: str, reference: dict[str, Any]) -> None:
    html = PAGES[name].read_text(encoding="utf-8")
    expected = reference[name]
    assert is_probably_readerable(html) == expected["readerable"]
    article = Readability(html, URL).parse()
    if expected["article"] is None or article is None:
        assert article is expected["article"]
        return
    for field, value in expected["article"].items():
        assert getattr(article, snake_case(field)) == value, field
