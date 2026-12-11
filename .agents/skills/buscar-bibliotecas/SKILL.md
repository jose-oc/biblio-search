---
name: buscar-bibliotecas
description: >-
  Consulta la disponibilidad de libros en eBiblio Andalucía y en la biblioteca
  municipal Emilio Prados de Málaga (AbsysNet OPAC). Úsala cuando el usuario
  pregunte si un libro, autor o ISBN está disponible en eBiblio o en su biblioteca
  del barrio, o quiera comprobar una lista de lecturas.
---

# Buscar libros en eBiblio Andalucía y BPM Emilio Prados

Esta skill permite consultar en paralelo el catálogo de **eBiblio Andalucía** y
el de la **Biblioteca Pública Municipal Emilio Prados (Málaga)** usando el CLI
local `biblio` (solo lectura, sin credenciales ni reservas).

## Cuándo usarla

- El usuario pregunta si un libro, autor o ISBN está en eBiblio o en Emilio Prados.
- El usuario quiere comprobar disponibilidad para una lista de varios libros.
- El usuario pide buscar también en otras bibliotecas de Málaga si no está en Emilio Prados.

## Comando principal

Ejecuta el script con `--json` para obtener resultados estructurados:

```bash
/Users/jose/.gemini/antigravity/scratch/biblio-search/biblio "<título, autor o ISBN>" --json -n 5
```

### Flags útiles

- `--source all|ebiblio|prados`: limitar a una sola biblioteca (por defecto `all`).
- `--scope prados|malaga|provincial|andalucia`: ampliar el ámbito en AbsysNet si en Emilio Prados (`prados`) no hay resultados.
- `--only-available`: filtrar solo los disponibles ahora mismo.
- `-n <N>`: número máximo de resultados por fuente (por defecto `5`).

## Cómo presentar la respuesta

1. Resume de forma clara y breve lo encontrado en **eBiblio Andalucía** y en **BPM Emilio Prados**.
2. Para cada coincidencia relevante indica: título, autor, disponibilidad (`Disponible` / `Prestado`), formato (EPUB/AUDIO en eBiblio) y enlace directo a la ficha para que el usuario pueda reservar o cogerlo prestado manualmente.
3. Si un libro no aparece en Emilio Prados y tiene sentido para el usuario, ofrece (o ejecuta) una búsqueda ampliada con `--scope malaga`.
4. Si el usuario da una lista de varios libros, consulta cada uno (en paralelo si son pocos, con moderación) y devuelve una tabla resumen.
