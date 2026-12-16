"""Tests del Proyecto 2: capa de datos de telemetria, estrategia y grafo.

Todos offline: nada de red, nada de FastF1 real, nada de LLM. Los agregados se prueban con
DataFrames construidos a mano, y las funciones que dependen de una sesion usan una sesion falsa.

Esto es posible precisamente porque el calculo vive en pandas y no en el LLM: si la decision de
parada la tomara un modelo, no habria nada que testear sin gastar tokens y sin aceptar respuestas
distintas cada vez.
"""

from __future__ import annotations

import json

import pandas as pd
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.project2_race_engineer import strategy as strategy_mod
from src.project2_race_engineer import telemetry
from src.project2_race_engineer.graph import (
    build_graph,
    heuristic_intent,
    route_after_router,
    telemetry_tools_node,
)

# --------------------------------------------------------------------------- #
# Sesion falsa
# --------------------------------------------------------------------------- #

class FakeSession:
    """Sesion minima que imita la interfaz de FastF1 usada por el codigo."""

    def __init__(self) -> None:
        self.drivers = ["1", "4", "44"]
        self._info = {
            "1": {
                "Abbreviation": "VER", "FullName": "Max Verstappen",
                "TeamName": "Red Bull", "LastName": "Verstappen",
            },
            "4": {"Abbreviation": "NOR", "FullName": "Lando Norris", "TeamName": "McLaren", "LastName": "Norris"},
            "44": {"Abbreviation": "HAM", "FullName": "Lewis Hamilton", "TeamName": "Mercedes", "LastName": "Hamilton"},
        }
        self._por_codigo = {v["Abbreviation"]: v for v in self._info.values()}

    def get_driver(self, clave):
        clave = str(clave)
        if clave in self._info:
            return self._info[clave]
        if clave in self._por_codigo:
            return self._por_codigo[clave]
        raise KeyError(clave)


def test_codigos_de_piloto_son_letras_no_numeros():
    """Regresion: `session.drivers` devuelve NUMEROS. Usarlo tal cual daba codigos '16', '81'."""
    assert telemetry.driver_codes(FakeSession()) == ["VER", "NOR", "HAM"]


@pytest.mark.parametrize(
    "entrada,esperado",
    [("VER", "VER"), ("ver", "VER"), ("Verstappen", "VER"), ("max", "VER"), ("Lando Norris", "NOR")],
)
def test_resolver_piloto_acepta_codigos_y_nombres(entrada, esperado):
    assert telemetry.resolve_driver(FakeSession(), entrada) == esperado


def test_resolver_piloto_corrige_errata_sin_romper():
    assert telemetry.resolve_driver(FakeSession(), "Verstapen") == "VER"


def test_resolver_piloto_desconocido_lista_los_validos():
    with pytest.raises(telemetry.SessionError) as exc:
        telemetry.resolve_driver(FakeSession(), "Piquet")
    assert "VER" in str(exc.value)  # el error debe permitir corregir al agente


# --------------------------------------------------------------------------- #
# Agregados (lo unico que ve el LLM)
# --------------------------------------------------------------------------- #

