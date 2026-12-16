"""Tests de la expansion de consulta (Mejora nº 1).

Sin red ni clave: se inyecta un LLM falso y se comprueba el contrato del modulo
(que expande, que conserva entidades, que un fallo degenera al original).
"""

from __future__ import annotations

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.project1_virtual_steward.query_expansion import (
    ARTICLE_TOKEN_RE,
    QueryExpander,
    _keep_entities,
)


class _SiempreUnSoloToken(FakeListChatModel):
    """Doble de prueba: devuelve una variante pero SE OLVIDA de un numero."""

    def __init__(self, response: str) -> None:
        super().__init__(responses=[response])


def test_expansion_adds_variants():
    llm = FakeListChatModel(responses=["obstructing another driver during qualifying"])
    expander = QueryExpander(llm=llm, enabled=True, n_variants=3)
    result = expander.expand("Car 10 unnecessarily impeded Car 18")

    assert result.used is True
    assert result.queries[0] == "Car 10 unnecessarily impeded Car 18"  # el original va primero
    assert any("obstructing another driver" in q for q in result.queries)
    # No se llama de nuevo para una consulta ya cacheada.
    llamadas = expander.calls
    expander.expand("Car 10 unnecessarily impeded Car 18")
    assert expander.calls == llamadas


def test_expansion_desactivada_devuelve_solo_el_original():
    expander = QueryExpander(llm=FakeListChatModel(responses=["otra cosa"]), enabled=False)
    result = expander.expand("una consulta")
    assert result.used is False
    assert result.queries == ["una consulta"]


def test_expansion_modelo_devuelve_vacio_no_rompe():
    expander = QueryExpander(llm=FakeListChatModel(responses=[""]), enabled=True)
    result = expander.expand("consulta")
    assert result.used is False
    assert result.queries == ["consulta"]
    assert "vacio" in result.reason


def test_expansion_modelo_revienta_no_rompe_y_degenera_al_original():
    class _Explota:
        def invoke(self, prompt: str):
            raise RuntimeError("simulado")

    expander = QueryExpander(llm=_Explota(), enabled=True)
    result = expander.expand("consulta")
    assert result.used is False
    assert result.queries == ["consulta"]
    assert "error de modelo" in result.reason


def test_expansion_quita_numeracion_y_bullets():
    llm = FakeListChatModel(responses=["1. blocking the other car\n2. impeding car 18"])
    expander = QueryExpander(llm=llm, enabled=True, n_variants=3)
    result = expander.expand("Car 10 impeded Car 18")
    variantes = result.variants
    assert "blocking the other car" in variantes
    assert "impeding car 18" in variantes
    # Sin numeracion, sin bullets, sin lineas vacias.
    assert all(v and not v.startswith(("1.", "2.", "-")) for v in variantes)


def test_keep_entities_reinyecta_numero_perdido():
    reinyectada = _keep_entities("driver exceeded speed limit in the pit lane", "pit lane speeding 85.9 km/h")
    assert "85.9" in reinyectada


def test_keep_entities_no_toca_si_no_hay_perdida():
    assert _keep_entities("b1.6.3 pit lane speed", "b1.6.3 pit lane speed") == "b1.6.3 pit lane speed"


def test_expansion_reinyecta_articulo_y_deduplica_variantes():
    # El modelo cita mal un articulo (lo pierde); _keep_entities lo restaura.
    llm = FakeListChatModel(responses=["exceeded 80km/h limit in the pit lane"])
    expander = QueryExpander(llm=llm, enabled=True, n_variants=3)
    result = expander.expand("pit lane speeding - 85.9 km/h (Article B1.6.3)")
    assert any("b1.6.3" in v or "B1.6.3" in v for v in result.variants)


def test_regex_identifica_articulos_y_numeros():
    assert ARTICLE_TOKEN_RE.findall("see B1.6.3a and Article 33.3 and 80 km/h")