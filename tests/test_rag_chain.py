"""Tests de la cadena RAG (Hito 1.3).

La mayoria no necesitan red ni clave: se inyecta un LLM falso y un retriever falso, asi que
validan el montaje de la cadena y -sobre todo- el verificador de citas, que es la parte que
protege contra articulos inventados.
"""

from __future__ import annotations

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.project1_virtual_steward.hybrid_retriever import QDRANT_PATH, RetrievedChunk
from src.project1_virtual_steward.observability import Observability
from src.project1_virtual_steward.query_expansion import QueryExpander
from src.project1_virtual_steward.rag_chain import (
    VirtualSteward,
    format_context,
    verify_citations,
)


def offline_expander() -> QueryExpander:
    """Expander DESACTIVADO para los tests.

    Los tests inyectan un retriever falso o el indice real, pero el expander por defecto
    esta HABILITADO y llamaria al LLM de verdad (red + clave + coste). Los tests offline no
    deben tocar ningun proveedor, igual que ya hacen con la observabilidad.
    """
    return QueryExpander(enabled=False)


def offline_observability() -> Observability:
    """Observabilidad DESACTIVADA.

    Los tests inyectan un LLM falso; si se dejara el trazado activo, cada ejecucion de la suite
    mandaria trazas falsas a los proyectos reales de LangSmith y Langfuse y ensuciaria las
    metricas del Hito 1.4.
    """
    return Observability(langsmith=False, langfuse=False)


def make_chunk(article: str, sub: str, text: str = "Texto de ejemplo del reglamento.") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"c-{sub}",
        doc_id="reg_2026_B_08",
        year=2026,
        section=article[:1],
        section_name="Sporting",
        article=article,
        article_title="ORGANISATION OF A COMPETITION",
        sub_article=sub,
        page=10,
        score=0.9,
        text=text,
    )


class StubRetriever:
    """Retriever falso: devuelve siempre el mismo conjunto de chunks."""

    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self.chunks = chunks

    def query(self, text: str, k: int = 5, **kwargs) -> list[RetrievedChunk]:
        return self.chunks[:k]


SOURCES = [make_chunk("B1", "B1.6.3"), make_chunk("B1", "B1.9.6")]


# --------------------------------------------------------------------------- #
# Montaje del contexto
# --------------------------------------------------------------------------- #

def test_format_context_numera_y_etiqueta_las_fuentes():
    context = format_context(SOURCES)
    assert "[FUENTE 1]" in context and "[FUENTE 2]" in context
    # La etiqueta de cita completa debe ir en el contexto: si no, el modelo la inventa.
    assert "B1.6.3" in context and "2026" in context and "Seccion B" in context
    assert "Texto de ejemplo" in context


def test_format_context_sin_fuentes_no_revienta():
    assert format_context([]) == "(sin fuentes recuperadas)"


# --------------------------------------------------------------------------- #
# Verificacion de citas (anti-alucinacion)
# --------------------------------------------------------------------------- #

def test_citas_validas_cuando_el_articulo_esta_en_las_fuentes():
    valid, invalid = verify_citations("Segun el Art. B1.6.3 del Reglamento [FUENTE 1].", SOURCES)
    assert valid == ["b1.6.3"]
    assert invalid == []


def test_detecta_articulo_inventado():
    # El modelo cita un articulo que NO esta entre las fuentes: hay que cazarlo.
    valid, invalid = verify_citations("Segun el Art. B9.9.9 del Reglamento [FUENTE 1].", SOURCES)
    assert valid == []
    assert invalid == ["b9.9.9"]


def test_cita_del_esquema_clasico_se_valida_igual():
    sources = [make_chunk("B1", "B1.8.6"), make_chunk("B1", "33.3", text="track limits")]
    valid, invalid = verify_citations("El Art. 33.3 del Reglamento Deportivo [FUENTE 2].", sources)
    assert valid == ["33.3"]
    assert invalid == []


