"""Packaging rules that users of the library depend on."""

import re
from importlib.metadata import files, metadata, requires

import readerly


def test_version_matches_the_installed_package() -> None:
    assert readerly.__version__ == metadata("readerly")["Version"]


def test_lxml_is_the_only_runtime_dependency() -> None:
    names = [re.split(r"[^\w-]", r, maxsplit=1)[0] for r in requires("readerly") or []]
    assert names == ["lxml"]


def test_license_and_notice_are_shipped() -> None:
    shipped = {path.name for path in files("readerly") or []}
    assert {"LICENSE", "NOTICE"} <= shipped
