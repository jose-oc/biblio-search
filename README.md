# biblio-search

Herramienta CLI (y skill para agentes) para consultar rápidamente la disponibilidad de libros en:

1. **eBiblio Andalucía** (`andalucia.ebiblio.es`) — ebooks, audiolibros y revistas digitales.
2. **BPM Emilio Prados (Málaga)** en el OPAC AbsysNet de la Red de Bibliotecas Públicas de Andalucía (con opción de ampliar al resto de Málaga o Andalucía).

Solo consulta catálogos públicos (no guarda credenciales ni realiza reservas).

## Requisitos

- **Python 3.10+** (usa únicamente la librería estándar de Python; cero dependencias externas).

## Uso rápido

```bash
# Buscar en ambas bibliotecas a la vez
./biblio "El nombre del viento"

# Solo libros disponibles ahora mismo
./biblio "Quijote" --only-available

# Solo en una fuente
./biblio "Dune" --source ebiblio
./biblio "Quijote" --source prados

# Si no está en Emilio Prados, ampliar a la red municipal de Málaga o a la Provincial
./biblio "Dune" --source prados --scope malaga
./biblio "Dune" --source prados --scope provincial

# Ver el desglose de ejemplares (incluyendo signatura de estantería)
./biblio "Quijote" --source prados --copies

# Salida en JSON estructurado (para agentes o scripts)
./biblio "Dune" --json
```

### Instalar como comando global en tu terminal (opcional)

```bash
mkdir -p ~/.local/bin
ln -sf "$(pwd)/biblio" ~/.local/bin/biblio
```

(Asegúrate de tener `~/.local/bin` en tu `PATH`.)

## Estructura del proyecto

```text
biblio-search/
├── biblio                              # Punto de entrada ejecutable
├── src/biblio_search/
│   ├── models.py                       # Modelos normalizados (BookResult, CopyInfo, SourceResult)
│   ├── ebiblio.py                      # Conector HTTP + parser para eBiblio Andalucía
│   ├── absys.py                        # Conector HTTP + parser para AbsysNet OPAC
│   └── cli.py                          # CLI unificado con consultas en paralelo y salida JSON/texto
├── tests/
│   └── test_parsers.py                 # Tests unitarios (unittest)
└── .agents/skills/buscar-bibliotecas/
    └── SKILL.md                        # Skill para agentes (Antigravity, etc.)
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```
