from __future__ import annotations

import html
import http.cookiejar
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Final

from .models import BookResult, CopyInfo, SourceResult

BASE_URL: Final[str] = "https://www.juntadeandalucia.es"
OPAC_ENTRY: Final[str] = f"{BASE_URL}/cultura/absys/abnopac/abnetcl.cgi"
USER_AGENT: Final[str] = "biblio-search/1.0 (personal catalog lookup)"

SCOPES: Final[dict[str, tuple[str, str, str | None]]] = {
    # clave: (código subcat, etiqueta legible, id de sucursal para filtrar tabla de copias o None)
    "prados": ("MA/MA04/716", "BPM Emilio Prados (Málaga)", "716"),
    "malaga": ("MA/MA04", "Red de Bibliotecas Municipales de Málaga", None),
    "provincial": ("MA/MABP", "Biblioteca Provincial de Málaga", None),
    "andalucia": ("/", "Red de Bibliotecas Públicas de Andalucía", None),
}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_REFRESH_RE = re.compile(r'URL=([^"\'>\s]+)', re.IGNORECASE)
_SEARCH_FORM_ACTION_RE = re.compile(
    r'<form\b[^>]*action="([^"]+)"[^>]*id="abnformSearch"|<form\b[^>]*id="abnformSearch"[^>]*action="([^"]+)"',
    re.IGNORECASE,
)
_UNIT_SPLIT_RE = re.compile(r'<li\b[^>]*class="[^"]*\bc-docs_unit\b[^"]*"[^>]*>', re.IGNORECASE)
_TITLE_MAIN_RE = re.compile(
    r'<span\b[^>]*class="[^"]*\bc-docs_title\b[^"]*"[^>]*>(.*?)</span>',
    re.DOTALL | re.IGNORECASE,
)
_DOC_LINK_RE = re.compile(
    r'href="(/cultura/absys/abnopac/abnetcl\.cgi/[^"]*ACC=165[^"]*)"',
    re.IGNORECASE,
)
_MARC_SPAN_RE = re.compile(
    r'<span\b[^>]*class="js-([A-Za-z0-9_]+)"[^>]*>(.*?)</span>',
    re.DOTALL | re.IGNORECASE,
)
_COPY_SECTION_RE = re.compile(
    r'<button\b[^>]*aria-controls="copias_table(\d+)"[^>]*title="Ver ejemplares ([^"]+)"[^>]*>.*?'
    r'<section\b[^>]*id="copias_table\1"[^>]*>(.*?)</section>',
    re.DOTALL | re.IGNORECASE,
)
_TR_RE = re.compile(r'<tr\b([^>]*)>(.*?)</tr>', re.DOTALL | re.IGNORECASE)
_TD_RE = re.compile(r'<td\b[^>]*>(.*?)</td>', re.DOTALL | re.IGNORECASE)
_DATA_DISP_RE = re.compile(r'data-disp="([^"]*)"', re.IGNORECASE)
_LABEL_SPAN_RE = re.compile(
    r'<span\b[^>]*class="[^"]*\bcopias_label\b[^"]*"[^>]*>.*?</span>',
    re.DOTALL | re.IGNORECASE,
)


def _clean_text(raw: str) -> str:
    text = _TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _extract_cell_value(td_html: str) -> str:
    without_label = _LABEL_SPAN_RE.sub("", td_html)
    return _clean_text(without_label)


def parse_search_html(page_html: str, *, scope_key: str, limit: int = 10) -> list[tuple[BookResult, str]]:
    """Parsea la lista de resultados de AbsysNet. Devuelve pares (BookResult, doc_detail_url)."""
    items: list[tuple[BookResult, str]] = []
    chunks = _UNIT_SPLIT_RE.split(page_html)[1:]

    for chunk in chunks:
        if len(items) >= limit:
            break

        m_title = _TITLE_MAIN_RE.search(chunk)
        marc: dict[str, list[str]] = {}
        for key, val in _MARC_SPAN_RE.findall(chunk):
            cleaned = _clean_text(val)
            if cleaned:
                marc.setdefault(key, []).append(cleaned)

        title = _clean_text(m_title.group(1)).rstrip(" /:") if m_title else ""
        if not title and "T245" in marc:
            title = marc["T245"][0].split(" / ")[0].strip(" /:")
        if not title:
            continue

        authors: list[str] = []
        for field_key in ("T1XX", "T700"):
            for raw_author in marc.get(field_key, []):
                cleaned_author = raw_author.rstrip(" .")
                if cleaned_author and cleaned_author not in authors:
                    authors.append(cleaned_author)

        year = marc.get("FEPU", [""])[0]
        isbn = marc.get("T020a", [""])[0]
        titn = marc.get("TITN", [""])[0]
        permalink = f"{OPAC_ENTRY}?TITN={titn}" if titn else ""

        m_doc = _DOC_LINK_RE.search(chunk)
        doc_url = f"{BASE_URL}{html.unescape(m_doc.group(1))}" if m_doc else ""

        book = BookResult(
            source=f"absys:{scope_key}",
            title=title,
            authors=authors[:3],
            year=year,
            isbn=isbn,
            url=permalink or doc_url,
            available=None,
            summary_status="En catálogo (sin comprobar ejemplar)",
        )
        items.append((book, doc_url))

    return items


