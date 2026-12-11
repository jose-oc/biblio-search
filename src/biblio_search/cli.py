from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from . import absys, ebiblio
from .models import SourceResult


def _status_badge(available: bool | None) -> str:
    if available is True:
        return "[DISPONIBLE]"
    if available is False:
        return "[PRESTADO]"
    return "[CATÁLOGO]"


def format_human(sources: list[SourceResult], *, show_copies: bool = False) -> str:
    lines: list[str] = []
    for src in sources:
        lines.append(f"=== {src.label} ===")
        if src.error:
            lines.append(f"  Error: {src.error}")
            lines.append("")
            continue

        if not src.results:
            lines.append("  Sin resultados.")
            lines.append("")
            continue

        for idx, book in enumerate(src.results, start=1):
            authors = ", ".join(book.authors) if book.authors else "Autor no especificado"
            year_part = f" ({book.year})" if book.year else ""
            badge = _status_badge(book.available)
            lines.append(f"  {idx}. {badge} {book.title}{year_part}")
            lines.append(f"     Autor: {authors}")
            if book.summary_status:
                lines.append(f"     Estado: {book.summary_status}")
            if show_copies and book.copies:
                for copy in book.copies:
                    sig = f" · Signatura: {copy.call_number}" if copy.call_number else ""
                    fmt = f" [{copy.format}]" if copy.format else ""
                    lines.append(f"       - {copy.status}{fmt} · {copy.location}{sig}")
            elif book.copies:
                # Mostrar signaturas disponibles de forma compacta si existen
                sigs = [c.call_number for c in book.copies if c.available and c.call_number]
                if sigs:
                    unique_sigs = list(dict.fromkeys(sigs))[:2]
                    lines.append(f"     Signatura (estantería): {', '.join(unique_sigs)}")
            if book.url:
                lines.append(f"     Enlace: {book.url}")

        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="biblio",
        description="Consulta rápida de disponibilidad en eBiblio Andalucía y BPM Emilio Prados.",
    )
    parser.add_argument(
        "query",
        nargs="+",
        help="Título, autor o ISBN a buscar.",
    )
    parser.add_argument(
        "-s",
        "--source",
        choices=("all", "ebiblio", "prados"),
        default="all",
        help="Dónde buscar (por defecto: all).",
    )
    parser.add_argument(
        "--scope",
        choices=tuple(absys.SCOPES.keys()),
        default="prados",
        help="Ámbito en AbsysNet: prados (Emilio Prados), malaga (red municipal), provincial, andalucia.",
    )
    parser.add_argument(
        "-n",
        "--limit",
        type=int,
        default=5,
        help="Máximo de resultados por biblioteca (por defecto: 5).",
    )
    parser.add_argument(
        "--check-copies",
        type=int,
        default=5,
        help="Número de resultados de AbsysNet a los que comprobar disponibilidad real (por defecto: 5).",
    )
    parser.add_argument(
        "--only-available",
        action="store_true",
        help="Mostrar solo resultados disponibles ahora mismo.",
    )
    parser.add_argument(
        "--copies",
        action="store_true",
        help="Mostrar el desglose de todos los ejemplares/formatos.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Devolver salida en JSON estructurado (ideal para agentes y scripts).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Timeout en segundos por petición HTTP (por defecto: 15).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    query = " ".join(args.query).strip()
    if not query:
        parser.error("Debes indicar un término de búsqueda.")

    tasks: list[tuple[str, object]] = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        if args.source in ("all", "ebiblio"):
            tasks.append(
                (
                    "ebiblio",
                    pool.submit(
                        ebiblio.search,
                        query,
                        limit=args.limit,
                        only_available=args.only_available,
                        timeout=args.timeout,
                    ),
                )
            )
        if args.source in ("all", "prados"):
            tasks.append(
                (
                    "absys",
                    pool.submit(
                        absys.search,
                        query,
                        scope=args.scope,
                        limit=args.limit,
                        check_copies=min(args.check_copies, args.limit),
                        only_available=args.only_available,
                        timeout=args.timeout,
                    ),
                )
            )

        results: list[SourceResult] = [fut.result() for _, fut in tasks]  # type: ignore[attr-defined]

    if args.json:
        payload = {
            "query": query,
            "sources": [r.to_dict() for r in results],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_human(results, show_copies=args.copies), end="")

    has_error = any(r.error for r in results)
    return 1 if has_error and all(r.error for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
