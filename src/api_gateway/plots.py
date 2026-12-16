"""Sirve los PNG de telemetria por nombre, sin exponer rutas del sistema de ficheros.

Las herramientas devuelven `plot_path` como ruta relativa del repo (p. ej.
`data/outputs/telemetry/compare_2024_Monza_R_VER_vs_NOR.png`). El cliente toma el nombre base y pide
`GET /plots/<nombre>.png`; aqui se valida el nombre y que el fichero resuelto siga dentro de
`PLOTS_DIR`, que es lo que impide `../` y enlaces fuera del directorio.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.project2_race_engineer.config import PLOTS_DIR

router = APIRouter(tags=["plots"])

_PLOT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.png$")


@router.get("/plots/{plot_id}")
def get_plot(plot_id: str) -> FileResponse:
    if not _PLOT_NAME_RE.fullmatch(plot_id) or ".." in plot_id:
        raise HTTPException(status_code=400, detail="Nombre de grafico invalido")

    base = PLOTS_DIR.resolve()
    candidate = (base / plot_id).resolve()
    if candidate.parent != base:
        raise HTTPException(status_code=400, detail="Nombre de grafico invalido")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="Grafico no encontrado")

    return FileResponse(
        candidate,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=300"},
    )
