"""Tests P1.6: el Steward forense como subgrafo con un thread_id hasta la firma."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project3_forensic_steward import aprobacion, cache_vision, case_file, frames, grafo, vision  # noqa: E402


def _preparar_entorno(tmp_path, monkeypatch):
    fotos = []
    for i, color in enumerate([(20, 60, 200), (220, 120, 20)]):
        ruta = tmp_path / f"f{i}.png"
        Image.new("RGB", (64, 36), color).save(ruta)
        fotos.append(ruta)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake-video-para-hash")
    case_file.EXPEDIENTES = tmp_path / "expedientes"
    monkeypatch.setattr(cache_vision, "leer", lambda clave: None)
    monkeypatch.setattr(cache_vision, "guardar", lambda clave, obs: tmp_path / "cache.json")

    def _preparar(video_path, **kwargs):
        return frames.Analisis(
            video=Path(video_path),
            duracion=2.0,
            ventana=(0.0, 2.0),
            clave="caso_p3_test",
            finos=[
                frames.Fotograma(ruta=fotos[0], t=0.0, movimiento=0.1),
                frames.Fotograma(ruta=fotos[1], t=1.0, movimiento=0.5),
            ],
            gruesos=[frames.Fotograma(ruta=fotos[0], t=0.0)],
            notas=[],
        )

    monkeypatch.setattr(frames, "preparar", _preparar)
    observacion = vision.Observacion(
        datos=vision.ObservacionEstructurada(
            resumen="Coche azul y coche naranja convergen; hay indicios de incidente.",
            contacto=None,
            coches_implicados=["Coche azul", "Coche naranja"],
            maniobra="El coche azul cierra la trazada.",
            indicios=["Coche cruzado en la pista"],
        ),
        categoria=None,
        modelo="vision-fake",
        tokens_in=100,
        tokens_out=20,
        coste_usd=0.0001,
        intentos=1,
        finish_reason="stop",
        latencia_s=0.01,
        estructurado=True,
    )
    monkeypatch.setattr(vision, "analizar", lambda *args, **kwargs: observacion)
    return video


def test_subgrafo_p3_guarda_expediente_y_firma_con_el_mismo_thread_id(tmp_path, monkeypatch):
    video = _preparar_entorno(tmp_path, monkeypatch)
    checkpointer = aprobacion.make_checkpointer(str(tmp_path / "p3.sqlite"))
    graph = grafo.construir_grafo(checkpointer)

    pausado, pendiente = grafo.iniciar(
        str(video), "hilo-p3-1", graph=graph, sin_pdf=True, verificar=""
    )
    assert pendiente is not None
    assert pendiente["type"] == "revision_expediente"
    assert pendiente["clave"] == "caso_p3_test"
    assert "No concluyente" in pausado["expediente"]["sancion_propuesta"]
    carpeta = case_file.EXPEDIENTES / "caso_p3_test"
    assert (carpeta / "expediente.json").is_file()
    assert (carpeta / "expediente.md").is_file()
    assert (carpeta / "tira.png").is_file()

    # El estado publico dice que espera aprobacion y conserva el expediente.
    publico = grafo.estado_publico("hilo-p3-1", graph=graph)
    assert publico is not None
    assert publico["status"] == "pending_approval"
    assert publico["case_id"] == "caso_p3_test"
    assert publico["pending_approval"]["type"] == "revision_expediente"

    final = grafo.firmar(
        "hilo-p3-1",
        "edit",
        firmado_por="M. García",
        comentario="falta otra cámara",
        sancion_corregida="No procede sanción (incidente de carrera)",
        graph=graph,
    )
    firmado = final["expediente"]
    assert firmado["decision_humana"] == "edit"
    assert firmado["aprobado_por"] == "M. García"
    assert firmado["sancion_propuesta"] == "No procede sanción (incidente de carrera)"
    assert "sancion corregida por el humano" in firmado["que_cambio"]

    guardado = json.loads((carpeta / "expediente.json").read_text(encoding="utf-8"))
    assert guardado["decision_humana"] == "edit"
    md = (carpeta / "expediente.md").read_text(encoding="utf-8")
    assert "**Decisión:** edit" in md
    assert "Pendiente de revisión" not in md
    assert grafo.estado_publico("hilo-p3-1", graph=graph)["status"] == "done"  # type: ignore[index]


def test_dos_threads_p3_son_independientes(tmp_path, monkeypatch):
    video = _preparar_entorno(tmp_path, monkeypatch)
    checkpointer = aprobacion.make_checkpointer(str(tmp_path / "p3-dos.sqlite"))
    graph = grafo.construir_grafo(checkpointer)
    grafo.iniciar(str(video), "hilo-a", graph=graph, sin_pdf=True, verificar="")
    grafo.iniciar(str(video), "hilo-b", graph=graph, sin_pdf=True, verificar="")
    grafo.firmar("hilo-b", "approve", firmado_por="A. Serrano", graph=graph)
    assert grafo.estado_publico("hilo-b", graph=graph)["status"] == "done"  # type: ignore[index]
    assert grafo.estado_publico("hilo-a", graph=graph)["status"] == "pending_approval"  # type: ignore[index]


def test_api_pipeline_por_thread_id_hasta_firma(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from src.api_gateway import incidents
    from src.project2_race_engineer.api import app

    video = _preparar_entorno(tmp_path, monkeypatch)
    monkeypatch.setattr(aprobacion, "REVISIONES_DB", tmp_path / "api-p3.sqlite")
    monkeypatch.setattr(incidents, "ROOT", tmp_path)
    monkeypatch.setattr(incidents, "INCIDENTES_DIR", tmp_path / "data" / "incidentes")
    (tmp_path / "data" / "incidentes").mkdir(parents=True, exist_ok=True)
    video = tmp_path / "data" / "incidentes" / "clip.mp4"
    video.write_bytes(b"fake-video-para-hash")
    incidents._PIPELINE_RUNS.clear()  # noqa: SLF001

    cliente = TestClient(app)
    inicio = cliente.post(
        "/incidents/pipeline/run",
        json={"video": "data/incidentes/clip.mp4", "sin_pdf": True, "verificar": ""},
    )
    assert inicio.status_code == 202
    thread_id = inicio.json()["thread_id"]

    estado = None
    for _ in range(60):
        respuesta = cliente.get(f"/incidents/pipeline/{thread_id}")
        assert respuesta.status_code == 200
        estado = respuesta.json()
        if estado["status"] == "pending_approval":
            break
        time.sleep(0.05)
    assert estado is not None and estado["status"] == "pending_approval"
    assert estado["case_id"] == "caso_p3_test"
    assert estado["pending_approval"]["type"] == "revision_expediente"

    firma = cliente.post(
        f"/incidents/pipeline/{thread_id}/sign",
        json={
            "decision": "approve",
            "firmado_por": "Comisario Test",
            "comentario": "ok",
        },
    )
    assert firma.status_code == 200
    firmado = firma.json()
    assert firmado["status"] == "done"
    assert firmado["expediente"]["decision_humana"] == "approve"
    assert firmado["expediente"]["aprobado_por"] == "Comisario Test"
    # Volver a firmar el mismo thread_id no duplica la firma.
    repetida = cliente.post(
        f"/incidents/pipeline/{thread_id}/sign",
        json={"decision": "approve", "firmado_por": "Otro"},
    )
    assert repetida.status_code == 409
    # Los Expedientes que faltan no revientan con 500.
    assert cliente.get("/incidents/pipeline/no-existe").status_code == 404
