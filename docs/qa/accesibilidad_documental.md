# Accesibilidad documental del expediente PDF

Fecha: **2026-12-17**. Script: `scripts/qa/revisar_pdf_accesible.py`. Resultado:
`RAG_F1/logs/2026-12-17_pdf_accesibilidad.json`.

## Qué se ha auditado

`docs/demo/caso_sintetico/expediente_firmado.pdf` (3 páginas, 4416 caracteres extraíbles, 1 imagen:
la tira de fotogramas). La auditoría es automática con `pypdf` y **no certifica PDF/UA**; separa lo
que se puede comprobar de lo que exige revisión humana o una herramienta de etiquetado.

## Resultados

| Comprobación | Estado | Detalle |
|---|---|---|
| Capa de texto | ✅ pass | 4416 caracteres extraíbles; ninguna página sin texto (1704 / 1836 / 876) |
| Metadatos título/autor/asunto | ✅ pass | `Title=Expediente e2898f97cb87c6ad`, autor y asunto presentes |
| Idioma del documento | ✅ pass | `/Lang=es` tras regenerar con el generador actualizado |
| Título en la ventana | ✅ pass | `/ViewerPreferences /DisplayDocTitle=true` |
| Estructura etiquetada | ⚠️ warn | **sin** `StructTreeRoot`/`MarkInfo`: no es un PDF etiquetado ni PDF/UA |
| Imágenes | 🔍 manual | 1 imagen (tira de fotogramas); el texto alternativo visual está como pie, pero el PDF no lleva `/Alt` por imagen |
| Encabezados y orden de lectura | 🔍 manual | la jerarquía es visual (estilos de ReportLab); hay que revisar en lector o con etiquetado real |

**Cambio aplicado en el generador** (`src/project3_forensic_steward/informe_pdf.py`):
`SimpleDocTemplate(..., lang="es", displayDocTitle=True)`. El PDF firmado del caso sintético se
regeneró con ese cambio y ahora pasa idioma y título en ventana; los tests de `test_informe_pdf.py`
siguen en verde.

## Qué sigue faltando (declarado, no oculto)

1. **PDF etiquetado (PDF/UA)**: ReportLab en esta configuración no genera árbol de estructura ni
   roles de encabezado/tabla. Se necesitaría una pipeline de tagged PDF (por ejemplo etiquetado
   posterior con herramienta dedicada) o generar el expediente como HTML accesible + PDF de
   impresión. No se afirma que el PDF sea accesible para lectores de pantalla.
2. **Texto alternativo por imagen**: el pie de la tira describe los fotogramas, pero no está asociado
   como `/Alt` a la imagen; un lector de pantalla no lo anunciará necesariamente como alternativa.
3. **Idioma mixto**: el documento está en español con identificadores/categorías en inglés; el
   `/Lang=es` global es una mejora, pero no marca los cambios de idioma inline.
4. **Tablas y encabezados**: la estructura visual no tiene semántica de tabla; el orden de lectura
   lo decide el orden de dibujo de ReportLab.

## Recomendaciones

- Mantener **`expediente.md` y el HTML/JSON como versión de lectura accesible** junto al PDF; el PDF
  es la copia firmada de archivo.
- Si el PDF debe ser PDF/UA: añadir una etapa de etiquetado y pruebas con un verificador
  (PAC/veraPDF) antes de afirmar conformidad; no basta con `lang` y metadatos.
- Para nuevas piezas: incluir `/Alt` en imágenes, encabezados reales y `Scope` en tablas.
- Repetir `revisar_pdf_accesible.py --strict` en cada cambio del generador; el script solo falla con
  `--strict` si falta capa de texto (hoy no), los warnings quedan visibles en el JSON.

## Reproducir

```bash
uv run python scripts/qa/revisar_pdf_accesible.py \
  docs/demo/caso_sintetico/expediente_firmado.pdf --json-out data/outputs/pdf_accesibilidad.json
```
