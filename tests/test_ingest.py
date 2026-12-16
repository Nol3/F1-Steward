"""Tests de la ingesta jerarquica (Hito 1.1).

Los tests que dependen del corpus real se saltan automaticamente si los PDFs no estan
descargados (CI limpia), en vez de fallar: el corpus son ~26 MB que no se versionan.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.project1_virtual_steward.ingest import (
    MIN_CHUNK_CHARS,
    Decision,
    _field,
    chunk_regulation,
    is_toc_page,
    normalize,
    parse_decision,
    split_definitions,
    split_long,
)

ROOT = Path(__file__).resolve().parents[1]
REG_PDF = ROOT / "data" / "fia_regulations" / "2026" / "section_B_sporting_iss08.pdf"
DEC_PDF = (
    ROOT
    / "data"
    / "stewards_decisions"
    / "2026_italian_grand_prix_-_infringement_-_car_12_-_pit_lane_speeding.pdf"
)
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"

requires_corpus = pytest.mark.skipif(not REG_PDF.exists(), reason="corpus FIA no descargado")


# --------------------------------------------------------------------------- #
# Normalizacion
# --------------------------------------------------------------------------- #

def test_normalize_une_ligaduras_y_espacios_raros():
    # PyMuPDF extrae ligaduras y espacios no separables de los PDFs de la FIA; si no se
    # normalizan, BM25 no encuentra "fine" cuando el documento dice "fine".
    assert normalize("ﬁne  speciﬁc") == "fine specific"
    assert normalize("80\xa0km/h") == "80 km/h"
    assert normalize("a \t b") == "a b"


def test_normalize_colapsa_saltos_de_linea_excesivos():
    assert normalize("uno\n\n\n\ndos") == "uno\n\ndos"


# --------------------------------------------------------------------------- #
# Deteccion de indices y troceado
# --------------------------------------------------------------------------- #

def test_is_toc_page_detecta_indice_clasico():
    toc = "\n".join(f"{i}.{j} Some section title here {i + j}" for i in range(1, 8) for j in range(1, 3))
    assert is_toc_page(toc) is True


def test_is_toc_page_detecta_indice_sin_cuerpo():
    # Formato real: los encabezados ARTICLE aparecen pero sin texto detras (solo el n.o de pagina).
    toc = "\n".join(f"ARTICLE A{i}: TITLE NUMBER {i}\n\n{i + 4}\n" for i in range(1, 6))
    assert is_toc_page(toc) is True


def test_is_toc_page_no_descarta_cuerpo_real():
    body = (
        "ARTICLE B1: ORGANISATION OF A COMPETITION\n\n"
        "B1.1 General\n\n" + ("Texto juridico sustancial. " * 60)
    )
    assert is_toc_page(body) is False


def test_split_long_no_corta_a_mitad_de_parrafo():
    parrafos = [f"Parrafo {i} " + "x" * 300 for i in range(10)]
    partes = split_long("\n\n".join(parrafos), limit=800)
    assert len(partes) > 1
    for parte in partes:
        assert parte.startswith("Parrafo")
        # Ninguna parte puede empezar a media palabra de un parrafo previo.
        assert not parte.startswith("x")


# --------------------------------------------------------------------------- #
# Field parsing (decisiones)
# --------------------------------------------------------------------------- #

def test_field_valor_en_misma_linea():
    # Este es el caso real que rompia el parser: la etiqueta y el valor comparten linea.
    text = (
        "Fact\nPit lane speeding\n"
        "Infringement Breach of Article B1.6.3a of the FIA F1 Regulations.\n"
        "Decision\nFined 100 euros.\n"
    )
    stops = ["Fact", "Infringement", "Decision", "Reason"]
    assert _field(text, "Infringement", stops) == "Breach of Article B1.6.3a of the FIA F1 Regulations."
    assert _field(text, "Fact", stops) == "Pit lane speeding"


def test_field_valor_en_linea_siguiente():
    text = "Session\nFree Practice 2\nFact\nPit lane speeding\n"
    assert _field(text, "Session", ["Fact"]) == "Free Practice 2"


def test_field_devuelve_none_si_no_existe():
    assert _field("solo texto suelto", "Reason", ["Decision"]) is None


# --------------------------------------------------------------------------- #
# Corpus real
# --------------------------------------------------------------------------- #

@requires_corpus
def test_chunking_real_preserva_articulo_y_pagina():
    chunks = chunk_regulation(REG_PDF, 2026, "B", "Sporting", "reg_2026_B_08")
    assert len(chunks) > 200
    assert all(c.article for c in chunks), "todo chunk debe saber de que articulo viene"
    assert all(c.n_chars >= MIN_CHUNK_CHARS for c in chunks), "sin chunks basura"
    assert all(c.page and c.page > 0 for c in chunks)
    # La cabecera contextual debe mencionar el documento y el articulo: es lo que se indexa.
    assert all("2026 FIA F1 Regulations" in c.embed_text for c in chunks)
    assert all(c.article in c.embed_text for c in chunks)


@requires_corpus
def test_chunking_real_localiza_el_articulo_de_limite_de_velocidad():
    chunks = chunk_regulation(REG_PDF, 2026, "B", "Sporting", "reg_2026_B_08")
    hits = [c for c in chunks if "80km/h" in c.text and "Pit Lane" in c.text]
    assert hits, "debe existir el chunk con el limite de velocidad en pit lane"
    assert any((c.sub_article or "").startswith("B1.6.3") for c in hits)
    # Y la pagina debe ser una del cuerpo, no del indice.
    assert min(c.page for c in hits) > 5


@requires_corpus
def test_no_quedan_chunks_de_numeros_de_pagina():
    chunks = chunk_regulation(REG_PDF, 2026, "B", "Sporting", "reg_2026_B_08")
    assert not [c for c in chunks if re.fullmatch(r"\d{1,3}", c.text.strip())]


@requires_corpus
def test_ningun_sub_articulo_es_un_numero_de_pagina():
    """Regresion: la cabecera corrida ('B10' en la pagina 10) se tomaba por sub-articulo.

    Generaba 279 chunks (18 % del corpus) con identificadores falsos, que ademas desplazaban a
    los articulos correctos en la recuperacion. Un sub-articulo siempre lleva punto.
    """
    chunks = chunk_regulation(REG_PDF, 2026, "B", "Sporting", "reg_2026_B_08")
    for chunk in chunks:
        if chunk.sub_article:
            assert "." in chunk.sub_article, f"sub_articulo invalido: {chunk.sub_article}"
        # Un sub-articulo no debe coincidir con el numero de su propia pagina.
        assert chunk.sub_article != f"{chunk.section}{chunk.page}"


@requires_corpus
def test_los_articulos_siguen_localizandose_tras_el_arreglo():
    """El arreglo no debe llevarse por delante los chunks legitimos."""
    chunks = chunk_regulation(REG_PDF, 2026, "B", "Sporting", "reg_2026_B_08")
    assert any((c.sub_article or "").startswith("B1.6.3") for c in chunks)
    assert any((c.sub_article or "").startswith("B5.13") for c in chunks)


@pytest.mark.skipif(not DEC_PDF.exists(), reason="decisiones no descargadas")
def test_decision_real_extrae_campos_y_cita():
    dec = parse_decision(DEC_PDF)
    assert isinstance(dec, Decision)
    assert dec.car == "12"
    assert dec.driver == "Kimi Antonelli"
    assert dec.session == "Free Practice 2"
    assert dec.doc_number == "27"
    assert dec.team and "Mercedes" in dec.team
    assert dec.reason and "80 km/h" in dec.reason
    # El campo Infringement cita el articulo -> ground truth automatico para Ragas.
    assert "B1.6.3a" in dec.articles_cited


@pytest.mark.skipif(not CHUNKS.exists(), reason="chunks.jsonl no generado")
def test_chunks_jsonl_tiene_esquema_estable():
    required = {"chunk_id", "doc_id", "year", "section", "article", "text", "embed_text", "n_chars"}
    lines = CHUNKS.read_text(encoding="utf-8").splitlines()
    assert len(lines) > 1000
    for line in lines[:50]:
        data = json.loads(line)
        assert required <= set(data), f"faltan campos en {data.get('chunk_id')}"
        assert data["n_chars"] == len(data["text"])


def test_los_chunk_id_son_unicos():
    """BUG-039: dos chunks no pueden compartir id.

    El id era `{doc}:{article}:{sub or 'root'}:{part_idx}` y el troceado es POR PAGINA, asi que un
    articulo largo generaba un bloque por pagina con el mismo id: el glosario del C18 tenia **63
    chunks con `C18:root:1`**, y en total 390 de 1581 chunks compartian id.

    **No es cosmetico.** La busqueda deduplica por `chunk_id` (`if chunk_id in seen: continue`), asi
    que los chunks que comparten id se descartan en silencio: el primero gana y el resto —que pueden
    ser los relevantes— no llegan ni al reranker. Ademas, una busqueda exacta por articulo marcaba
    como `exact_match` los 63 a la vez.

    Este test se comprueba sobre el corpus REAL, no sobre un ejemplo: un id duplicado solo aparece
    cuando el troceado se ejecuta de verdad sobre los PDFs.
    """
    assert CHUNKS.exists(), "chunks.jsonl no generado: el test no puede comprobar nada"
    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
    assert len(chunks) > 1000

    vistos: dict[str, str] = {}
    repetidos: list[tuple[str, str, str]] = []
    for c in chunks:
        previo = vistos.get(c["chunk_id"])
        if previo is not None:
            repetidos.append((c["chunk_id"], previo[:60], c["text"][:60]))
        else:
            vistos[c["chunk_id"]] = c["text"]

    assert not repetidos, (
        f"{len(repetidos)} chunks comparten id con otro (de {len(chunks)}). "
        f"La busqueda descartaria uno de cada par en silencio. "
        f"Peor caso: {repetidos[0][0]} x{sum(1 for r in repetidos if r[0] == repetidos[0][0]) + 1}"
    )


# ---------------------------------------------------------------------------------------------
# Troceado del glosario por definicion (BUG-039 bis)
# ---------------------------------------------------------------------------------------------

GLOSARIO = """\u201cDeck Height\u201d: (Appendix C3, Drawing 6) The distance on each bank between the crank
axis and the Top Deck.
\u201cCompressor Inlet\u201d: The inlet of the compressor.
\u201cCylinder Head\u201d: The cylinder head of the engine."""

PROSA = (
    "The car must be weighed with the driver. The deck height is measured on each bank and must "
    "respect the limits given in Article C3.5.5. Any measurement taken outside these conditions is "
    "not valid and the competitor may be protested by another competitor."
)


def test_un_glosario_se_trocea_por_definicion():
    """BUG-039 bis: troceado por longitud, el termino se diluye entre otras definiciones.

    Medido sobre el corpus real: 47 chunks grandes del C18 con 138 definiciones (~2,9 por chunk), y
    preguntar por "deck height" **no traia el chunk que lo define ni en el top 40** — porque ese chunk
    hablaba tambien de otras 11 cosas.
    """
    partes = split_definitions(GLOSARIO)
    assert partes is not None, "un glosario con 3 definiciones tiene que trocearse por definicion"
    assert len(partes) == 3
    assert all(p.startswith("\u201c") for p in partes), "cada trozo empieza por su termino"
    assert "Deck Height" in partes[0]
    assert "Cylinder Head" in partes[2]


def test_una_definicion_lleva_su_plano_al_trocearse():
    """El objetivo del troceado: que la definicion viaje con su dibujo, en un chunk que se recupera."""
    partes = split_definitions(GLOSARIO)
    assert partes is not None
    assert "Drawing 6" in partes[0], "el trozo del Deck Height pierde su referencia al plano"


def test_la_prosa_no_se_trocea_por_definicion():
    """El falso positivo que hay que evitar: en prosa normal puede aparecer algo entre comillas, pero
    un glosario es CASI TODO definiciones. Si se troceara la prosa, se romperia el corpus entero."""
    assert split_definitions(PROSA) is None


def test_una_sola_definicion_no_basta():
    """Un unico `"termino":` en un texto largo es una cita, no un glosario."""
    texto = PROSA + ' The engineers called it the "deck height": a number they check every weekend.'
    assert split_definitions(texto) is None


def test_el_troceado_no_pierde_texto():
    """Trocear no puede perder contenido: se comprueba que las palabras del original siguen ahi."""
    partes = split_definitions(GLOSARIO)
    assert partes is not None
    unido = " ".join(" ".join(p.split()) for p in partes)
    for palabra in ("crank", "axis", "Top", "Deck", "compressor", "cylinder", "head"):
        assert palabra.lower() in unido.lower(), f"se perdio {palabra!r} al trocear"


def test_ningun_chunk_tiene_un_sub_articulo_que_no_sea_suyo():
    """BUG-041: un chunk no puede llevar un sub-articulo que no pertenece a su articulo.

    El apendice del C18 es una **tabla**: cada fila lleva en una columna el numero del articulo que
    define ese componente, y ese numero queda SOLO en su linea. La regex de sub-articulo (`^ID$`
    multilinea) lo leia como una cabecera, asi que 40 chunks del glosario quedaban etiquetados
    `C12.2.7`, `C13.7.1`, `C10.4`... y la respuesta citaba **"Art. C12.2.7 | p. 244"** para texto que
    es la tabla del apendice C18.

    Un identificador falso es peor que uno ausente: es recuperable, asi que rankea y desplaza a los
    chunks correctos, y nada en la salida parece roto. Este test lo comprueba sobre el corpus REAL:
    la confusion solo aparece cuando el troceado se ejecuta sobre los PDFs de verdad.
    """
    assert CHUNKS.exists(), "chunks.jsonl no generado: el test no puede comprobar nada"
    chunks = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
    assert len(chunks) > 1000

    falsos = [
        (c["chunk_id"], c["article"], c["sub_article"])
        for c in chunks
        if c.get("sub_article") and c.get("article")
        and not c["sub_article"].startswith(f"{c['article']}.")
    ]
    assert not falsos, (
        f"{len(falsos)} chunks llevan un sub-articulo que no pertenece a su articulo "
        f"(la cita nombraria el articulo equivocado). Ejemplo: {falsos[0]}"
    )