def _telemetria_sintetica(n: int = 100) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Distance": [i * 50.0 for i in range(n)],
            "Speed": [200.0 + (i % 10) for i in range(n)],
            "Throttle": [100.0] * (n // 2) + [0.0] * (n - n // 2),
            "Brake": [False] * (n // 2) + [True] * (n - n // 2),
            "DRS": [12] * (n // 4) + [0] * (n - n // 4),
            "nGear": [8] * n,
        }
    )


def test_agregado_es_compacto_y_con_claves_esperadas():
    resumen = telemetry.aggregate_telemetry(_telemetria_sintetica(), "VER", 42)
    for clave in ("max_speed_kph", "avg_speed_kph", "full_throttle_pct", "brake_events", "drs_open_pct"):
        assert clave in resumen
    assert resumen["driver"] == "VER"
    assert resumen["max_gear"] == 8
    # La clave del diseno: se pasa de ~100 filas a un puñado de numeros.
    assert len(resumen) < 15


def test_agregado_cuenta_frenadas_por_transicion():
    # El canal Brake pasa de False a True una sola vez -> una frenada.
    resumen = telemetry.aggregate_telemetry(_telemetria_sintetica(), "VER", 1)
    assert resumen["brake_events"] == 1


def test_deltas_por_segmento_comparan_por_distancia():
    rapido = _telemetria_sintetica()
    lento = _telemetria_sintetica()
    lento["Speed"] = lento["Speed"] - 10
    deltas = telemetry.segment_deltas(rapido, lento, n_segments=3)
    assert set(deltas) == {"segment_1", "segment_2", "segment_3"}
    # El primero va mas rapido que el segundo -> delta positivo.
    assert deltas["segment_1"]["speed_delta_kph"] > 0


def test_segment_deltas_sin_distancia_no_revienta():
    vacio = pd.DataFrame({"Distance": [0.0], "Speed": [0.0], "Throttle": [0.0]})
    assert telemetry.segment_deltas(vacio, vacio) == {}


def test_slug_seguro_para_nombre_de_fichero():
    assert telemetry.safe_slug("2024 Monza R (VER vs NOR)") == "2024_Monza_R_VER_vs_NOR"
    assert "/" not in telemetry.safe_slug("a/b\\c")


# --------------------------------------------------------------------------- #
# Estrategia: la decision de parar
# --------------------------------------------------------------------------- #

def _preparar(monkeypatch, degradacion, vueltas_restantes=20, laps_on=15):
    monkeypatch.setattr(strategy_mod.telemetry, "load_session", lambda *a, **k: FakeSession())
    monkeypatch.setattr(strategy_mod.telemetry, "resolve_driver", lambda s, n: "VER")
    monkeypatch.setattr(
        strategy_mod.telemetry,
        "stint_degradation",
        lambda *a, **k: {
            "stints": {
                "stint_1": {
                    "compound": "MEDIUM",
                    "laps": laps_on,
                    "tyre_degradation_s_per_lap": degradacion,
                }
            }
        },
    )
    monkeypatch.setattr(
        strategy_mod, "estimate_laps_remaining", lambda s, total=None, at_lap=None: vueltas_restantes
    )


def test_recomienda_parar_cuando_la_degradacion_supera_el_coste(monkeypatch):
    # 0,2 s/vuelta x 20 vueltas = 4 s... y el coste de parar son 22 s -> NO compensa.
    _preparar(monkeypatch, degradacion=0.2)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert decision["recommend_pit"] is False
    assert decision["time_lost_if_stay_s"] == pytest.approx(4.0)


def test_recomienda_parar_con_degradacion_alta(monkeypatch):
    # 1,5 s/vuelta x 20 = 30 s > 22 s de coste -> compensa parar.
    _preparar(monkeypatch, degradacion=1.5)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert decision["recommend_pit"] is True
    assert decision["time_lost_if_stay_s"] > decision["pit_loss_s"]


def test_sin_datos_no_inventa_recomendacion(monkeypatch):
    _preparar(monkeypatch, degradacion=None)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert decision["recommend_pit"] is False
    assert decision["data_quality"] == "insuficiente"
    assert decision["confidence"] == 0.0
    # No se pide aprobacion humana para NO recomendar nada.
    assert decision["requires_approval"] is False


def test_sin_vueltas_restantes_no_hay_decision(monkeypatch):
    _preparar(monkeypatch, degradacion=0.5, vueltas_restantes=0)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert decision["data_quality"] == "insuficiente"


def test_pide_aprobacion_humana_si_la_confianza_es_baja(monkeypatch):
    # Un stint corto dispara el HITL: pocas vueltas = degradacion poco fiable.
    _preparar(monkeypatch, degradacion=1.2, laps_on=3)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert decision["requires_approval"] is True
    assert decision["confidence"] < 1.0


def test_el_calculo_queda_a_la_vista(monkeypatch):
    _preparar(monkeypatch, degradacion=0.7)
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER")
    # El "por que" va en la respuesta: sin esto, una recomendacion automatica es incomodidable.
    assert decision["reasoning"] and len(decision["reasoning"]) >= 4


# --------------------------------------------------------------------------- #
# Pit loss medido por circuito (Mejora nº 4)
# --------------------------------------------------------------------------- #

class FakeSessionConEvento(FakeSession):
    """Sesion falsa con el nombre del circuito, que es lo que usa el resolver del pit loss."""

    def __init__(self, location: str) -> None:
        super().__init__()
        self.event = {"Location": location}


def test_pit_loss_usa_el_valor_medido_del_circuito_y_declara_la_procedencia(monkeypatch):
    """Monza esta medido (26,55 s); un circuito sin medir cae al valor por defecto.

    La procedencia viaja con la decision: sin ella no se distingue un numero medido de uno afirmado.
    """
    _preparar(monkeypatch, degradacion=1.0)  # 1,0 x 20 vueltas = 20 s
    monkeypatch.setattr(
        strategy_mod.telemetry, "load_session", lambda *a, **k: FakeSessionConEvento("Monza")
    )
    en_monza = strategy_mod.pit_strategy(2024, "Monza", "VER")
    assert en_monza["pit_loss_s"] == pytest.approx(26.55)
    assert en_monza["pit_loss_source"] == "medido"
    assert en_monza["recommend_pit"] is False  # 20 s < 26,55 s -> no compensa

    monkeypatch.setattr(
        strategy_mod.telemetry, "load_session", lambda *a, **k: FakeSessionConEvento("Interlagos")
    )
    sin_medir = strategy_mod.pit_strategy(2024, "Interlagos", "VER")
    assert sin_medir["pit_loss_s"] == pytest.approx(strategy_mod.DEFAULT_PIT_LOSS_S)
    assert sin_medir["pit_loss_source"] == "por defecto"


def test_pit_loss_explicito_gana_al_medido(monkeypatch):
    """Si quien llama pasa un pit loss a mano, se respeta (y se dice que fue explicito)."""
    _preparar(monkeypatch, degradacion=1.0)
    monkeypatch.setattr(
        strategy_mod.telemetry, "load_session", lambda *a, **k: FakeSessionConEvento("Monza")
    )
    decision = strategy_mod.pit_strategy(2024, "Monza", "VER", pit_loss_s=19.0)
    assert decision["pit_loss_s"] == pytest.approx(19.0)
    assert decision["pit_loss_source"] == "explicito"
    assert decision["recommend_pit"] is True  # 20 s > 19 s


def test_todos_los_pit_loss_medidos_son_positivos_y_plausibles():
    for circuito, segundos in strategy_mod.PIT_LOSS_POR_CIRCUITO_S.items():
        assert 15.0 < segundos < 40.0, f"{circuito}: {segundos} s no es plausible"


# --------------------------------------------------------------------------- #
# Analisis situado en una vuelta concreta (carrera historica)
# --------------------------------------------------------------------------- #

class _SesionTerminada:
    """Sesion ya disputada: 53 vueltas totales, la ultima completada es la 53."""

    total_laps = 53
    laps = pd.DataFrame({"LapNumber": [1, 2, 53]})


def test_vueltas_restantes_desde_una_vuelta():
    """En una carrera terminada no quedan vueltas; hay que situarse en un momento dado."""
    assert strategy_mod.estimate_laps_remaining(_SesionTerminada(), at_lap=40) == 13
    assert strategy_mod.estimate_laps_remaining(_SesionTerminada()) == 0


def test_vueltas_restantes_sin_dato_no_se_inventan():
    class SinTotal:
        total_laps = None
        laps = pd.DataFrame({"LapNumber": [1]})

    assert strategy_mod.estimate_laps_remaining(SinTotal()) == 0


@pytest.mark.parametrize(
    "texto,esperado",
    [
        ("en la vuelta 40 merecia la pena parar?", 40),
        ("lap 30", 30),
        ("que paso en la vuelta #12?", 12),
        ("merece la pena parar?", None),
    ],
)
def test_extraer_vuelta_de_la_pregunta(texto, esperado):
    from src.project2_race_engineer.graph import extract_lap

    assert extract_lap(texto) == esperado


# --------------------------------------------------------------------------- #
# HITL: el grafo se para, pide aprobacion y reanuda
# --------------------------------------------------------------------------- #

def test_hitl_para_el_grafo_y_reanuda_con_la_decision_humana(monkeypatch, tmp_path):
    """Verifica el mecanismo completo: interrupt -> Command(resume) -> estado actualizado.

    Se monta un grafo minimo con el nodo de estrategia REAL (no una copia): asi el test cubre el
    codigo que se usa en produccion, no una maqueta.
    """
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command

    import src.project2_race_engineer.graph as graph_mod

    # Se fuerza una situacion de baja confianza; lo que se prueba aqui es el MECANISMO, no el
    # criterio (ese ya se prueba arriba).
    monkeypatch.setattr(
        graph_mod,
        "pit_strategy",
        lambda *a, **k: {
            "driver": "VER",
            "compound": "HARD",
            "degradation_s_per_lap": 0.3,
            "laps_on_tyre": 3,
            "laps_remaining": 10,
            "pit_loss_s": 22.0,
            "time_lost_if_stay_s": 3.0,
            "time_lost_if_pit_s": 22.0,
            "recommend_pit": False,
            "confidence": 0.4,
            "reasoning": ["datos pobres"],
            "requires_approval": True,
            "data_quality": "limitada",
        },
    )
    # Sin sesion real: el test no debe depender de la cache de FastF1.
    monkeypatch.setattr(graph_mod.telemetry, "load_session", lambda *a, **k: _SesionFalsa())

    grafo = StateGraph(graph_mod.RaceEngineerState)
    grafo.add_node("strategy", graph_mod.strategy_node)
    grafo.add_edge(START, "strategy")
    grafo.add_edge("strategy", END)
    conexion = sqlite3.connect(str(tmp_path / "checkpoints.sqlite"), check_same_thread=False)
    app = grafo.compile(checkpointer=SqliteSaver(conexion))

    config = {"configurable": {"thread_id": "hitl-test"}}
    parado = app.invoke(
        {
            "messages": [HumanMessage(content="Merece la pena que VER pare ahora?")],
            "current_session": {"year": 2024, "gp": "Monza", "session": "R"},
            "active_drivers": ["VER"],
            "last_driver": "VER",
        },
        config=config,
    )

    # 1) El grafo se ha parado y ha dejado la pregunta pendiente.
    assert parado.get("__interrupt__"), "el grafo deberia haberse interrumpido"
    pendiente = parado["__interrupt__"][0].value
    assert pendiente["type"] == "pit_approval"
    assert pendiente["recommendation"] is False

    # 2) El humano aprueba: el grafo reanuda y su decision MANDA sobre el calculo.
    reanudado = app.invoke(Command(resume={"decision": "approve"}), config=config)
    assert reanudado["approval"]["decision"] == "approve"
    assert reanudado["strategy"]["recommend_pit"] is True
    assert reanudado["strategy"]["human_override"] is True


class _SesionFalsa:
    """Sesion minima para `find_driver_in_text` sin tocar FastF1."""

    drivers = ["1"]

    def get_driver(self, clave):
        return {
            "Abbreviation": "VER",
            "FullName": "Max Verstappen",
            "LastName": "Verstappen",
            "BroadcastName": "M VERSTAPPEN",
        }


# --------------------------------------------------------------------------- #
# Grafo
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "pregunta,intencion",
    [
        ("Compara la vuelta rapida de Verstappen y Norris", "telemetry"),
        ("Que dice el articulo B1.6.3 del reglamento?", "regulations"),
        ("Cuando deberia parar en boxes?", "strategy"),
        ("Hola, buenos dias", "chat"),
    ],
)
def test_router_por_palabras_clave(pregunta, intencion):
    """Respaldo deterministico del router: si el LLM falla, el agente no se queda mudo."""
    assert heuristic_intent(pregunta) == intencion