def parse_copies_html(detail_html: str, *, branch_id: str | None = None) -> list[CopyInfo]:
    """Parsea las tablas de ejemplares de una ficha de AbsysNet."""
    copies: list[CopyInfo] = []

    for sec_branch_id, branch_name, sec_html in _COPY_SECTION_RE.findall(detail_html):
        if branch_id is not None and sec_branch_id != branch_id:
            continue

        tbody_match = re.search(r"<tbody\b[^>]*>(.*?)</tbody>", sec_html, re.DOTALL | re.IGNORECASE)
        if not tbody_match:
            continue

        for tr_attrs, tr_html in _TR_RE.findall(tbody_match.group(1)):
            tds = _TD_RE.findall(tr_html)
            if len(tds) < 5:
                continue

            sub_location = _extract_cell_value(tds[0])
            copy_type = _extract_cell_value(tds[1])
            call_number = _extract_cell_value(tds[2])
            disp_cell = _extract_cell_value(tds[4])

            m_disp = _DATA_DISP_RE.search(tr_attrs)
            raw_status = html.unescape(m_disp.group(1)).strip() if m_disp else disp_cell
            status_lower = (raw_status or disp_cell).lower()
            is_available = "disponible" in status_lower and "no disponible" not in status_lower

            location_str = html.unescape(branch_name).strip()
            if sub_location:
                location_str = f"{location_str} · {sub_location}"

            copies.append(
                CopyInfo(
                    location=location_str,
                    status="Disponible" if is_available else (raw_status or disp_cell or "No disponible"),
                    available=is_available,
                    format=copy_type,
                    call_number=call_number,
                )
            )

    return copies


def parse_single_detail_html(
    detail_html: str,
    *,
    scope_key: str,
    branch_id: str | None = None,
) -> BookResult | None:
    """Parsea una ficha individual cuando AbsysNet redirige directamente (1 único resultado)."""
    marc: dict[str, list[str]] = {}
    for key, val in _MARC_SPAN_RE.findall(detail_html):
        cleaned = _clean_text(val)
        if cleaned:
            marc.setdefault(key, []).append(cleaned)

    titn = marc.get("TITN", [""])[0]
    if not titn:
        return None

    title = marc.get("ntitl", [""])[0].strip(" /:")
    if not title and "T245" in marc:
        title = marc["T245"][0].split(" / ")[0].strip(" /:")
    if not title:
        return None

    authors: list[str] = []
    for field_key in ("T1XX", "nauth", "T700"):
        for raw_author in marc.get(field_key, []):
            cleaned_author = raw_author.rstrip(" .(").strip()
            if cleaned_author and cleaned_author not in authors:
                authors.append(cleaned_author)

    copies = parse_copies_html(detail_html, branch_id=branch_id)
    if copies:
        avail_count = sum(1 for c in copies if c.available)
        available: bool | None = avail_count > 0
        summary = (
            f"Disponible ({avail_count}/{len(copies)} ejemplares)"
            if avail_count > 0
            else f"No disponible (0/{len(copies)} ejemplares)"
        )
    else:
        available = None
        summary = "En catálogo (ver ficha para ejemplares)"

    return BookResult(
        source=f"absys:{scope_key}",
        title=title,
        authors=authors[:3],
        year=marc.get("FEPU", [""])[0],
        isbn=marc.get("T020a", marc.get("nisbn", [""]))[0],
        url=f"{OPAC_ENTRY}?TITN={titn}",
        available=available,
        summary_status=summary,
        copies=copies,
    )


def _build_opener() -> urllib.request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [
        ("User-Agent", USER_AGENT),
        ("Accept", "text/html,application/xhtml+xml"),
        ("Accept-Language", "es-ES,es;q=0.9"),
    ]
    return opener


def _fetch_detail_by_titn(url: str, branch_id: str | None, timeout: float) -> list[CopyInfo]:
    """Consulta la ficha de un libro por su enlace permanente (TITN) en una sesión propia."""
    opener = _build_opener()
    with opener.open(url, timeout=timeout) as resp:
        body = resp.read().decode("iso-8859-1", errors="replace")

    m_ref = _REFRESH_RE.search(body)
    if m_ref:
        next_url = html.unescape(m_ref.group(1))
        if next_url.startswith("/"):
            next_url = f"{BASE_URL}{next_url}"
        with opener.open(next_url, timeout=timeout) as resp2:
            body = resp2.read().decode("iso-8859-1", errors="replace")

    return parse_copies_html(body, branch_id=branch_id)


