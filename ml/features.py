"""Pure lexical features. Parsing a URL never resolves or visits its host."""
import ipaddress
import math
import re
import unicodedata
from collections import Counter
from urllib.parse import SplitResult, unquote, urlsplit

import tldextract

SUFFIX = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True, cache_dir=None)
URL_RE = re.compile(r"https?://[^\s<>\"'\[\]]+|\bwww\.[^\s<>\"'\[\]]+", re.I)
KEYWORDS = re.compile(r"verify|login|secure|account|wallet|update|confirm|reset|password|signin", re.I)


def normalize(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text).casefold()
    visible = "".join(char for char in cleaned if unicodedata.category(char) != "Cf")
    return " ".join(visible.split())


def parse_url(value: str) -> tuple[SplitResult, str]:
    url = value.strip()
    if not url or len(url) > 4096 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        raise ValueError("Enter a valid HTTP or HTTPS URL.")
    try:
        if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
            if re.match(r"^(data|javascript|file|mailto|ftp):", url, re.I):
                raise ValueError
            url = "https://" + url
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError
        host = parts.hostname.rstrip(".").encode("idna").decode("ascii")
        port = parts.port
        if not host or len(host) > 253 or port == 0:
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            labels = host.split(".")
            if len(labels) < 2 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
                raise ValueError from None
        return parts, host
    except (ValueError, UnicodeError):
        raise ValueError("Enter a valid HTTP or HTTPS URL.") from None


def domain_group(value: str) -> str:
    _, host = parse_url(value)
    suffix = SUFFIX(host)
    return suffix.top_domain_under_public_suffix or host


def url_features(value: str) -> dict[str, float]:
    parts, host = parse_url(value)
    suffix = SUFFIX(host)
    try:
        ipaddress.ip_address(host)
        is_ip = 1
    except ValueError:
        is_ip = 0
    normalized = parts.geturl()
    return {
        "length": len(normalized),
        "hostname_length": len(host),
        "subdomains": len(suffix.subdomain.split(".")) if suffix.subdomain and not is_ip else 0,
        "keyword_count": len(KEYWORDS.findall(unquote(host + parts.path + parts.query))),
        "special_characters": len(re.findall(r"[^a-z0-9]", normalized, re.I)),
        "ip_address": is_ip,
        "encoded_octets": len(re.findall(r"%[0-9a-f]{2}", normalized, re.I)),
        "punycode": int(any(label.startswith("xn--") for label in host.split("."))),
        "domain_entropy": -sum((n / len(host)) * math.log2(n / len(host)) for n in Counter(host).values()),
        "https": int(parts.scheme == "https"),
        "query_parameters": len(parts.query.split("&")) if parts.query else 0,
        "digit_count": sum(char.isdigit() for char in host),
        "hyphens": host.count("-"),
        "path_depth": sum(bool(piece) for piece in parts.path.split("/")),
        "has_userinfo": int(parts.username is not None),
        "nonstandard_port": int(parts.port not in {None, 80, 443}),
        "unknown_suffix": int(not suffix.suffix and not is_ip),
    }


def extract_urls(text: str, max_urls: int = 5) -> list[str]:
    found: dict[tuple[str, str, str, str, str], str] = {}
    for match in URL_RE.finditer(text):
        candidate = match.group().rstrip(").,;!?")
        try:
            parts, host = parse_url(candidate)
        except ValueError:
            continue
        found.setdefault((host, parts.netloc, parts.path, parts.query, parts.scheme), candidate)
        if len(found) == max_urls:
            break
    return list(found.values())
