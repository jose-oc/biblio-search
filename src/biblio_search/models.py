from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CopyInfo:
    """Información de disponibilidad de un ejemplar o formato."""

    location: str
    status: str  # e.g. "Disponible", "Prestado", "Reservable"
    available: bool
    format: str = ""
    call_number: str = ""  # Signatura en estantería (solo biblioteca física)
    detail: str = ""


@dataclass
class BookResult:
    """Resultado normalizado de una búsqueda en cualquiera de las bibliotecas."""

    source: str  # "ebiblio" | "emilio_prados" (u otro ámbito AbsysNet)
    title: str
    authors: list[str] = field(default_factory=list)
    year: str = ""
    isbn: str = ""
    url: str = ""
    available: bool | None = None
    summary_status: str = ""
    copies: list[CopyInfo] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SourceResult:
    """Resultados y metadatos de una fuente concreta."""

    source: str
    label: str
    query: str
    total_found: int | None = None
    results: list[BookResult] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
