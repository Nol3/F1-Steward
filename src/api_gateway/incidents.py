"""Endpoints del Steward forense (P3): casos, expediente, firma HITL, PDF/tira y jobs SSE.

La orquestacion de P3 sigue siendo el pipeline existente (`analizar_incidente.py`). Aqui solo se
expone por HTTP: listar expedientes ya generados, firmar con el mismo grafo `aprobacion.py`, y
lanzar un analisis en segundo plano con progreso SSE para que la UI no bloquee una peticion 2 min.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.api_gateway.settings import GatewaySettings
from src.project2_race_engineer.config import ROOT
from src.project3_forensic_steward import grafo as grafo_forense
from src.project3_forensic_steward.case_file import render_firma

logger = logging.getLogger(__name__)

router = APIRouter(tags=["incidents"])

EXPEDIENTES_DIR = ROOT / "data" / "outputs" / "expedientes"
INCIDENTES_DIR = ROOT / "data" / "incidentes"
_CASE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

_JOBS: dict[str, _Job] = {}
_JOBS_LOCK = threading.Lock()


# --------------------------------------------------------------------------- #
# Modelos
# --------------------------------------------------------------------------- #

class CaseSummary(BaseModel):
    id: str
    video: str
    categoria: str | None = None
    sancion_propuesta: str | None = None
    decision_humana: str | None = None
    aprobado_por: str | None = None
    firmado: bool = False
    firmado_en: str | None = None
    generado: str | None = None
    has_pdf: bool = False
    has_strip: bool = False


class CaseDetail(BaseModel):
    id: str
    expediente: dict[str, Any]


class SignRequest(BaseModel):
    decision: Literal["approve", "reject", "edit"]
    firmado_por: str = Field(min_length=1, max_length=120)
    comentario: str | None = Field(default=None, max_length=2000)
    sancion_corregida: str | None = Field(default=None, max_length=500)


class AnalyzeRequest(BaseModel):
    video: str = Field(min_length=1, max_length=500, description="Ruta relativa al repo dentro de data/incidentes/")
    vuelta: int | None = Field(default=None, ge=1, le=200)
    gp: str | None = Field(default=None, max_length=80)
    year: int | None = Field(default=None, ge=2018, le=2100)


class AnalyzeAccepted(BaseModel):
    job_id: str
    status: str


class PipelineRequest(BaseModel):
    video: str = Field(min_length=1, max_length=500, description="Ruta relativa al repo dentro de data/incidentes/")
    finos: int = Field(default=4, ge=1, le=12)
    gruesos: int = Field(default=24, ge=1, le=60)
    t_esperado: float | None = Field(default=None, ge=0)
    modelo: str | None = Field(default=None, max_length=120)
    pregunta: str | None = Field(default=None, max_length=2000)
    respaldo: str = Field(default="", max_length=120)
    max_usd: float = Field(default=0.05, ge=0, le=1)
    forzar: bool = False
    verificar: str = Field(default="mismo", max_length=120)
    vuelta: int | None = Field(default=None, ge=1, le=200)
    gp: str = Field(default="Azerbaiyan", max_length=80)
    year: int = Field(default=2026, ge=2018, le=2100)
    sesion_carrera: str = Field(default="R", max_length=8)
    reglamento: bool = False
    sin_pdf: bool = False


class PipelineStarted(BaseModel):
    thread_id: str
    status: str


class PipelineStatus(BaseModel):
    thread_id: str
    status: str
    case_id: str | None = None
    pending_approval: dict | None = None
    expediente: dict | None = None
    error: str | None = None


class JobPublic(BaseModel):
    id: str
    status: str
    lines: list[str] = []
    case_id: str | None = None
    error: str | None = None


# --------------------------------------------------------------------------- #
# Expedientes
# --------------------------------------------------------------------------- #

def _safe_case_dir(case_id: str) -> Path:
    if not _CASE_ID_RE.fullmatch(case_id):
        raise HTTPException(status_code=400, detail="Identificador de expediente invalido")
    base = EXPEDIENTES_DIR.resolve()
    carpeta = (base / case_id).resolve()
    if carpeta.parent != base:
        raise HTTPException(status_code=400, detail="Identificador de expediente invalido")
    return carpeta


def _load_expediente(case_id: str) -> tuple[Path, dict[str, Any]]:
    carpeta = _safe_case_dir(case_id)
    ruta = carpeta / "expediente.json"
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="Expediente no encontrado")
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=404, detail="Expediente no legible") from exc
    if not isinstance(datos, dict):
        raise HTTPException(status_code=404, detail="Expediente no legible")
    return carpeta, datos


def _summary_from(case_id: str, datos: dict[str, Any], carpeta: Path | None = None) -> CaseSummary:
    if carpeta is None:
        try:
            carpeta = _safe_case_dir(case_id)
        except HTTPException:
            carpeta = EXPEDIENTES_DIR / case_id
    decision = datos.get("decision_humana")
    return CaseSummary(
        id=case_id,
        video=Path(str(datos.get("video") or "").replace("\\", "/")).name,
        categoria=datos.get("categoria"),
        sancion_propuesta=datos.get("sancion_propuesta"),
        decision_humana=decision,
        aprobado_por=datos.get("aprobado_por"),
        firmado=bool(decision),
        firmado_en=datos.get("firmado_en"),
        generado=datos.get("generado"),
        has_pdf=(carpeta / "expediente.pdf").is_file(),
        has_strip=(carpeta / "tira.png").is_file(),
    )


@router.get("/incidents/cases", response_model=list[CaseSummary])
def list_cases() -> list[CaseSummary]:
    if not EXPEDIENTES_DIR.is_dir():
        return []
    casos: list[CaseSummary] = []
    for carpeta in sorted(EXPEDIENTES_DIR.iterdir()):
        if not carpeta.is_dir() or not _CASE_ID_RE.fullmatch(carpeta.name):
            continue
        ruta = carpeta / "expediente.json"
        if not ruta.is_file():
            continue
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(datos, dict):
            casos.append(_summary_from(carpeta.name, datos, carpeta))
    return casos


@router.get("/incidents/{case_id}", response_model=CaseDetail)
def get_case(case_id: str) -> CaseDetail:
    _, datos = _load_expediente(case_id)
    return CaseDetail(id=case_id, expediente=datos)


@router.get("/incidents/{case_id}/pdf")
def get_case_pdf(case_id: str) -> FileResponse:
    carpeta, _ = _load_expediente(case_id)
    ruta = carpeta / "expediente.pdf"
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="PDF no encontrado")
    return FileResponse(ruta, media_type="application/pdf", filename=f"expediente_{case_id}.pdf")


@router.get("/incidents/{case_id}/strip")
def get_case_strip(case_id: str) -> FileResponse:
    carpeta, _ = _load_expediente(case_id)
    ruta = carpeta / "tira.png"
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="Tira de fotogramas no encontrada")
    return FileResponse(ruta, media_type="image/png")


def _regenerar_markdown_firma(ruta_md: Path, expediente: dict[str, Any]) -> None:
    """Reemplaza la seccion Firma humana del markdown por la version firmada."""
    if not ruta_md.exists():
        return
    md = ruta_md.read_text(encoding="utf-8")
    cabecera = re.search(r"^## \d+\. Firma humana.*$", md, re.MULTILINE)
    if not cabecera:
        return
    siguiente = md[cabecera.end():].find("\n## ")
    fin = cabecera.end() + siguiente if siguiente != -1 else len(md)
    bloque_nuevo = "\n".join(render_firma(expediente))
    ruta_md.write_text(
        md[: cabecera.start()] + cabecera.group(0) + "\n" + bloque_nuevo + md[fin:],
        encoding="utf-8",
    )


@router.post("/incidents/{case_id}/sign", response_model=CaseDetail)
def sign_case(case_id: str, payload: SignRequest) -> CaseDetail:
    """Firma un expediente reutilizando el grafo HITL de `aprobacion.py` (interrupt/resume)."""
    carpeta, datos = _load_expediente(case_id)
    firmado_por = payload.firmado_por.strip()
    if not firmado_por:
        raise HTTPException(status_code=422, detail="firmado_por no puede estar vacio")
    sancion = (payload.sancion_corregida or "").strip() or None
    if payload.decision == "edit" and not sancion:
        raise HTTPException(status_code=422, detail="edit requiere sancion_corregida")

    from src.project3_forensic_steward.aprobacion import construir_grafo, firmar, iniciar, make_checkpointer

    grafo = construir_grafo(make_checkpointer())
    # Un thread por firma: el expediente se puede volver a revisar sin chocar con una firma previa.
    thread_id = f"{case_id}-{uuid.uuid4().hex[:8]}"
    _, pendiente = iniciar(datos, thread_id, graph=grafo)
    if pendiente is None:
        raise HTTPException(status_code=409, detail="El expediente no entro en revision")
    firmado = firmar(
        thread_id,
        payload.decision,
        firmado_por=firmado_por,
        comentario=payload.comentario,
        sancion_corregida=sancion,
        graph=grafo,
    )
    ruta_json = carpeta / "expediente.json"
    ruta_json.write_text(json.dumps(firmado, indent=2, ensure_ascii=False), encoding="utf-8")
    _regenerar_markdown_firma(carpeta / "expediente.md", firmado)
    return CaseDetail(id=case_id, expediente=firmado)


# --------------------------------------------------------------------------- #
# Jobs de analisis (en memoria del proceso) + SSE
# --------------------------------------------------------------------------- #

@dataclass
class _Job:
    id: str
    status: str = "queued"
    lines: list[str] = field(default_factory=list)
    case_id: str | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)


def _public_job(job: _Job) -> JobPublic:
    return JobPublic(
        id=job.id,
        status=job.status,
        lines=list(job.lines[-200:]),
        case_id=job.case_id,
        error=job.error,
    )


def _update_job(job_id: str, **fields: Any) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is not None:
            for key, value in fields.items():
                setattr(job, key, value)


def _append_line(job_id: str, line: str) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is not None:
            job.lines.append(line)
            if len(job.lines) > 500:
                del job.lines[:-500]


def _execute_analysis_job(job_id: str, video_rel: str, vuelta: int | None, gp: str | None,
                          year: int | None) -> None:
    """Lanza `analizar_incidente.py` como subproceso y copia su salida al job."""
    _update_job(job_id, status="running")
    inicio = time.time()
    cmd = [sys.executable, str(ROOT / "scripts" / "analizar_incidente.py"), str(ROOT / video_rel)]
    if vuelta is not None:
        cmd += ["--vuelta", str(vuelta)]
    if gp:
        cmd += ["--gp", gp]
    if year is not None:
        cmd += ["--year", str(year)]
    presupuesto = GatewaySettings.from_env().request_budget_usd
    if presupuesto > 0:
        cmd += ["--max-usd", str(presupuesto)]
    try:
        proceso = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as exc:
        _append_line(job_id, f"no se pudo lanzar el analisis: {exc}")
        _update_job(job_id, status="error", error="No se pudo lanzar el analisis")
        return

    assert proceso.stdout is not None
    for linea in proceso.stdout:
        _append_line(job_id, linea.rstrip())
    codigo = proceso.wait()
    if codigo != 0:
        _append_line(job_id, f"el analisis termino con codigo {codigo}")
        _update_job(job_id, status="error", error="El analisis fallo")
        return

    case_id = _newest_case_since(inicio)
    _update_job(job_id, status="done", case_id=case_id)


def _newest_case_since(inicio: float) -> str | None:
    if not EXPEDIENTES_DIR.is_dir():
        return None
    candidatos: list[tuple[float, str]] = []
    for carpeta in EXPEDIENTES_DIR.iterdir():
        ruta = carpeta / "expediente.json"
        if not carpeta.is_dir() or not ruta.is_file():
            continue
        try:
            mtime = ruta.stat().st_mtime
        except OSError:
            continue
        if mtime >= inicio - 1.0:
            candidatos.append((mtime, carpeta.name))
    if not candidatos:
        return None
    return max(candidatos)[1]


def _validar_video_incidente(video: str) -> Path:
    raw = Path(video)
    if raw.is_absolute():
        raise HTTPException(status_code=400, detail="video debe ser una ruta relativa al repo")
    base = INCIDENTES_DIR.resolve()
    candidato = (ROOT / raw).resolve()
    try:
        candidato.relative_to(base)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="video debe estar dentro de data/incidentes/") from exc
    if candidato.suffix.lower() not in _VIDEO_SUFFIXES:
        raise HTTPException(status_code=400, detail="Formato de video no soportado")
    if not candidato.is_file():
        raise HTTPException(status_code=404, detail="Video no encontrado")
    return candidato


@router.post("/incidents/analyze", response_model=AnalyzeAccepted, status_code=202)
def analyze_incident(payload: AnalyzeRequest) -> AnalyzeAccepted:
    candidato = _validar_video_incidente(payload.video)

    job_id = uuid.uuid4().hex[:12]
    with _JOBS_LOCK:
        if len(_JOBS) >= 50:
            for viejo in sorted(_JOBS.values(), key=lambda j: j.created)[:-40]:
                _JOBS.pop(viejo.id, None)
        _JOBS[job_id] = _Job(id=job_id)
    video_rel = candidato.relative_to(ROOT.resolve()).as_posix()
    hilo = threading.Thread(
        target=_execute_analysis_job,
        args=(job_id, video_rel, payload.vuelta, payload.gp, payload.year),
        daemon=True,
        name=f"analysis-{job_id}",
    )
    hilo.start()
    return AnalyzeAccepted(job_id=job_id, status="queued")


@router.get("/incidents/jobs/{job_id}", response_model=JobPublic)
def get_job(job_id: str) -> JobPublic:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job no encontrado")
        return _public_job(job)


@router.get("/incidents/jobs/{job_id}/stream")
async def stream_job(job_id: str, request: Request) -> StreamingResponse:
    with _JOBS_LOCK:
        if job_id not in _JOBS:
            raise HTTPException(status_code=404, detail="Job no encontrado")

    async def eventos():
        enviadas = 0
        while True:
            if await request.is_disconnected():
                break
            with _JOBS_LOCK:
                job = _JOBS.get(job_id)
                if job is None:
                    break
                lineas = list(job.lines)
                estado, case_id, error = job.status, job.case_id, job.error
            while enviadas < len(lineas):
                payload = json.dumps({"line": lineas[enviadas]}, ensure_ascii=False)
                yield f"event: log\ndata: {payload}\n\n"
                enviadas += 1
            if estado in ("done", "error"):
                payload = json.dumps({"status": estado, "case_id": case_id, "error": error}, ensure_ascii=False)
                yield f"event: {estado}\ndata: {payload}\n\n"
                break
            yield ": keepalive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --------------------------------------------------------------------------- #
# P1.6 - Pipeline forense como subgrafo con un unico thread_id hasta la firma
# --------------------------------------------------------------------------- #

_PIPELINE_RUNS: dict[str, dict[str, Any]] = {}
_PIPELINE_LOCK = threading.Lock()


def _actualizar_run(thread_id: str, **campos: Any) -> None:
    with _PIPELINE_LOCK:
        if thread_id in _PIPELINE_RUNS:
            _PIPELINE_RUNS[thread_id].update(campos)


def _ejecutar_pipeline_forense(thread_id: str, opciones: dict[str, Any]) -> None:
    """Corre el subgrafo P3 en segundo plano; se detiene solo en el `interrupt()` de la firma."""
    _actualizar_run(thread_id, status="running")
    try:
        grafo = grafo_forense.construir_grafo()
        pausado, pendiente = grafo_forense.iniciar(
            str(opciones["video"]),
            thread_id,
            graph=grafo,
            finos=int(opciones.get("finos", 4)),
            gruesos=int(opciones.get("gruesos", 24)),
            t_esperado=opciones.get("t_esperado"),
            modelo=opciones.get("modelo"),
            pregunta=opciones.get("pregunta"),
            respaldo=str(opciones.get("respaldo", "")),
            max_usd=float(opciones.get("max_usd", 0.05)),
            forzar=bool(opciones.get("forzar", False)),
            verificar=str(opciones.get("verificar", "mismo")),
            vuelta=opciones.get("vuelta"),
            gp=str(opciones.get("gp", "Azerbaiyan")),
            year=int(opciones.get("year", 2026)),
            sesion_carrera=str(opciones.get("sesion_carrera", "R")),
            consultar_reglamento=bool(opciones.get("reglamento", False)),
            sin_pdf=bool(opciones.get("sin_pdf", False)),
        )
        expediente = pausado.get("expediente") or {}
        case_id = pausado.get("case_id") or expediente.get("clave")
        _actualizar_run(
            thread_id,
            status="pending_approval" if pendiente is not None else "done",
            case_id=case_id,
        )
    except Exception as exc:  # noqa: BLE001 - la API no debe filtrar la excepcion
        logger.exception("Fallo el pipeline forense (thread_id=%s): %s", thread_id, type(exc).__name__)
        _actualizar_run(thread_id, status="error", error="No se pudo analizar el video")


@router.post("/incidents/pipeline/run", response_model=PipelineStarted, status_code=202)
def start_pipeline(payload: PipelineRequest) -> PipelineStarted:
    candidato = _validar_video_incidente(payload.video)
    thread_id = uuid.uuid4().hex
    with _PIPELINE_LOCK:
        if len(_PIPELINE_RUNS) >= 50:
            for viejo in list(_PIPELINE_RUNS):
                if _PIPELINE_RUNS[viejo].get("status") in ("done", "error") and len(_PIPELINE_RUNS) > 40:
                    _PIPELINE_RUNS.pop(viejo, None)
        _PIPELINE_RUNS[thread_id] = {"status": "queued", "case_id": None, "error": None}
    opciones = payload.model_dump()
    opciones["video"] = str(candidato)
    hilo = threading.Thread(
        target=_ejecutar_pipeline_forense,
        args=(thread_id, opciones),
        daemon=True,
        name=f"forensic-{thread_id}",
    )
    hilo.start()
    return PipelineStarted(thread_id=thread_id, status="queued")


@router.get("/incidents/pipeline/{thread_id}", response_model=PipelineStatus)
def get_pipeline_status(thread_id: str) -> PipelineStatus:
    with _PIPELINE_LOCK:
        run_raw = _PIPELINE_RUNS.get(thread_id)
        run = dict(run_raw) if run_raw is not None else None
    if run is not None and run.get("status") in ("queued", "running"):
        return PipelineStatus(
            thread_id=thread_id,
            status=str(run["status"]),
            case_id=run.get("case_id"),
            error=run.get("error"),
        )
    datos = grafo_forense.estado_publico(thread_id)
    if datos is None:
        if run is not None:
            return PipelineStatus(
                thread_id=thread_id,
                status=str(run.get("status") or "error"),
                case_id=run.get("case_id"),
                error=run.get("error"),
            )
        raise HTTPException(status_code=404, detail="Ejecucion no encontrada")
    estado_final = "error" if run and run.get("status") == "error" else datos["status"]
    return PipelineStatus(
        thread_id=thread_id,
        status=estado_final,
        case_id=datos.get("case_id") or (run or {}).get("case_id"),
        pending_approval=datos.get("pending_approval"),
        expediente=datos.get("expediente"),
        error=(run or {}).get("error"),
    )


@router.post("/incidents/pipeline/{thread_id}/sign", response_model=PipelineStatus)
def sign_pipeline(thread_id: str, payload: SignRequest) -> PipelineStatus:
    firmado_por = payload.firmado_por.strip()
    if not firmado_por:
        raise HTTPException(status_code=422, detail="firmado_por no puede estar vacio")
    sancion = (payload.sancion_corregida or "").strip() or None
    if payload.decision == "edit" and not sancion:
        raise HTTPException(status_code=422, detail="edit requiere sancion_corregida")
    grafo = grafo_forense.construir_grafo()
    previo = grafo_forense.estado(thread_id, graph=grafo)
    if previo is None:
        raise HTTPException(status_code=404, detail="Ejecucion no encontrada")
    if previo.get("decision"):
        raise HTTPException(status_code=409, detail="El expediente ya fue firmado")
    if previo.get("pendiente") is None:
        raise HTTPException(status_code=409, detail="No hay firma pendiente en este thread_id")
    final = grafo_forense.firmar(
        thread_id,
        payload.decision,
        firmado_por=firmado_por,
        comentario=payload.comentario,
        sancion_corregida=sancion,
        graph=grafo,
    )
    expediente = final.get("expediente") or {}
    case_id = final.get("case_id") or expediente.get("clave")
    _actualizar_run(thread_id, status="done", case_id=case_id, error=None)
    return PipelineStatus(
        thread_id=thread_id,
        status="done",
        case_id=case_id,
        expediente=expediente,
    )
