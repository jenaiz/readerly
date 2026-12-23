"""URLs as browsers read them: https://url.spec.whatwg.org

urllib.parse follows the RFCs, which give other results: it does not encode the
path, lowercase the host, drop the default port or accept backslashes.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace

_SPECIAL = {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21, "file": None}
_SCHEME = re.compile(r"([a-zA-Z][a-zA-Z0-9+\-.]*):")
_EDGES = "".join(map(chr, range(0x21)))
_DRIVE = re.compile(r"[a-zA-Z][:|]\Z")
_FORBIDDEN_HOST = re.compile(r"[\x00\t\n\r #/:<>?@\[\\\]^|]")
_FORBIDDEN_DOMAIN = re.compile(r"[\x00-\x20\"#%/:<>?@\[\\\]^`{|}\x7f]")
_PERCENT = re.compile(rb"%([0-9a-fA-F]{2})")

_CONTROL = ""
_FRAGMENT = ' "<>`'
_QUERY = ' "#<>'
_SPECIAL_QUERY = _QUERY + "'"
_PATH = _QUERY + "?^`{}"
_USERINFO = _PATH + "/:;=@[\\]|"


def _encode(text: str, unsafe: str) -> str:
    out = []
    for char in text:
        if " " <= char <= "~" and char not in unsafe:
            out.append(char)
        else:
            data = char.encode("utf-8", "replace") if char < "\ud800" else b""
            data = data or char.encode("utf-16", "surrogatepass").decode(
                "utf-16", "replace"
            ).encode("utf-8")
            out.extend(f"%{byte:02X}" for byte in data)
    return "".join(out)


@dataclass
class Url:
    scheme: str
    username: str = ""
    password: str = ""
    host: str | None = None
    port: int | None = None
    path: list[str] = field(default_factory=list)
    opaque: str | None = None
    query: str | None = None
    fragment: str | None = None

    @property
    def href(self) -> str:
        out = self.scheme + ":"
        if self.host is not None:
            out += "//"
            if self.username or self.password:
                out += self.username
                if self.password:
                    out += ":" + self.password
                out += "@"
            out += self.host
            if self.port is not None:
                out += f":{self.port}"
        elif self.opaque is None and len(self.path) > 1 and self.path[0] == "":
            out += "/."
        if self.opaque is not None:
            out += self.opaque
        else:
            out += "".join("/" + part for part in self.path)
        if self.query is not None:
            out += "?" + self.query
        if self.fragment is not None:
            out += "#" + self.fragment
        return out


def _ipv4_number(part: str) -> int | None:
    if not part:
        return None
    digits, base = part, 10
    if part[:2].lower() == "0x":
        digits, base = part[2:], 16
    elif len(part) > 1 and part[0] == "0":
        digits, base = part[1:], 8
    if not digits:
        return 0
    allowed = "0123456789abcdef"[:base]
    if any(char not in allowed for char in digits.lower()):
        return None
    return int(digits, base)


def _ipv4(host: str) -> str | None:
    """The address if the host is one, the host if not, None if it is wrong."""
    parts = host.split(".")
    if parts[-1] == "" and len(parts) > 1:
        parts.pop()
    last = parts[-1]
    if not (last.isascii() and last.isdigit()) and _ipv4_number(last) is None:
        return host
    numbers = [_ipv4_number(part) for part in parts]
    if len(numbers) > 4 or None in numbers:
        return None
    values = [number for number in numbers if number is not None]
    if any(n > 255 for n in values[:-1]) or values[-1] >= 256 ** (5 - len(values)):
        return None
    address = values[-1] + sum(n * 256 ** (3 - i) for i, n in enumerate(values[:-1]))
    return ".".join(str(address >> shift & 255) for shift in (24, 16, 8, 0))


def _ipv6(text: str) -> str | None:
    head, double, tail = text.partition("::")
    if "::" in tail:
        return None

    def pieces(part: str) -> list[int] | None:
        values: list[int] = []
        items = part.split(":") if part else []
        for i, item in enumerate(items):
            if "." in item and i == len(items) - 1:
                octets = item.split(".")
                if len(octets) != 4 or not all(
                    re.fullmatch(r"0|[1-9][0-9]{0,2}", o) and int(o) < 256
                    for o in octets
                ):
                    return None
                a, b, c, d = map(int, octets)
                values += [a << 8 | b, c << 8 | d]
            elif re.fullmatch(r"[0-9a-fA-F]{1,4}", item):
                values.append(int(item, 16))
            else:
                return None
        return values

    left, right = pieces(head), pieces(tail)
    if left is None or right is None:
        return None
    missing = 8 - len(left) - len(right)
    if missing < 1 if double else missing != 0:
        return None
    address = left + [0] * missing + right
    # Shorten the first of the longest runs of two or more zeros.
    start, length = -1, 1
    for i in range(8):
        run = 0
        while i + run < 8 and address[i + run] == 0:
            run += 1
        if run > length:
            start, length = i, run
    if start < 0:
        return "[" + ":".join(f"{n:x}" for n in address) + "]"
    before = ":".join(f"{n:x}" for n in address[:start])
    after = ":".join(f"{n:x}" for n in address[start + length :])
    return f"[{before}::{after}]"


def _domain_to_ascii(domain: str) -> str | None:
    if domain.isascii() and "xn--" not in domain.lower():
        return domain.lower()
    domain = unicodedata.normalize("NFKC", domain.replace("\u3002", "."))
    domain = unicodedata.normalize("NFKC", domain.lower())
    domain = domain.replace("\xad", "").replace("\u200b", "")
    labels = []
    for label in domain.split("."):
        if label.startswith("xn--"):
            try:
                decoded = label[4:].encode("ascii").decode("punycode")
            except (UnicodeError, ValueError):
                return None
            if not decoded or decoded.isascii():
                return None
        elif not label.isascii():
            try:
                label = "xn--" + label.encode("punycode").decode("ascii")
            except UnicodeError:
                return None
        labels.append(label)
    return ".".join(labels)


def _parse_host(host: str, special: bool) -> str | None:
    if host.startswith("["):
        return _ipv6(host[1:-1]) if host.endswith("]") else None
    if not special:
        return None if _FORBIDDEN_HOST.search(host) else _encode(host, _CONTROL)
    data = _PERCENT.sub(
        lambda m: bytes([int(m[1], 16)]), host.encode("utf-8", "replace")
    )
    domain = _domain_to_ascii(data.decode("utf-8", "replace"))
    if not domain or _FORBIDDEN_DOMAIN.search(domain):
        return None
    return _ipv4(domain)


def _parse_path(url: Url, text: str) -> None:
    """Add the segments of `text` to the path of `url`."""
    special = url.scheme in _SPECIAL
    if special:
        text = text.replace("\\", "/")
    segments = text.split("/")
    for i, segment in enumerate(segments):
        is_last = i == len(segments) - 1
        dots = segment.lower().replace("%2e", ".")
        if dots == "..":
            keep_drive = (
                url.scheme == "file"
                and len(url.path) == 1
                and re.fullmatch(r"[a-zA-Z]:", url.path[0])
            )
            if url.path and not keep_drive:
                url.path.pop()
            if is_last:
                url.path.append("")
        elif dots == ".":
            if is_last:
                url.path.append("")
        else:
            if url.scheme == "file" and not url.path and _DRIVE.match(segment):
                segment = segment[0] + ":"
            url.path.append(_encode(segment, _PATH))


def _parse_authority(url: Url, text: str) -> bool:
    special = url.scheme in _SPECIAL
    credentials, at, host = text.rpartition("@")
    if at:
        username, _, password = credentials.partition(":")
        url.username = _encode(username, _USERINFO)
        url.password = _encode(password, _USERINFO)
        if not host:
            return False
    match = re.fullmatch(r"(\[[^\]]*\]|[^:]*)(?::(.*))?", host, re.DOTALL)
    if match is None:
        return False
    name, port = match[1], match[2]
    if not name:
        if special or port is not None or at:
            return False
        url.host = ""
        return True
    url.host = _parse_host(name, special)
    if url.host is None:
        return False
    if port:
        if not re.fullmatch(r"[0-9]+", port) or int(port[:9]) > 65535:
            return False
        url.port = int(port) if int(port) != _SPECIAL.get(url.scheme) else None
    return True


def _parse(text: str, base: Url | None = None) -> Url | None:
    text = re.sub(r"[\t\n\r]", "", text.strip(_EDGES))
    text, hash_, fragment = text.partition("#")
    new_fragment = _encode(fragment, _FRAGMENT) if hash_ else None

    match = _SCHEME.match(text)
    if match is not None:
        scheme, rest = match[1].lower(), text[match.end() :]
        same = base is not None and base.scheme == scheme and base.opaque is None
        if scheme not in _SPECIAL and not rest.startswith("/"):
            path, mark, query = rest.partition("?")
            opaque = _encode(path, _CONTROL)
            if path.endswith(" ") and (mark or hash_):
                opaque = opaque[:-1] + "%20"
            return Url(
                scheme,
                opaque=opaque,
                query=_encode(query, _QUERY) if mark else None,
                fragment=new_fragment,
            )
        if scheme in _SPECIAL and scheme != "file":
            if not (same and rest[:1] not in ("/", "\\")) and not (
                same and rest[:2] not in ("//", "/\\", "\\/", "\\\\")
            ):
                rest = "//" + rest.lstrip("/\\")
        elif scheme != "file" or not same:
            base = None
    else:
        if base is None:
            return None
        if base.opaque is not None:
            if text or not hash_:
                return None
            return replace(base, fragment=new_fragment)
        scheme, rest = base.scheme, text

    special = scheme in _SPECIAL
    url = Url(scheme, fragment=new_fragment)
    rest, mark, query = rest.partition("?")
    if mark:
        url.query = _encode(query, _SPECIAL_QUERY if special else _QUERY)
    slashes = "/\\" if special else "/"

    if len(rest) > 1 and rest[0] in slashes and rest[1] in slashes:
        after = rest[2:]
        if scheme in _SPECIAL and scheme != "file":
            after = after.lstrip("/\\")
        end = next((i for i, c in enumerate(after) if c in slashes), len(after))
        authority, path = after[:end], after[end:]
        if scheme == "file":
            if _DRIVE.match(authority):
                url.host, path = "", "/" + after
            elif not authority:
                url.host = ""
            else:
                host = _parse_host(authority, True)
                if host is None:
                    return None
                url.host = "" if host == "localhost" else host
        elif not _parse_authority(url, authority):
            return None
        if path or special:
            _parse_path(url, path[1:])
        return url

    if base is not None and base.scheme == scheme:
        url.username, url.password = base.username, base.password
        url.host, url.port = base.host, base.port
        if rest[:1] and rest[0] in slashes:
            _parse_path(url, rest[1:])
        elif rest:
            url.path = base.path[:-1]
            _parse_path(url, rest)
        else:
            url.path = list(base.path)
            if not mark:
                url.query = base.query
        return url

    if scheme == "file":
        url.host = ""
    _parse_path(url, rest.lstrip(slashes) if scheme == "file" else rest[1:])
    return url


def resolve(text: str, base: str | None = None) -> str | None:
    """`new URL(text, base).href`, or None where that throws."""
    parsed_base = None
    if base is not None:
        parsed_base = _parse(base)
        if parsed_base is None:
            return None
    url = _parse(text, parsed_base)
    return None if url is None else url.href