def search(
    query: str,
    *,
    scope: str = "prados",
    limit: int = 10,
    check_copies: int = 5,
    only_available: bool = False,
    timeout: float = 15.0,
) -> SourceResult:
    """Busca libros en AbsysNet OPAC (por defecto, BPM Emilio Prados)."""
    if scope not in SCOPES:
        valid = ", ".join(SCOPES)
        return SourceResult(
            source=f"absys:{scope}",
            label=scope,
            query=query,
            error=f"Ámbito desconocido '{scope}'. Opciones válidas: {valid}",
        )

    subcat, label, branch_id = SCOPES[scope]
    opener = _build_opener()

    try:
        # 1. Abrir sesión efímera en AbsysNet
        with opener.open(OPAC_ENTRY, timeout=timeout) as r0:
            entry_html = r0.read().decode("iso-8859-1", errors="replace")

        m_ref = _REFRESH_RE.search(entry_html)
        if not m_ref:
            raise RuntimeError("No se pudo obtener la URL de sesión de AbsysNet.")
        sess_url = f"{BASE_URL}{html.unescape(m_ref.group(1))}"

        with opener.open(sess_url, timeout=timeout) as r1:
            home_html = r1.read().decode("iso-8859-1", errors="replace")

        m_act = _SEARCH_FORM_ACTION_RE.search(home_html)
        if not m_act:
            raise RuntimeError("No se encontró el formulario de búsqueda de AbsysNet.")
        action_path = m_act.group(1) or m_act.group(2)
        action_url = f"{BASE_URL}{action_path}"

        # 2. Seleccionar subcatálogo (p. ej. MA/MA04/716 para BPM Emilio Prados)
        if subcat != "/":
            sub_payload = urllib.parse.urlencode(
                {"ACC": "101", "xindbt": "", "subcat": subcat},
                encoding="iso-8859-1",
            ).encode("ascii")
            with opener.open(action_url, data=sub_payload, timeout=timeout) as r_sub:
                r_sub.read()

        # 3. Ejecutar la búsqueda
        search_payload = urllib.parse.urlencode(
            {
                "ACC": "131",
                "START": "1",
                "FORM": "1",
                "xindbt": "",
                "xmismo": "on",
                "FORM_DIGITAL": "9",
                "xsface": "on",
                "xsqf01": query,
            },
            encoding="iso-8859-1",
        ).encode("ascii")
        with opener.open(action_url, data=search_payload, timeout=timeout) as r_res:
            results_html = r_res.read().decode("iso-8859-1", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return SourceResult(
            source=f"absys:{scope}",
            label=label,
            query=query,
            error=f"Error al consultar AbsysNet ({label}): {exc}",
        )

    parsed = parse_search_html(results_html, scope_key=scope, limit=limit)
    books = [b for b, _ in parsed]

    # Si AbsysNet encontró 1 único resultado, devuelve la ficha directamente en vez de listado
    if not books:
        single = parse_single_detail_html(results_html, scope_key=scope, branch_id=branch_id)
        if single is not None:
            books = [single]
            if only_available:
                books = [b for b in books if b.available is True]
            return SourceResult(
                source=f"absys:{scope}",
                label=label,
                query=query,
                total_found=len(books),
                results=books,
            )

    # 4. Consultar disponibilidad real de los N primeros resultados en paralelo
    to_check = [b for b in books[: max(0, check_copies)] if "TITN=" in b.url]
    if to_check:
        with ThreadPoolExecutor(max_workers=min(5, len(to_check))) as pool:
            futures = {
                pool.submit(_fetch_detail_by_titn, book.url, branch_id, timeout): book
                for book in to_check
            }
            for fut, book in futures.items():
                try:
                    copies = fut.result()
                except Exception:  # noqa: BLE001
                    copies = []

                book.copies = copies
                if copies:
                    avail_count = sum(1 for c in copies if c.available)
                    book.available = avail_count > 0
                    if avail_count > 0:
                        book.summary_status = f"Disponible ({avail_count}/{len(copies)} ejemplares)"
                    else:
                        book.summary_status = f"No disponible (0/{len(copies)} ejemplares)"
                else:
                    book.available = None
                    book.summary_status = "En catálogo (ver ficha para ejemplares)"

    if only_available:
        books = [b for b in books if b.available is True]

    return SourceResult(
        source=f"absys:{scope}",
        label=label,
        query=query,
        total_found=len(books),
        results=books,
    )
