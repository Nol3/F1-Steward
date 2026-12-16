"""Tests del adjuntado de planos a los chunks (D-5, fase 2).

Que se protege aqui
-------------------
Que la imagen que se adjunta a una definicion sea **la del dibujo correcto**. El reglamento define sus
terminos apuntando al plano (*"Journal Bearing Diameter": (Appendix C3, Drawing 7) ...*), asi que
devolver el plano equivocado junto a una definicion es peor que no devolver ninguno: **parece
correcto**.

Tambien se protege que **sin mapa verificado no se adjunte nada**. Adjuntar "por posicion" cuando no
hay correspondencia comprobada es exactamente lo que se descarto tras medirlo.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project1_virtual_steward.ingest import Chunk, adjuntar_imagenes_de_planos  # noqa: E402


def _chunk(texto: str, cid: str = "c1") -> Chunk:
    return Chunk(chunk_id=cid, doc_id="reg_2026_C_20", doc_type="regulation", year=2026,
                 section="C", section_name="Technical", text=texto)


@pytest.fixture
def figuras_dir(tmp_path) -> Path:
    """Un directorio de figuras con un mapa de dos dibujos y los ficheros que menciona."""
    (tmp_path / "mapa_dibujo_fichero.json").write_text(
        json.dumps({"6": "C_p222_aaaaaa.png", "7": "C_p223_bbbbbb.png"}), encoding="utf-8"
    )
    (tmp_path / "C_p222_aaaaaa.png").write_bytes(b"png")
    (tmp_path / "C_p223_bbbbbb.png").write_bytes(b"png")
    return tmp_path


# ---------------------------------------------------------------------------------------------
# Se adjunta el plano CORRECTO
# ---------------------------------------------------------------------------------------------

def test_un_chunk_que_cita_el_drawing_7_recibe_el_plano_del_drawing_7(figuras_dir):
    """El caso que importa: la definicion del cojinete tiene que llevar SU plano, no otro."""
    texto = '“Journal Bearing Diameter”: (Appendix C3, Drawing 7) The maximum diameter...'
    chunks = [_chunk(texto)]

    assert adjuntar_imagenes_de_planos(chunks, figuras_dir) == 1
    assert chunks[0].drawings == [7]
    assert chunks[0].images == ["data/outputs/pdf_images/C_p223_bbbbbb.png"] or (
        chunks[0].images[0].endswith("C_p223_bbbbbb.png")
    ), f"se adjunto {chunks[0].images}, que no es el plano del Drawing 7"


def test_un_chunk_que_cita_varios_planos_los_recibe_todos(figuras_dir):
    """El glosario define varios terminos y cita varios dibujos en el mismo chunk."""
    texto = '“Deck Height”: (Appendix C3, Drawing 6) ... “Journal Bearing Diameter”: (Drawing 7) ...'
    chunks = [_chunk(texto)]

    adjuntar_imagenes_de_planos(chunks, figuras_dir)
    assert chunks[0].drawings == [6, 7]
    assert len(chunks[0].images) == 2


def test_la_ruta_usa_barras_normales(figuras_dir):
    """La ruta viaja al metadato del indice y a la respuesta: las barras de Windows se leen mal fuera
    de Windows, y normalizarlas en el consumidor seria tarde."""
    chunks = [_chunk("see Drawing 7")]
    adjuntar_imagenes_de_planos(chunks, figuras_dir)
    assert "\\" not in chunks[0].images[0], f"ruta con barras de Windows: {chunks[0].images[0]}"


# ---------------------------------------------------------------------------------------------
# Lo que NO se adjunta
# ---------------------------------------------------------------------------------------------

def test_un_chunk_sin_citas_no_recibe_nada(figuras_dir):
    chunks = [_chunk("El coche debe pesar al menos 798 kg.")]
    assert adjuntar_imagenes_de_planos(chunks, figuras_dir) == 0
    assert chunks[0].images == []


def test_un_dibujo_que_no_esta_en_el_mapa_no_se_adjunta(figuras_dir):
    """De 13 figuras, solo 10 estan citadas por el texto. Un numero sin correspondencia comprobada
    **no se adjunta**: no se puede verificar que el fichero sea ese dibujo."""
    chunks = [_chunk("see Drawing 12")]
    assert adjuntar_imagenes_de_planos(chunks, figuras_dir) == 0
    assert chunks[0].images == []


def test_sin_mapa_no_se_adjunta_nada(tmp_path):
    """El caso que mas importa: **sin correspondencia verificada, nada**.

    Adjuntar por posicion cuando no hay mapa comprobado devolveria el plano equivocado — y un plano
    equivocado parece correcto. Es el mismo criterio que en el resto del proyecto.
    """
    (tmp_path / "C_p223_bbbbbb.png").write_bytes(b"png")  # hay figuras, pero no mapa
    chunks = [_chunk("see Drawing 7")]
    assert adjuntar_imagenes_de_planos(chunks, tmp_path) == 0
    assert chunks[0].images == []


def test_un_mapa_vacio_tampoco_adjunta(tmp_path):
    (tmp_path / "mapa_dibujo_fichero.json").write_text("{}", encoding="utf-8")
    chunks = [_chunk("see Drawing 7")]
    assert adjuntar_imagenes_de_planos(chunks, tmp_path) == 0


# ---------------------------------------------------------------------------------------------
# El chunk tiene los campos que la cadena necesita
# ---------------------------------------------------------------------------------------------

def test_el_chunk_lleva_los_campos_del_plano():
    """Si el dataclass no los tuviera, `asdict` no los escribiria en el jsonl y el indice nunca los
    veria — el fallo seria silencioso: todo funcionaria, sin imagenes."""
    c = _chunk("see Drawing 7")
    assert c.drawings == []
    assert c.images == []


def test_los_campos_llegan_al_metadato_del_documento(figuras_dir):
    """El paso que se olvida: los campos pueden existir en el chunk y perderse al construir el
    Document de LangChain, que tiene una lista blanca de metadatos."""
    from src.project1_virtual_steward.hybrid_retriever import chunks_to_documents

    chunks = [_chunk("see Drawing 7")]
    adjuntar_imagenes_de_planos(chunks, figuras_dir)

    from dataclasses import asdict

    documentos = chunks_to_documents([asdict(c) for c in chunks])
    assert documentos[0].metadata["drawings"] == [7]
    assert documentos[0].metadata["images"], "la ruta de la imagen se perdio en el metadato"
