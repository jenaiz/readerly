"""Get the test pages of Readability.js 0.6.0: python tests/conformance/fetch.py

They are copies of real articles, so they are not in this repo. The commit is the one
of the release, and git checks that what it downloads is that commit.
"""

import subprocess
from pathlib import Path

REPOSITORY = "https://github.com/mozilla/readability"
COMMIT = "04fd32f72b448c12b02ba6c40928b67e510bac49"  # tag 0.6.0
TARGET = Path(__file__).parent / "upstream"


def git(*args: str) -> None:
    subprocess.run(["git", "-C", str(TARGET), *args], check=True)


def main() -> None:
    TARGET.mkdir(exist_ok=True)
    git("init", "--quiet")
    git("config", "core.autocrlf", "false")
    git("config", "core.longpaths", "true")
    git("sparse-checkout", "set", "test/test-pages")
    git("fetch", "--quiet", "--depth=1", "--filter=blob:none", REPOSITORY, COMMIT)
    git("config", "remote.origin.url", REPOSITORY)
    git("config", "remote.origin.promisor", "true")
    git("checkout", "--quiet", "--force", COMMIT)
    print(len(list(TARGET.glob("test/test-pages/*/source.html"))), "pages")


if __name__ == "__main__":
    main()
