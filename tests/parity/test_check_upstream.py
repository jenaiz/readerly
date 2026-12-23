import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path

import check_upstream
import pytest

URL = check_upstream.REGISTRY + check_upstream.PACKAGE


def tarball(code: str) -> bytes:
    data = code.encode()
    file = io.BytesIO()
    with tarfile.open(fileobj=file, mode="w:gz") as tar:
        info = tarfile.TarInfo("package/Readability.js")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return file.getvalue()


def integrity(data: bytes) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """An npm registry where 2.0.0 is the latest version and 1.0.0 is pinned."""
    old = tarball("  _clean(e) {\n    a;\n    b;\n    c;\n    d;\n  }\n")
    new = tarball("  _clean(e) {\n    a;\n    b;\n    c;\n::error::x\x1b\n  }\n")
    versions = {
        version: {"dist": {"tarball": f"{URL}/{version}", "integrity": integrity(data)}}
        for version, data in (("1.0.0", old), ("2.0.0", new))
    }
    index = {"dist-tags": {"latest": "2.0.0"}, "versions": versions}
    pages = {
        URL: json.dumps(index).encode(),
        f"{URL}/1.0.0": old,
        f"{URL}/2.0.0": new,
    }
    monkeypatch.setattr(check_upstream, "download", pages.__getitem__)
    monkeypatch.setattr(check_upstream, "pinned", lambda: ("1.0.0", integrity(old)))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return pages


def test_new_version(
    registry: dict[str, bytes], capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_upstream.main([]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[:2] == ["--- 1.0.0/Readability.js", "+++ 2.0.0/Readability.js"]
    assert lines[2] == "@@ -2,5 +2,5 @@ _clean"
    assert "-    d;" in lines
    assert "+::error::x\ufffd" in lines
    assert "2.0.0 is out and readerly ports 1.0.0" in lines[-1]


def test_new_version_in_github_actions(
    registry: dict[str, bytes],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    assert check_upstream.main([]) == 1
    lines = capsys.readouterr().out.splitlines()
    token = lines[0].removeprefix("::stop-commands::")
    assert len(token) == 32
    assert lines[-2] == f"::{token}::"
    assert lines[-1].startswith("::error::")
    assert (tmp_path / "output").read_text() == "latest=2.0.0\n"


def test_same_version(
    registry: dict[str, bytes], capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_upstream.main(["2.0.0"]) == 0
    assert "2.0.0 is the latest release" in capsys.readouterr().out


def test_wrong_hash(registry: dict[str, bytes]) -> None:
    registry[f"{URL}/2.0.0"] = tarball("other")
    with pytest.raises(ValueError, match="hash"):
        check_upstream.main([])


def test_wrong_version(registry: dict[str, bytes]) -> None:
    index = json.loads(registry[URL])
    index["dist-tags"]["latest"] = "2.0.0\nother=1"
    registry[URL] = json.dumps(index).encode()
    with pytest.raises(ValueError, match="not a version"):
        check_upstream.main([])


def test_only_the_registry_is_asked() -> None:
    with pytest.raises(ValueError, match="registry"):
        check_upstream.download("file:///etc/hosts")


def test_the_pin_is_the_same_everywhere() -> None:
    version, _ = check_upstream.pinned()
    package = json.loads((check_upstream.HERE / "package.json").read_text("utf-8"))
    assert package["dependencies"][check_upstream.PACKAGE] == version
    fetch = check_upstream.HERE.parent / "conformance/fetch.py"
    assert f"# tag {version}\n" in fetch.read_text("utf-8")
