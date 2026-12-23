"""readerly must return what Readability.js returns for the same page.

Needs Node: `npm ci --ignore-scripts` in this folder. Without it the tests are
skipped, unless READERLY_REQUIRE_PARITY is set, as in CI.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import readerly

HERE = Path(__file__).parent
URL = "https://example.com/articles/page.html"
PAGES = sorted((HERE / "pages").glob("*.html"))
UPSTREAM_VERSION = "0.6.0"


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
    pages = [{"html": p.read_text(encoding="utf-8"), "url": URL} for p in PAGES]
    done = subprocess.run(
        [node, str(HERE / "readability.mjs")],
        input=json.dumps(pages),
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=120,
    )
    return dict(zip([p.name for p in PAGES], json.loads(done.stdout), strict=True))


def test_reference_is_the_pinned_version(reference: dict[str, Any]) -> None:
    package = HERE / "node_modules/@mozilla/readability/package.json"
    assert json.loads(package.read_text("utf-8"))["version"] == UPSTREAM_VERSION


def test_reference_extracts_the_article(reference: dict[str, Any]) -> None:
    result = reference["article.html"]
    assert result["readerable"] is True
    assert result["article"]["title"] == "How bees find their way home"
    assert result["article"]["byline"] == "Ada Example"
    assert "https://example.com/articles/img/bee.jpg" in result["article"]["content"]
    assert "newsletter" not in result["article"]["textContent"]


@pytest.mark.xfail(
    not hasattr(readerly, "Readability"),
    reason="the extractor is not ported yet",
    raises=AttributeError,
)
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_same_result_as_readability_js(page: Path, reference: dict[str, Any]) -> None:
    port: Any = readerly
    html = page.read_text(encoding="utf-8")
    expected = reference[page.name]
    assert port.is_probably_readerable(html) == expected["readerable"]
    article = port.Readability(html, URL).parse()
    if expected["article"] is None:
        assert article is None
        return
    for name, value in expected["article"].items():
        assert getattr(article, snake_case(name)) == value, name
