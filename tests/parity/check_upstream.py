"""Is there a newer Readability.js? python tests/parity/check_upstream.py [VERSION]

Compares the latest release on npm with the one pinned here, or with VERSION. If they
are not the same, it prints what changed and exits with 1. docs/upstream.md says how to
port it. It only reads: nothing that it downloads is run or written to disk.
"""

import base64
import difflib
import hashlib
import io
import json
import os
import re
import secrets
import sys
import tarfile
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
PACKAGE = "@mozilla/readability"
REGISTRY = "https://registry.npmjs.org/"
FILES = ("CHANGELOG.md", "Readability.js", "Readability-readerable.js", "index.d.ts")
MAX_BYTES = 20_000_000


def download(url: str) -> bytes:
    if not url.startswith(REGISTRY):
        raise ValueError(f"not in the npm registry: {url!r}")
    with urllib.request.urlopen(url, timeout=30) as response:
        data: bytes = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"too big: {url}")
    return data


def pinned() -> tuple[str, str]:
    """The version that readerly ports, and its hash."""
    lock = json.loads((HERE / "package-lock.json").read_text("utf-8"))
    package = lock["packages"][f"node_modules/{PACKAGE}"]
    return package["version"], package["integrity"]


def sources(tarball: bytes, integrity: str) -> dict[str, list[str]]:
    """The lines of each of FILES in a package."""
    digest = base64.b64encode(hashlib.sha512(tarball).digest()).decode()
    if f"sha512-{digest}" not in integrity.split():
        raise ValueError("the package does not have the expected hash")
    found = dict.fromkeys(FILES, "")
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as tar:
        for member in tar:
            name = member.name.removeprefix("package/")
            if name in found and member.isfile() and member.size <= MAX_BYTES:
                file = tar.extractfile(member)
                assert file is not None
                found[name] = file.read().decode("utf-8", "replace")
    return {name: text.splitlines() for name, text in found.items()}


def changes(
    old: dict[str, list[str]], new: dict[str, list[str]], versions: tuple[str, str]
) -> list[str]:
    """The diff, with the function that each part belongs to."""
    lines: list[str] = []
    for name in FILES:
        before, after = old[name], new[name]
        labels = (f"{versions[0]}/{name}", f"{versions[1]}/{name}")
        for line in difflib.unified_diff(before, after, *labels, lineterm=""):
            if hunk := re.match(r"@@ -(\d+)", line):
                line += function_at(before, int(hunk[1]) + 2)
            lines.append(line)
    return lines


def function_at(lines: list[str], number: int) -> str:
    """The method of Readability.js where a line is, as in `git diff`."""
    for line in reversed(lines[:number]):
        if method := re.match(r"  (?:async )?(\w+)(?:\(|: function)", line):
            return f" {method[1]}"
    return ""


def show(lines: list[str]) -> None:
    """Print text of others. In GitHub Actions, a line can be a command: not these."""
    token = secrets.token_hex(16)
    in_actions = "GITHUB_ACTIONS" in os.environ
    if in_actions:
        print(f"::stop-commands::{token}")
    for line in lines:
        print(re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "\ufffd", line))
    if in_actions:
        print(f"::{token}::")


def main(arguments: list[str]) -> int:
    version, integrity = pinned()
    package: dict[str, Any] = json.loads(download(REGISTRY + PACKAGE))
    latest = package["dist-tags"]["latest"]
    if not re.fullmatch(r"\d+\.\d+\.\d+(-[\w.-]+)?", latest, re.ASCII):
        raise ValueError(f"not a version: {latest!r}")
    if arguments:
        version = arguments[0]
        integrity = package["versions"][version]["dist"]["integrity"]
    if latest == version:
        print(f"{PACKAGE} {version} is the latest release")
        return 0

    dist = package["versions"][latest]["dist"]
    old = download(package["versions"][version]["dist"]["tarball"])
    new = download(dist["tarball"])
    show(
        changes(
            sources(old, integrity),
            sources(new, dist["integrity"]),
            (version, latest),
        )
    )
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"latest={latest}\n")
    message = f"{PACKAGE} {latest} is out and readerly ports {version}"
    prefix = "::error::" if "GITHUB_ACTIONS" in os.environ else ""
    print(f"{prefix}{message}. See docs/upstream.md")
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main(sys.argv[1:]))