def test_rutas_del_router():
    assert route_after_router({"intent": "telemetry"}) == "telemetry"
    assert route_after_router({"intent": "regulations"}) == "regulations"
    assert route_after_router({"intent": "strategy"}) == "strategy"
    # Cualquier otra cosa (chat, o un intent desconocido) va directa al sintetizador.
    assert route_after_router({"intent": "chat"}) == "synthesizer"
    assert route_after_router({}) == "synthesizer"


def test_el_grafo_compila_con_los_nodos_esperados():
    grafo = build_graph()
    nodos = set(grafo.get_graph().nodes)
    for esperado in ("router", "telemetry", "telemetry_tools", "regulations", "strategy", "synthesizer"):
        assert esperado in nodos


def test_extrae_contexto_de_las_herramientas():
    """El nodo de herramientas convierte su salida en memoria de la conversacion."""
    estado = {
        "messages": [HumanMessage(content="hola")],
    }
    salida_herramienta = json.dumps(
        {
            "event": "Italian Grand Prix",
            "year": 2024,
            "session": "R",
            "laps": {"VER": {}, "NOR": {}},
            "plot_path": "data/outputs/telemetry/x.png",
        }
    )
    # Se sustituye el ToolNode real para no llamar a FastF1.
    import src.project2_race_engineer.graph as graph_mod

    class FakeToolNode:
        def invoke(self, state):
            return {"messages": [ToolMessage(content=salida_herramienta, tool_call_id="1")]}

    original = graph_mod._telemetry_tool_node
    graph_mod._telemetry_tool_node = FakeToolNode()
    try:
        actualizacion = telemetry_tools_node(estado)
    finally:
        graph_mod._telemetry_tool_node = original

    assert actualizacion["current_session"]["gp"] == "Italian Grand Prix"
    assert actualizacion["active_drivers"] == ["NOR", "VER"]
    assert actualizacion["plots_generated"] == ["data/outputs/telemetry/x.png"]