def test_respuesta_sin_citas_no_reporta_nada():
    valid, invalid = verify_citations("No encuentro base normativa para responder a eso.", SOURCES)
    assert valid == [] and invalid == []


# --------------------------------------------------------------------------- #
# Cadena completa con LLM falso
# --------------------------------------------------------------------------- #

def test_ask_sin_fuentes_no_llama_al_llm():
    steward = VirtualSteward(
        retriever=StubRetriever([]),
        llm=FakeListChatModel(responses=["no deberia usarse"]),
        expander=offline_expander(),
        observability=offline_observability(),
    )
    answer = steward.ask("cualquier cosa")
    assert answer.sources == []
    assert "No hay documentos recuperados" in answer.text


def test_ask_devuelve_texto_citas_y_fuentes():
    respuesta = "Segun el Art. B1.6.3 del Reglamento (Seccion B, 2026), la multa es 100 EUR/km/h [FUENTE 1]."
    steward = VirtualSteward(
        retriever=StubRetriever(SOURCES),
        llm=FakeListChatModel(responses=[respuesta]),
        expander=offline_expander(),
        observability=offline_observability(),
    )
    answer = steward.ask("What is the pit lane speeding penalty?", k=2)
    assert answer.text.startswith("Segun el Art. B1.6.3")
    assert answer.cited_articles == ["b1.6.3"]
    assert answer.invalid_citations == []
    assert answer.citations_ok is True
    assert len(answer.sources) == 2
    assert answer.question == "What is the pit lane speeding penalty?"


def test_ask_marca_citas_ok_como_false_si_hay_invencion():
    respuesta = "Segun el Art. B77.7 [FUENTE 1], la sancion es X."
    steward = VirtualSteward(
        retriever=StubRetriever(SOURCES),
        llm=FakeListChatModel(responses=[respuesta]),
        expander=offline_expander(),
        observability=offline_observability(),
    )
    answer = steward.ask("pregunta")
    assert answer.citations_ok is False
    assert answer.invalid_citations == ["b77.7"]


@pytest.mark.skipif(not QDRANT_PATH.exists(), reason="indice Qdrant no construido")
def test_retriever_real_alimenta_la_cadena():
    """Sin LLM real: comprueba que el retriever por defecto devuelve fuentes citables."""
    steward = VirtualSteward(
        llm=FakeListChatModel(responses=["ok"]),
        expander=offline_expander(),
        observability=offline_observability(),
    )
    sources = steward.retrieve("sanction for speeding in the pit lane", k=3)
    assert sources
    assert all(s.citation and s.chunk_id for s in sources)


def test_falta_de_clave_da_error_explicativo(monkeypatch):
    """Sin clave de LLM, el error dice QUE variable falta en vez de dar un 401 opaco despues."""
    from src.common import llm as llm_mod

    # El registro recarga el .env antes de resolver (defensivo, para no depender del orden de
    # imports). En un test eso vuelve a meter la clave que acabamos de borrar, asi que se
    # neutraliza la recarga: es la unica forma de simular "no hay clave".
    monkeypatch.setattr(llm_mod, "load_env", lambda: None)
    # Se fija el proveedor A PROPOSITO: si no, el test dependeria de cual este configurado en el
    # .env (que el proyecto lee al importar `config`), y al cambiar de proveedor dejaria de probar
    # lo que dice probar.
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        VirtualSteward(retriever=StubRetriever(SOURCES))


def test_el_prompt_exige_idioma_de_la_pregunta():
    from src.project1_virtual_steward.rag_chain import SYSTEM_PROMPT

    assert "MISMO idioma" in SYSTEM_PROMPT
    assert "No inventes numeros de articulo" in SYSTEM_PROMPT


def test_el_prompt_obliga_a_admitir_falta_de_base_normativa():
    from src.project1_virtual_steward.rag_chain import SYSTEM_PROMPT

    assert "No encuentro base" in SYSTEM_PROMPT
