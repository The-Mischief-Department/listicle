"""Fetch a product page's title, image and price from its meta tags."""
from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from html import unescape

import httpx

META_RE = re.compile(r"<meta\s+[^>]*>", re.I)
ATTR_RE = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
UA = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


class PreviewError(ValueError):
    pass


@dataclass
class Preview:
    title: str = ""
    image_url: str = ""
    price: Decimal | None = None
    currency: str = ""


def _public_host(url: str) -> None:
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise PreviewError("only http(s) links")
    try:
        infos = socket.getaddrinfo(parts.hostname, None)
    except socket.gaierror as exc:
        raise PreviewError("host not found") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise PreviewError("link points to a private address")


def parse_html(html: str) -> Preview:
    metas: dict[str, str] = {}
    for tag in META_RE.findall(html[:500_000]):
        attrs = {m.group(1).lower(): unescape(m.group(3) if m.group(3) is not None else m.group(4))
                 for m in ATTR_RE.finditer(tag)}
        key = attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
        if key and "content" in attrs and key.lower() not in metas:
            metas[key.lower()] = attrs["content"].strip()
    title = metas.get("og:title") or metas.get("twitter:title") or ""
    if not title:
        m = TITLE_RE.search(html)
        title = unescape(m.group(1)).strip() if m else ""
    price_raw = metas.get("product:price:amount") or metas.get("og:price:amount") or metas.get("price") or ""
    price = None
    if price_raw:
        try:
            price = Decimal(re.sub(r"[^0-9.]", "", price_raw.replace(",", "")))
        except InvalidOperation:
            price = None
    currency = metas.get("product:price:currency") or metas.get("og:price:currency") or metas.get("pricecurrency") or ""
    return Preview(title=title[:300], image_url=metas.get("og:image", "")[:2000], price=price,
                   currency=currency[:3].upper())


def fetch_preview(url: str, transport: httpx.BaseTransport | None = None) -> Preview:
    current = url
    with httpx.Client(timeout=8, transport=transport) as client:
        for _ in range(5):
            if transport is None:
                _public_host(current)
            resp = client.get(current, headers={"User-Agent": UA}, follow_redirects=False)
            if resp.is_redirect and resp.headers.get("location"):
                current = urllib.parse.urljoin(current, resp.headers["location"])
                continue
            if resp.status_code >= 400:
                raise PreviewError(f"page returned HTTP {resp.status_code}")
            return parse_html(resp.text)
    raise PreviewError("too many redirects")
