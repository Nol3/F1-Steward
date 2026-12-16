"""Tests de FTS5/BM25 y del endpoint de triaje (sin red ni claves)."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project1_virtual_steward import fts_store  # noqa: E402


def _chunks() -> list[dict]:
    return [
        {
            "chunk_id": "c-speed",
            "doc_id": "reg-2026-b",
            "doc_type": "regulation",
            "year": 2026,
            "section": "B",
            "section_name": "Sporting",
            "article": "B1.6.3",
            "sub_article": "B1.6.3",
            "page": 10,
            "text": "A speed limit of 80 km/h will be imposed in the Pit Lane during the Competition.",
            "embed_text": "2026 FIA F1 Regulations B1.6.3 Pit Lane speed limit 80 km/h",
        },
        {
            "chunk_id": "c-collision",
            "doc_id": "reg-2026-l",
            "doc_type": "appendix_l",
            "year": 2026,
            "section": "L",
            "section_name": "Appendix L",
            "article": "L.IV",
            "sub_article": None,
            "page": 42,
            "text": "Causing a collision: a driver is responsible for avoiding contact with another car.",
            "embed_text": "Appendix L Chapter IV causing a collision contact responsibility",
        },
        {
            "chunk_id": "c-old",
            "doc_id": "reg-2024-b",
            "doc_type": "regulation",
            "year": 2024,
            "section": "B",
            "section_name": "Sporting",
            "article": "33.3",
            "sub_article": "33.3",
            "page": 20,
            "text": "Track limits: drivers must make every reasonable effort to use the track at all times.",
            "embed_text": "2024 Sporting Regulations 33.3 track limits white lines",
        },
        {"chunk_id": "vacio", "text": ""},  # se ignora
    ]


# --------------------------------------------------------------------------- #
# Dominio FTS5
# --------------------------------------------------------------------------- #

def test_build_y_query_bm25_devuelve_articulo_y_cita(tmp_path):
    db = tmp_path / "regulations_fts.db"
    assert fts_store.build_fts_db(_chunks(), db) == 3
    hits = fts_store.retrieve_rules("pit lane speed limit", db_path=db, k=5)
    assert hits
    assert hits[0]["chunk_id"] == "c-speed"
    assert hits[0]["article"] == "B1.6.3"
    assert "80 km/h" in hits[0]["text"]
    assert hits[0]["citation"].startswith("2026 FIA F1 Regulations")
    assert hits[0]["score"] is not None


def test_filtros_por_ano_seccion_y_doc_type(tmp_path):
    db = tmp_path / "fts.db"
    fts_store.build_fts_db(_chunks(), db)
    assert [h["chunk_id"] for h in fts_store.retrieve_rules("track limits", db_path=db)] == ["c-old"]
    assert [h["chunk_id"] for h in fts_store.retrieve_rules("track limits", db_path=db, year=2026)] == []
    hits_l = fts_store.retrieve_rules("collision contact", db_path=db, sections=["L"])
    assert [h["chunk_id"] for h in hits_l] == ["c-collision"]
    hits_doc = fts_store.retrieve_rules("collision", db_path=db, doc_types=["appendix_l"])
    assert [h["chunk_id"] for h in hits_doc] == ["c-collision"]
    assert fts_store.retrieve_rules("collision", db_path=db, k=0) == []
    assert fts_store.retrieve_rules("   ", db_path=db) == []


def test_consultas_raras_no_rompen_fts5(tmp_path):
    db = tmp_path / "fts.db"
    fts_store.build_fts_db(_chunks(), db)
    for query in ['"', "*", "OR", "pit-lane", "(speed)", "B1.6.3", "a", "'"]:
        resultado = fts_store.retrieve_rules(query, db_path=db)
        assert isinstance(resultado, list)
    assert fts_store.fts_query('"') == ""
    assert "B1.6.3" in fts_store.fts_query("que dice B1.6.3?")


def test_load_chunks_desde_jsonl_y_errores(tmp_path):
    jsonl = tmp_path / "chunks.jsonl"
    jsonl.write_text("\n".join(json.dumps(c) for c in _chunks()) + "\n", encoding="utf-8")
    assert len(fts_store.load_chunks(jsonl)) == 4
    db = tmp_path / "from_jsonl.db"
    assert fts_store.build_fts_db(jsonl, db) == 3
    assert fts_store.retrieve_rules("pit lane", db_path=db)[0]["chunk_id"] == "c-speed"
    with pytest.raises(FileNotFoundError):
        fts_store.load_chunks(tmp_path / "no-existe.jsonl")
    with pytest.raises(FileNotFoundError):
        fts_store.retrieve_rules("pit", db_path=tmp_path / "no.db")


def test_search_predicates_recorre_seeds_y_deduplica(tmp_path):
    db = tmp_path / "fts.db"
    fts_store.build_fts_db(_chunks(), db)
    hits = fts_store.search_predicates(
        {"rag_query_seeds": ["pit lane speed", "overtaking collision Appendix L"]},
        db_path=db,
        k=2,
    )
    assert len(hits) == 2
    assert len({h["chunk_id"] for h in hits}) == 2
    assert all(h["seed"] for h in hits)
    assert fts_store.search_predicates({}, db_path=db, k=2) == []
    with pytest.raises(FileNotFoundError):
        fts_store.search_predicates({"rag_query_seeds": ["x"]}, db_path=tmp_path / "no.db")


def test_cli_build_y_query(tmp_path, capsys):
    jsonl = tmp_path / "chunks.jsonl"
    jsonl.write_text("\n".join(json.dumps(c) for c in _chunks()) + "\n", encoding="utf-8")
    db = tmp_path / "cli.db"
    assert fts_store.main(["build", "--chunks", str(jsonl), "--db", str(db)]) == 0
    assert "indexados 3" in capsys.readouterr().out
    assert fts_store.main(["query", "pit lane", "--db", str(db), "-k", "1", "--year", "2026"]) == 0
    out = capsys.readouterr().out
    assert "B1.6.3" in out


# --------------------------------------------------------------------------- #
# Endpoints FastAPI
# --------------------------------------------------------------------------- #

def test_endpoints_triage_y_busqueda(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from scripts.generar_packs_triage import build_packs
    from src.api_gateway.middleware import RateLimitMiddleware
    from src.project2_race_engineer.api import app

    monkeypatch.delenv("F1_API_KEY", raising=False)
    monkeypatch.delenv("F1_RATE_LIMIT_PER_MINUTE", raising=False)
    RateLimitMiddleware.reset()
    db = tmp_path / "fts.db"
    fts_store.build_fts_db(_chunks(), db)
    monkeypatch.setattr(fts_store, "DEFAULT_DB", db)

    client = TestClient(app)
    pack = build_packs()[0]
    pack["incident_id"] = "api-test"
    response = client.post("/incidents/triage", json={"pack": pack})
    assert response.status_code == 200
    data = response.json()
    assert data["verdict"] == "PENALTY"
    assert data["symbolic_verdict"] == "PENALTY"
    assert data["title_used"] is False
    assert data["citations_available"] is True
    assert data["citations"]
    assert data["panel"]["counts"]["PENALTY"] >= 2
    assert data["human_signoff_required"] is True
    assert data["kinematics"]["collision_likely"] is True

    sin_citas = client.post("/incidents/triage", json={"pack": pack, "include_citations": False})
    assert sin_citas.status_code == 200
    assert sin_citas.json()["citations"] == []
    assert sin_citas.json()["citations_available"] is False

    # Busqueda FTS5 directa con filtro.
    busqueda = client.get("/regulations/search", params={"q": "pit lane speed", "year": 2026, "k": 2})
    assert busqueda.status_code == 200
    body = busqueda.json()
    assert body["available"] is True and body["total"] >= 1
    assert body["hits"][0]["article"] == "B1.6.3"
    assert len(body["hits"][0]["text"]) <= 1200


def test_triage_sin_indice_y_validaciones(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from scripts.generar_packs_triage import build_packs
    from src.api_gateway.middleware import RateLimitMiddleware
    from src.project2_race_engineer.api import app

    monkeypatch.delenv("F1_API_KEY", raising=False)
    monkeypatch.delenv("F1_RATE_LIMIT_PER_MINUTE", raising=False)
    RateLimitMiddleware.reset()
    monkeypatch.setattr(fts_store, "DEFAULT_DB", tmp_path / "no-existe.db")
    client = TestClient(app)

    pack = build_packs()[1]
    response = client.post("/incidents/triage", json={"pack": pack})
    assert response.status_code == 200
    data = response.json()
    assert data["citations"] == []
    assert data["citations_available"] is False
    assert data["citations_note"]
    assert data["verdict"] == "NFA"

    # Sin telemetria -> 422; demasiadas muestras -> 413; categoria larga -> 422.
    assert client.post("/incidents/triage", json={"pack": {"incident_id": "x"}}).status_code == 422
    assert client.post(
        "/incidents/triage",
        json={"pack": {"incident_id": "x", "rows": [{"t": 0, "car": "A"}] * 5001}},
    ).status_code == 413
    assert client.post(
        "/incidents/triage",
        json={"pack": pack, "category": "x" * 60},
    ).status_code == 422

    search = client.get("/regulations/search", params={"q": "pit lane"})
    assert search.status_code == 200
    assert search.json()["available"] is False
    assert search.json()["hits"] == []


def test_openapi_incluye_triage_y_busqueda(monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from src.project2_race_engineer.api import app

    schema = TestClient(app).get("/openapi.json").json()
    assert "/incidents/triage" in schema["paths"]
    assert "/regulations/search" in schema["paths"]
    assert "post" in schema["paths"]["/incidents/triage"]
    assert "get" in schema["paths"]["/regulations/search"]


def test_fts_error_sqlite_se_convierte_en_503(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from src.project2_race_engineer.api import app

    falso = tmp_path / "roto.db"
    falso.write_text("no soy una base sqlite", encoding="utf-8")
    monkeypatch.setattr(fts_store, "DEFAULT_DB", falso)
    response = TestClient(app).get("/regulations/search", params={"q": "pit lane"})
    assert response.status_code == 503
    assert "detalle" not in response.text.lower() or "sqlite" not in response.text.lower()


def test_sqlite_fallback_and_de_errores(tmp_path):
    """Cubre la rama de error de retrieve_rules sin depender de FastAPI."""
    db = tmp_path / "vacia.db"
    fts_store.build_fts_db([], db)
    assert fts_store.retrieve_rules("x", db_path=db) == []
    con = sqlite3.connect(db)
    try:
        con.execute("DROP TABLE chunks_fts")
        con.commit()
    finally:
        con.close()
    with pytest.raises(sqlite3.OperationalError):
        fts_store.retrieve_rules("pit lane", db_path=db)
