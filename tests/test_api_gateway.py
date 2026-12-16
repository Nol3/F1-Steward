"""Tests del gateway HTTP (P0.3): CORS, auth, rate limit, request-id, plots, reglamentos y P3.

Sin red y sin claves: los endpoints que llaman al LLM se prueban con un steward falso o con
validacion de contrato; el firmado HITL usa SQLite temporal y el grafo real de `aprobacion.py`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest.importorskip("fastapi", reason="el grupo `agent` no esta instalado")

from fastapi.testclient import TestClient  # noqa: E402

from src.api_gateway import incidents, plots, regulations  # noqa: E402
from src.api_gateway.middleware import RateLimitMiddleware  # noqa: E402
from src.project1_virtual_steward.hybrid_retriever import RetrievedChunk  # noqa: E402
from src.project1_virtual_steward.observability import TraceInfo  # noqa: E402
from src.project1_virtual_steward.rag_chain import Answer  # noqa: E402
from src.project2_race_engineer.api import app  # noqa: E402


@pytest.fixture(autouse=True)
def _entorno_limpio(monkeypatch):
    monkeypatch.delenv("F1_API_KEY", raising=False)
    monkeypatch.delenv("F1_RATE_LIMIT_PER_MINUTE", raising=False)
    RateLimitMiddleware.reset()
    yield
    RateLimitMiddleware.reset()


# --------------------------------------------------------------------------- #
# Middlewares
# --------------------------------------------------------------------------- #

def test_request_id_acepta_uno_valido_y_lo_devuelve():
    respuesta = TestClient(app).get("/health", headers={"X-Request-ID": "req-abc_123"})
    assert respuesta.status_code == 200
    assert respuesta.headers["X-Request-ID"] == "req-abc_123"


def test_request_id_invalido_se_sustituye_por_uno_generado():
    respuesta = TestClient(app).get("/health", headers={"X-Request-ID": "no vale con espacios"})
    assert respuesta.status_code == 200
    assert respuesta.headers["X-Request-ID"] != "no vale con espacios"
    assert len(respuesta.headers["X-Request-ID"]) == 12


def test_cors_permite_el_origen_del_workbench_en_preflight():
    respuesta = TestClient(app).options(
        "/chat",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-api-key",
        },
    )
    assert respuesta.status_code == 200
    assert respuesta.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_no_refleja_un_origen_desconocido():
    respuesta = TestClient(app).options(
        "/chat",
        headers={
            "Origin": "https://origen-malicioso.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert respuesta.headers.get("access-control-allow-origin") is None


def test_api_key_obligatoria_si_esta_configurada(monkeypatch):
    monkeypatch.setenv("F1_API_KEY", "clave-de-prueba")
    cliente = TestClient(app)

    # /health y /docs son publicas para healthchecks y documentacion.
    assert cliente.get("/health").status_code == 200
    assert cliente.get("/openapi.json").status_code == 200

    sin_clave = cliente.get("/plots/no-existe.png")
    assert sin_clave.status_code == 401
    assert "request_id" in sin_clave.json()
    assert sin_clave.headers["WWW-Authenticate"] == "Bearer"

    mala = cliente.get("/plots/no-existe.png", headers={"X-API-Key": "otra"})
    assert mala.status_code == 401

    buenas = {
        "X-API-Key": "clave-de-prueba",
        "Authorization": "Bearer clave-de-prueba",
    }
    for cabecera in buenas:
        assert cliente.get("/plots/no-existe.png", headers={cabecera: buenas[cabecera]}).status_code == 404


def test_rate_limit_devuelve_429_con_retry_after(monkeypatch):
    monkeypatch.setenv("F1_RATE_LIMIT_PER_MINUTE", "2")
    cliente = TestClient(app)
    assert cliente.get("/plots/no-existe.png").status_code == 404
    assert cliente.get("/plots/no-existe.png").status_code == 404
    tercera = cliente.get("/plots/no-existe.png")
    assert tercera.status_code == 429
    assert int(tercera.headers["Retry-After"]) >= 1
    assert "request_id" in tercera.json()
    assert "X-RateLimit-Limit" not in tercera.headers


def test_rate_limit_escribre_cabeceras_en_respuestas_normales(monkeypatch):
    monkeypatch.setenv("F1_RATE_LIMIT_PER_MINUTE", "5")
    respuesta = TestClient(app).get("/plots/no-existe.png")
    assert respuesta.status_code == 404
    assert respuesta.headers["X-RateLimit-Limit"] == "5"
    assert respuesta.headers["X-RateLimit-Remaining"] == "4"


# --------------------------------------------------------------------------- #
# Plots
# --------------------------------------------------------------------------- #

def test_plot_sirve_solo_png_dentro_del_directorio(tmp_path, monkeypatch):
    monkeypatch.setattr(plots, "PLOTS_DIR", tmp_path)
    (tmp_path / "compare_2024_Monza_R_VER_vs_NOR.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    fuera = tmp_path.parent / "secreto.png"
    fuera.write_bytes(b"no")

    cliente = TestClient(app)
    ok = cliente.get("/plots/compare_2024_Monza_R_VER_vs_NOR.png")
    assert ok.status_code == 200
    assert ok.headers["content-type"] == "image/png"
    assert ok.content.startswith(b"\x89PNG")

    assert cliente.get("/plots/secreto.txt").status_code == 400
    assert cliente.get("/plots/no-existe.png").status_code == 404
    # Intento de traversal: el nombre ni siquiera pasa la regex o el hijo resuelto sale de base.
    raro = cliente.get("/plots/%2e%2e%2fsecreto.png")
    assert raro.status_code in (400, 404)


# --------------------------------------------------------------------------- #
# Reglamentos (P1)
# --------------------------------------------------------------------------- #

class _StewardFalso:
    def __init__(self):
        self.llamada: dict | None = None

    def ask(self, question, **kwargs):
        self.llamada = {"question": question, **kwargs}
        chunk = RetrievedChunk(
            chunk_id="c1",
            doc_id="doc-1",
            year=2024,
            section="B",
            section_name="Sporting",
            article="B1",
            article_title="Principles",
            sub_article="B1.9.1",
            page=12,
            score=0.91,
            text="El texto de la fuente.",
        )
        return Answer(
            question=question,
            text="Segun el Art. B1.9.1 del Reglamento ([FUENTE 1])...",
            sources=[chunk],
            cited_articles=["B1.9.1"],
            invalid_citations=["Z9.9"],
            model="modelo-falso",
            retrieval_text="translated query",
            translated=True,
            trace=TraceInfo(name="fake", langfuse_trace_id="trace-fake", latency_ms=12.5),
            cost_usd=0.0001,
        )


def test_regulations_ask_devuelve_citas_fuentes_y_traza(monkeypatch):
    falso = _StewardFalso()
    monkeypatch.setattr(regulations, "get_steward", lambda: falso)
    cliente = TestClient(app)
    respuesta = cliente.post(
        "/regulations/ask",
        json={"question": "Que sancion por exceso de velocidad en el pit lane?", "k": 3, "year": 2024, "section": "B"},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["answer"].startswith("Segun el Art.")
    assert cuerpo["citations_ok"] is False
    assert cuerpo["citations_valid"] == ["B1.9.1"]
    assert cuerpo["citations_invalid"] == ["Z9.9"]
    assert cuerpo["sources"][0]["citation"].startswith("2024 FIA F1 Regulations")
    assert cuerpo["sources"][0]["article"] == "B1"
    assert cuerpo["sources"][0]["sub_article"] == "B1.9.1"
    assert cuerpo["sources"][0]["text"] == "El texto de la fuente."
    assert cuerpo["model"] == "modelo-falso"
    assert cuerpo["trace_id"] == "trace-fake"
    assert falso.llamada is not None
    assert falso.llamada["k"] == 3
    assert falso.llamada["year"] == 2024
    assert falso.llamada["section"] == "B"


def test_regulations_ask_valida_el_cuerpo():
    respuesta = TestClient(app).post("/regulations/ask", json={"question": "", "k": 99})
    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert cuerpo["detail"] == "Peticion invalida"
    assert "request_id" in cuerpo
    assert any("question" in err["loc"] for err in cuerpo["errors"])


def test_error_inesperado_no_filtra_el_mensaje_interno(monkeypatch):
    class _Explota:
        def ask(self, *args, **kwargs):
            raise RuntimeError("secreto sk-no-debe-salir /ruta/interna")

    monkeypatch.setattr(regulations, "get_steward", lambda: _Explota())
    cliente = TestClient(app, raise_server_exceptions=False)
    respuesta = cliente.post("/regulations/ask", json={"question": "algo"})
    assert respuesta.status_code == 500
    assert "secreto" not in respuesta.text
    assert "RuntimeError" not in respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["detail"] == "Error interno del servidor"
    assert cuerpo["request_id"]


# --------------------------------------------------------------------------- #
# Steward forense (P3)
# --------------------------------------------------------------------------- #

def _escribir_caso(base: Path, case_id: str = "abc12345") -> Path:
    carpeta = base / case_id
    carpeta.mkdir(parents=True)
    datos = {
        "video": "data\\incidentes\\caso_X.mp4",
        "clave": case_id,
        "categoria": "causing_a_collision",
        "sancion_propuesta": "NO DECIDIBLE con el video.",
        "articulos": ["B1.9.1"],
        "decision_humana": None,
        "observacion": {"resumen": "dos coches se tocan"},
    }
    (carpeta / "expediente.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    (carpeta / "expediente.md").write_text(
        "# Expediente\n\n## 8. Firma humana\n\nPendiente de revisión.\n\n## 9. Trazabilidad\n\nfin\n",
        encoding="utf-8",
    )
    (carpeta / "expediente.pdf").write_bytes(b"%PDF-1.4 fake")
    (carpeta / "tira.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return carpeta


def test_incidents_lista_detalle_pdf_y_tira(tmp_path, monkeypatch):
    _escribir_caso(tmp_path)
    monkeypatch.setattr(incidents, "EXPEDIENTES_DIR", tmp_path)
    cliente = TestClient(app)

    lista = cliente.get("/incidents/cases")
    assert lista.status_code == 200
    casos = lista.json()
    assert len(casos) == 1
    assert casos[0]["id"] == "abc12345"
    assert casos[0]["video"] == "caso_X.mp4"
    assert casos[0]["firmado"] is False
    assert casos[0]["has_pdf"] is True
    assert casos[0]["has_strip"] is True

    detalle = cliente.get("/incidents/abc12345")
    assert detalle.status_code == 200
    assert detalle.json()["expediente"]["categoria"] == "causing_a_collision"

    assert cliente.get("/incidents/abc12345/pdf").headers["content-type"] == "application/pdf"
    assert cliente.get("/incidents/abc12345/strip").headers["content-type"] == "image/png"
    assert cliente.get("/incidents/abc99999").status_code == 404
    assert cliente.get("/incidents/..%2Fotro").status_code in (400, 404)


def test_firmar_expediente_usa_hitl_y_actualiza_json_y_md(tmp_path, monkeypatch):
    from src.project3_forensic_steward import aprobacion

    carpeta = _escribir_caso(tmp_path)
    monkeypatch.setattr(incidents, "EXPEDIENTES_DIR", tmp_path)
    monkeypatch.setattr(aprobacion, "REVISIONES_DB", tmp_path / "aprobaciones.sqlite")

    cliente = TestClient(app)
    # edit sin sancion corregida -> 422 en la puerta
    invalida = cliente.post(
        "/incidents/abc12345/sign",
        json={"decision": "edit", "firmado_por": "M. García"},
    )
    assert invalida.status_code == 422

    respuesta = cliente.post(
        "/incidents/abc12345/sign",
        json={
            "decision": "edit",
            "firmado_por": "M. García",
            "comentario": "sin otra camara no se puede afirmar",
            "sancion_corregida": "No procede sanción (incidente de carrera)",
        },
    )
    assert respuesta.status_code == 200
    firmado = respuesta.json()["expediente"]
    assert firmado["decision_humana"] == "edit"
    assert firmado["aprobado_por"] == "M. García"
    assert firmado["sancion_propuesta"] == "No procede sanción (incidente de carrera)"
    assert firmado["que_cambio"] == ["sancion corregida por el humano"]
    assert firmado["firmado_en"]

    guardado = json.loads((carpeta / "expediente.json").read_text(encoding="utf-8"))
    assert guardado["decision_humana"] == "edit"
    md = (carpeta / "expediente.md").read_text(encoding="utf-8")
    assert "**Decisión:** edit" in md
    assert "Pendiente de revisión" not in md


def test_analyze_rechaza_rutas_fuera_de_incidentes():
    cliente = TestClient(app)
    assert cliente.post("/incidents/analyze", json={"video": "../../.env"}).status_code == 400
    assert cliente.post("/incidents/analyze", json={"video": "C:\\Windows\\win.ini"}).status_code == 400
    assert cliente.post("/incidents/analyze", json={"video": "data/incidentes/no-existe.mp4"}).status_code == 404
    assert cliente.get("/incidents/jobs/no-existe/stream").status_code == 404
