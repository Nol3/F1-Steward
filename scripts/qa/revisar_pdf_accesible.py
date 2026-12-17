"""Auditoría automática de accesibilidad básica de un PDF (capa de texto, metadatos, idioma).

No sustituye a una revisión PDF/UA completa: comprueba lo que se puede medir de forma
determinista con pypdf y declara como manuales la estructura de encabezados, el orden de
lectura y el texto alternativo de imágenes. Sirve para no afirmar «accesible» sin evidencia.

Uso:
    uv run python scripts/qa/revisar_pdf_accesible.py docs/demo/caso_sintetico/expediente_firmado.pdf
    uv run python scripts/qa/revisar_pdf_accesible.py <pdf> --json-out <ruta.json> --strict
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _bool(value: Any) -> bool:
    return bool(value) and str(value).lower() not in {"false", "0", "none"}


def revisar_pdf(ruta: Path) -> dict[str, Any]:
    from pypdf import PdfReader

    reader = PdfReader(str(ruta))
    root = reader.trailer.get("/Root") or {}
    metadata = dict(reader.metadata or {})
    viewer = root.get("/ViewerPreferences") or {}
    pages = []
    total_chars = 0
    empty_pages: list[int] = []
    images_total = 0
    for idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        chars = len(text.strip())
        total_chars += chars
        try:
            images = len(list(page.images))
        except Exception:  # noqa: BLE001 - un XObject raro no debe tumbar la auditoría
            images = 0
        images_total += images
        if chars == 0:
            empty_pages.append(idx)
        pages.append({"page": idx, "chars": chars, "images": images})

    struct_tree = root.get("/StructTreeRoot")
    mark_info = root.get("/MarkInfo") or {}
    marked = _bool(mark_info.get("/Marked")) and _bool(struct_tree)
    lang = str(root.get("/Lang") or "").strip()
    title = str(metadata.get("/Title") or "").strip()
    checks: list[dict[str, Any]] = [
        {
            "id": "capa_texto",
            "status": "pass" if total_chars > 0 and not empty_pages else ("warn" if total_chars > 0 else "fail"),
            "detail": f"{total_chars} caracteres extraíbles; páginas sin texto: {empty_pages or 'ninguna'}",
        },
        {
            "id": "metadatos_titulo_autor",
            "status": "pass" if title and metadata.get("/Author") else "warn",
            "detail": (
                f"Title={'sí' if title else 'no'}; "
                f"Author={'sí' if metadata.get('/Author') else 'no'}; "
                f"Subject={'sí' if metadata.get('/Subject') else 'no'}"
            ),
        },
        {
            "id": "idioma_documento",
            "status": "pass" if lang else "warn",
            "detail": f"/Lang={lang or 'ausente'}",
        },
        {
            "id": "titulo_en_ventana",
            "status": "pass" if _bool(viewer.get("/DisplayDocTitle")) else "warn",
            "detail": (
                "/ViewerPreferences /DisplayDocTitle="
                f"{'true' if _bool(viewer.get('/DisplayDocTitle')) else 'ausente'}"
            ),
        },
        {
            "id": "etiquetas_estructura",
            "status": "pass" if marked else "warn",
            "detail": (
                "PDF etiquetado (StructTreeRoot + MarkInfo/Marked)"
                if marked
                else "sin etiquetas de estructura (no es PDF/UA ni un PDF etiquetado)"
            ),
        },
        {
            "id": "imagenes",
            "status": "manual",
            "detail": (
                f"{images_total} imágenes; revisar texto alternativo/rol y orden de lectura "
                "(pypdf no lo resuelve)"
            ),
        },
        {
            "id": "encabezados_y_tablas",
            "status": "manual",
            "detail": "la jerarquía visual y el orden de lectura deben revisarse en un lector o con etiquetado real",
        },
    ]
    hard_fail = any(c["status"] == "fail" for c in checks)
    return {
        "file": str(ruta).replace("\\", "/"),
        "pages": len(reader.pages),
        "encrypted": bool(reader.is_encrypted),
        "total_chars": total_chars,
        "images_total": images_total,
        "page_stats": pages,
        "metadata": {
            k: str(v)
            for k, v in metadata.items()
            if k in {"/Title", "/Author", "/Subject", "/Creator", "/Producer"}
        },
        "lang": lang,
        "tagged": marked,
        "checks": checks,
        "hard_fail": hard_fail,
        "summary": (
            "Capa de texto y metadatos básicos presentes; faltan etiquetas de estructura y revisión manual."
            if not hard_fail and not marked
            else ("PDF etiquetado y con texto" if marked else "sin capa de texto utilizable")
        ),
        "note": (
            "Auditoría automática parcial: no certifica PDF/UA. El markdown/HTML del expediente "
            "sigue siendo la versión de lectura accesible recomendada."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--strict", action="store_true", help="falla si alguna comprobación automática es fail")
    args = parser.parse_args()
    if not args.pdf.is_file():
        print(f"No existe el PDF: {args.pdf}", file=sys.stderr)
        return 2
    try:
        report = revisar_pdf(args.pdf)
    except Exception as exc:  # noqa: BLE001 - informe claro para un PDF corrupto
        print(f"No se pudo leer el PDF: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.strict and report["hard_fail"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
