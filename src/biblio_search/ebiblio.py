from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request
from typing import Final

from .models import BookResult, CopyInfo, SourceResult

BASE_URL: Final[str] = "https://andalucia.ebiblio.es"
USER_AGENT: Final[str] = "biblio-search/1.0 (personal catalog lookup)"

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ARTICLE_RE = re.compile(
    r'<article\b[^>]*class="[^"]*\bview-details\b[^"]*"[^>]*>(.*?)</article>',
    re.DOTALL | re.IGNORECASE,
)
_TITLE_RE = re.compile(
    r'<h3\b[^>]*class="[^"]*\bdetails-content__title\b[^"]*"[^>]*>(.*?)</h3>',
    re.DOTALL | re.IGNORECASE,
)
_RESOURCE_LINK_RE = re.compile(r'href="(/resources/[^"]+)"', re.IGNORECASE)
_AUTHOR_RE = re.compile(
    r'itemprop="author"[^>]*>.*?<span\b[^>]*itemprop="name"[^>]*>(.*?)</span>',
    re.DOTALL | re.IGNORECASE,
)
_TX_BLOCK_RE = re.compile(
    r'<div\b[^>]*class="[^"]*\bmedium\s+transaction\b[^"]*"[^>]*>(.*?)</div>\s*(?=<div\b[^>]*class="[^"]*\bmedium\s+transaction\b|</section>)',
    re.DOTALL | re.IGNORECASE,
)
_FORMAT_RE = re.compile(
    r'<h4\b[^>]*class="[^"]*\btransaction__title\b[^"]*"[^>]*>(.*?)</h4>',
    re.DOTALL | re.IGNORECASE,
)
_AVAIL_DIV_RE = re.compile(
    r'<div\b[^>]*class="[^"]*\bavailability\b[^"]*"[^>]*>(.*?)</div>',
    re.DOTALL | re.IGNORECASE,
)
_NEXT_AVAIL_RE = re.compile(
    r'<p\b[^>]*class="[^"]*\bnext-availability\b[^"]*"[^>]*>(.*?)</p>',
    re.DOTALL | re.IGNORECASE,
)
_TOTAL_RE = re.compile(r"(\d+)\s+resultados?", re.IGNORECASE)


def _clean_text(raw: str) -> str:
    text = _TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def parse_search_html(page_html: str, limit: int = 10) -> tuple[int | None, list[BookResult]]:
    """Parsea la página de resultados de eBiblio Andalucía."""
    total_found: int | None = None
    m_total = _TOTAL_RE.search(page_html)
    if m_total:
        try:
            total_found = int(m_total.group(1))
        except ValueError:
            total_found = None

    results: list[BookResult] = []
    for article_html in _ARTICLE_RE.findall(page_html):
        if len(results) >= limit:
            break

        m_title = _TITLE_RE.search(article_html)
        if not m_title:
            continue
        title = _clean_text(m_title.group(1)).rstrip(" /;:")

        m_link = _RESOURCE_LINK_RE.search(article_html)
        url = f"{BASE_URL}{m_link.group(1)}" if m_link else ""

        authors = [_clean_text(a) for a in _AUTHOR_RE.findall(article_html)]
        authors = [a for a in dict.fromkeys(authors) if a]

        copies: list[CopyInfo] = []
        # Split transaction blocks cleanly even if nested divs exist
        tx_parts = re.split(
            r'<div\b[^>]*class="[^"]*\bmedium\s+transaction\b[^"]*"[^>]*>',
            article_html,
            flags=re.IGNORECASE,
        )[1:]

        for tx_html in tx_parts:
            m_fmt = _FORMAT_RE.search(tx_html)
            fmt = _clean_text(m_fmt.group(1)) if m_fmt else "Digital"

            m_avail = _AVAIL_DIV_RE.search(tx_html)
            m_next = _NEXT_AVAIL_RE.search(tx_html)
            has_loan_btn = "/loans_confirmation" in tx_html
            has_booking_btn = "/bookings" in tx_html

            if m_avail or has_loan_btn:
                detail = _clean_text(m_avail.group(1)) if m_avail else "Disponible para préstamo"
                copies.append(
                    CopyInfo(
                        location="eBiblio Andalucía",
                        status="Disponible",
                        available=True,
                        format=fmt,
                        detail=detail,
                    )
                )
            elif m_next or has_booking_btn:
                detail = _clean_text(m_next.group(1)) if m_next else "Solo reserva"
                copies.append(
                    CopyInfo(
                        location="eBiblio Andalucía",
                        status="Prestado (reservable)",
                        available=False,
                        format=fmt,
                        detail=detail,
                    )
                )
            else:
                copies.append(
                    CopyInfo(
                        location="eBiblio Andalucía",
                        status="Consultar ficha",
                        available=False,
                        format=fmt,
                    )
                )

        any_available = any(c.available for c in copies) if copies else None
        if copies:
            avail_formats = [c.format for c in copies if c.available]
            unavail_formats = [c.format for c in copies if not c.available]
            parts: list[str] = []
            if avail_formats:
                parts.append(f"Disponible ({', '.join(avail_formats)})")
            if unavail_formats:
                parts.append(f"Prestado ({', '.join(unavail_formats)})")
            summary_status = " · ".join(parts)
        else:
            summary_status = "Sin información de formato"

        results.append(
            BookResult(
                source="ebiblio",
                title=title,
                authors=authors,
                url=url,
                available=any_available,
                summary_status=summary_status,
                copies=copies,
            )
        )

    return total_found, results


def search(
    query: str,
    *,
    limit: int = 10,
    only_available: bool = False,
    timeout: float = 15.0,
) -> SourceResult:
    """Busca libros en eBiblio Andalucía."""
    params: dict[str, str] = {"q": query}
    if only_available:
        params["available"] = "true"

    url = f"{BASE_URL}/resources?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "es-ES,es;q=0.9",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            page_html = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return SourceResult(
            source="ebiblio",
            label="eBiblio Andalucía",
            query=query,
            error=f"Error al consultar eBiblio: {exc}",
        )

    total_found, results = parse_search_html(page_html, limit=limit)
    if only_available:
        results = [r for r in results if r.available is True]

    return SourceResult(
        source="ebiblio",
        label="eBiblio Andalucía",
        query=query,
        total_found=total_found if total_found is not None else len(results),
        results=results,
    )