def test_tool_message_con_error_no_contamina_el_estado():
    import src.project2_race_engineer.graph as graph_mod

    class FakeToolNode:
        def invoke(self, state):
            return {"messages": [ToolMessage(content=json.dumps({"error": "GP inexistente"}), tool_call_id="1")]}

    original = graph_mod._telemetry_tool_node
    graph_mod._telemetry_tool_node = FakeToolNode()
    try:
        actualizacion = telemetry_tools_node({"messages": [AIMessage(content="x")]})
    finally:
        graph_mod._telemetry_tool_node = original

    assert "current_session" not in actualizacion
    assert actualizacion["messages"]


# --------------------------------------------------------------------------- #
# P1.8: conversacion multi-turno guionizada (memoria entre turnos)
# --------------------------------------------------------------------------- #

def test_conversacion_multiturno_guionizada_conserva_sesion_y_pilotos(tmp_path, monkeypatch):
    """Dos turnos encadenados: el segundo hereda GP y pilotos del primero sin repetirlos.

    Se sustituye SOLO el LLM (router, agente y sintetizador) y el ToolNode real por un guion fijo;
    el grafo, el checkpointer SQLite, el router por palabras clave de respaldo, el nodo de tools y
    la ventana de historial son los de produccion.
    """
    import sqlite3

    from langchain_core.messages import SystemMessage
    from langgraph.checkpoint.sqlite import SqliteSaver

    import src.project2_race_engineer.graph as graph_mod

    class FakeToolNode:
        def invoke(self, state):
            return {
                "messages": [
                    ToolMessage(
                        content=json.dumps(
                            {
                                "event": "Italian Grand Prix",
                                "year": 2024,
                                "session": "R",
                                "laps": {"VER": {}, "NOR": {}},
                                "plot_path": "data/outputs/telemetry/x.png",
                            }
                        ),
                        tool_call_id="call-1",
                    )
                ]
            }

    vistos: list[list] = []

    class BoundModel:
        def invoke(self, mensajes):
            vistos.append(list(mensajes))
            if not any(isinstance(m, ToolMessage) for m in mensajes):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "compare_telemetry",
                            "args": {"year": 2024, "gp": "Monza", "session": "R",
                                     "driver_1": "VER", "driver_2": "NOR"},
                            "id": "call-1",
                        }
                    ],
                )
            return AIMessage(content="Datos de comparativa listos.")

    class RouterStructured:
        def invoke(self, mensajes):
            texto = next(
                (m.content for m in reversed(mensajes) if isinstance(m, HumanMessage)), ""
            )
            return graph_mod.Route(intent=heuristic_intent(str(texto)), reason="fake")

    class RouterModel:
        def with_structured_output(self, cls):
            return RouterStructured()

    class AgentModel:
        def bind_tools(self, tools):
            return BoundModel()

        def invoke(self, mensajes):
            return AIMessage(content="Respuesta final guionizada.")

    def fake_llm(role="agent", **kwargs):
        return RouterModel() if role == "router" else AgentModel()

    monkeypatch.setattr(graph_mod, "_llm", fake_llm)
    monkeypatch.setattr(graph_mod, "_telemetry_tool_node", FakeToolNode())
    checkpointer = SqliteSaver(sqlite3.connect(str(tmp_path / "multiturno.sqlite"), check_same_thread=False))
    grafo = graph_mod.build_graph(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "multiturno-test"}, "recursion_limit": 20}

    primero = grafo.invoke(
        {"messages": [HumanMessage(content="Compara la vuelta rapida de Verstappen y Norris en Monza 2024")]},
        config=config,
    )
    assert primero["intent"] == "telemetry"
    assert primero["current_session"] == {"year": 2024, "gp": "Italian Grand Prix", "session": "R"}
    assert primero["active_drivers"] == ["NOR", "VER"]
    assert primero["messages"][-1].content == "Respuesta final guionizada."
    assert len(vistos) == 2  # peticion de tool + respuesta tras el ToolMessage

    segundo = grafo.invoke(
        {"messages": [HumanMessage(content="¿Y en el segundo sector quien fue mas rapido?")]},
        config=config,
    )
    assert segundo["intent"] == "telemetry"
    assert segundo["current_session"] == primero["current_session"]
    assert segundo["active_drivers"] == ["NOR", "VER"]
    assert segundo["messages"][-1].content == "Respuesta final guionizada."
    # El segundo turno del agente recibe la sesion y los pilotos que dejo el primero.
    contexto = "\n".join(str(m.content) for m in vistos[-1] if isinstance(m, SystemMessage))
    assert "Session in play: 2024 Italian Grand Prix R" in contexto
    assert "Drivers in play: NOR, VER" in contexto
