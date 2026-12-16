"""Evals reproducibles de P2 y P3 + panel de coste/latencia por rol (P1.7).

Salida: `docs/qa/evals_p2_p3.json` y resumen por consola.

- Router: accuracy sobre un set etiquetado de 12 preguntas. Por defecto mide el router
  deterministico de respaldo (`heuristic_intent`), que no gasta red ni tokens; con
  `--live-router` mide tambien el router LLM real (si hay claves/red).
- P2: 6 conversaciones guionizadas contra el grafo real, con LLM y ToolNode simulados:
  telemetria con tool, chat, reglamentos, HITL approve, HITL reject y multi-turno con memoria.
- P3: resumen de la evaluacion de 9 clips (snapshot `docs/qa/evaluacion_steward_n9.json`).
- Coste/latencia por rol: lee `docs/qa/costes_roles.json` (medido con `scripts/qa/medir_roles.py`).

    uv run python scripts/qa/evaluar_p2_p3.py
    uv run python scripts/qa/evaluar_p2_p3.py --live-router
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from src.project2_race_engineer import graph as graph_mod  # noqa: E402
from src.project2_race_engineer.graph import Route, heuristic_intent  # noqa: E402

SALIDA = RAIZ / "docs" / "qa" / "evals_p2_p3.json"
P3_SNAPSHOT = RAIZ / "docs" / "qa" / "evaluacion_steward_n9.json"
COSTES = RAIZ / "docs" / "qa" / "costes_roles.json"

# --------------------------------------------------------------------------- #
# 1. Router: set etiquetado
# --------------------------------------------------------------------------- #

ROUTER_CASOS: list[tuple[str, str]] = [
    ("Compara la vuelta rapida de Verstappen y Norris en Monza 2024", "telemetry"),
    ("¿Quien tuvo mayor velocidad punta en la carrera?", "telemetry"),
    ("Dame la degradacion de neumaticos de Norris", "telemetry"),
    ("¿Que sancion se aplica por exceso de velocidad en el pit lane?", "regulations"),
    ("Cita el articulo B1.6.3 del reglamento", "regulations"),
    ("¿Es legal adelantar por fuera de la pista?", "regulations"),
    ("¿Cuando deberia parar Verstappen en boxes?", "strategy"),
    ("¿Me conviene hacer undercut a Norris?", "strategy"),
    ("¿Cuantas vueltas le quedan al neumatico duro?", "strategy"),
    ("Hola, buenos dias", "chat"),
    ("¿Quien eres?", "chat"),
    ("Gracias, hasta luego", "chat"),
]


def evaluar_router() -> dict:
    filas = []
    for pregunta, esperada in ROUTER_CASOS:
        obtenida = heuristic_intent(pregunta)
        filas.append({"question": pregunta, "expected": esperada, "heuristic": obtenida})
    aciertos = sum(1 for f in filas if f["heuristic"] == f["expected"])
    return {
        "mode": "heuristic (fallback determinista, sin red)",
        "n": len(filas),
        "accuracy": round(aciertos / len(filas), 3),
        "correct": aciertos,
        "cases": filas,
    }


def evaluar_router_live() -> dict:
    """Mide el router LLM real; si una llamada falla devuelve error y no cuenta ese caso."""
    filas = []
    for pregunta, esperada in ROUTER_CASOS:
        try:
            decision = graph_mod._llm("router").with_structured_output(Route).invoke(  # noqa: SLF001
                [SystemMessage(graph_mod.ROUTER_PROMPT), HumanMessage(content=pregunta)]
            )
            obtenida = decision.intent
            error = None
        except Exception as exc:  # noqa: BLE001
            obtenida = None
            error = f"{type(exc).__name__}: {str(exc)[:120]}"
        filas.append({"question": pregunta, "expected": esperada, "live": obtenida, "error": error})
    validas = [f for f in filas if f["live"] is not None]
    aciertos = sum(1 for f in validas if f["live"] == f["expected"])
    return {
        "mode": "router LLM",
        "model": getattr(graph_mod._llm("router"), "model_name", None) or None,  # noqa: SLF001
        "n": len(validas),
        "errors": len(filas) - len(validas),
        "accuracy": round(aciertos / len(validas), 3) if validas else None,
        "correct": aciertos,
        "cases": filas,
    }


# --------------------------------------------------------------------------- #
# 2. Conversaciones guionizadas de P2
# --------------------------------------------------------------------------- #

class _FakeToolNode:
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


class _FakeSteward:
    def ask(self, *args, **kwargs):
        fuente = SimpleNamespace(
            sub_article="B1.6.3",
            article="B1",
            citation="2026 FIA F1 Regulations | Seccion B | Art. B1.6.3 | p. 10",
            article_title="ORGANISATION OF A COMPETITION",
            section="B",
            page=10,
            year=2026,
            score=0.95,
            doc_id="doc-1",
            text="Any Competitor whose driver exceeds the limit will be fined.",
        )
        return SimpleNamespace(
            text=(
                "Segun el Art. B1.6.3 del Reglamento 2026, el exceso en el pit lane "
                "conlleva multa. [FUENTE 1]"
            ),
            invalid_citations=[],
            cited_articles=["B1.6.3"],
            sources=[fuente],
        )


def _calculo_estrategia(*args, **kwargs):
    return {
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
    }


class _RouterStructured:
    def __init__(self, escenario):
        self.escenario = escenario

    def invoke(self, mensajes):
        texto = next((m.content for m in reversed(mensajes) if isinstance(m, HumanMessage)), "")
        return Route(intent=heuristic_intent(str(texto)), reason="evaluador")


class _BoundAgent:
    def __init__(self, escenario, vistos):
        self.escenario = escenario
        self.vistos = vistos

    def invoke(self, mensajes):
        self.vistos.append(list(mensajes))
        if self.escenario.get("tool") and not any(isinstance(m, ToolMessage) for m in mensajes):
            self.escenario["_tool_llamada"] = True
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


class _AgentModel:
    def __init__(self, escenario, vistos):
        self.escenario = escenario
        self.vistos = vistos

    def bind_tools(self, tools):
        return _BoundAgent(self.escenario, self.vistos)

    def invoke(self, mensajes):
        return AIMessage(content=self.escenario.get("final", "Respuesta final guionizada."))


def _ejecutar_escenario(escenario: dict) -> dict:
    vistos: list[list] = []
    escenario["_tool_llamada"] = False

    def fake_llm(role="agent", **kwargs):
        if role == "router":
            return SimpleNamespace(with_structured_output=lambda cls: _RouterStructured(escenario))
        return _AgentModel(escenario, vistos)

    orig_llm = graph_mod._llm
    orig_tool = graph_mod._telemetry_tool_node
    orig_steward = graph_mod._get_steward
    orig_strategy = graph_mod.pit_strategy
    orig_load = graph_mod.telemetry.load_session
    graph_mod._llm = fake_llm
    graph_mod._telemetry_tool_node = _FakeToolNode()
    graph_mod._get_steward = lambda: _FakeSteward()
    graph_mod.pit_strategy = _calculo_estrategia
    graph_mod.telemetry.load_session = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin sesion"))
    try:
        conexion = sqlite3.connect(":memory:", check_same_thread=False)
        grafo = graph_mod.build_graph(SqliteSaver(conexion))
        config = {"configurable": {"thread_id": f"eval-{escenario['id']}"}, "recursion_limit": 20}
        entrada = {"messages": [HumanMessage(content=escenario["pregunta"])]}
        for clave in ("current_session", "active_drivers", "last_driver"):
            if escenario.get(clave) is not None:
                entrada[clave] = escenario[clave]
        estado = grafo.invoke(entrada, config=config)
        hitl_ok = None
        if escenario.get("hitl"):
            pendiente = (estado.get("__interrupt__") or [])
            if not pendiente:
                hitl_ok = False
            else:
                estado = grafo.invoke(
                    Command(resume={"decision": escenario["hitl"]}), config=config
                )
                hitl_ok = (
                    estado.get("approval", {}).get("decision") == escenario["hitl"]
                    and estado.get("strategy", {}).get("human_override") is True
                    and estado.get("strategy", {}).get("recommend_pit") is (escenario["hitl"] == "approve")
                )
        memory_ok = None
        if escenario.get("seguimiento"):
            estado2 = grafo.invoke(
                {"messages": [HumanMessage(content=escenario["seguimiento"])]}, config=config
            )
            contexto = "\n".join(str(m.content) for m in vistos[-1] if isinstance(m, SystemMessage))
            memory_ok = (
                "Session in play: 2024 Italian Grand Prix R" in contexto
                and "Drivers in play: NOR, VER" in contexto
                and estado2.get("current_session") == estado.get("current_session")
            )
        ok_intent = estado.get("intent") == escenario["expected_intent"]
        ok_tool = (escenario.get("_tool_llamada", False) == bool(escenario.get("tool")))
        ok_answer = bool(estado.get("messages"))
        ok_reg = True
        if escenario.get("expected_intent") == "regulations":
            ok_reg = "B1.6.3" in str(estado.get("regulation_answer") or "")
        success = bool(ok_intent and ok_tool and ok_answer and ok_reg
                       and (hitl_ok is not False) and (memory_ok is not False))
        return {
            "id": escenario["id"],
            "expected_intent": escenario["expected_intent"],
            "intent": estado.get("intent"),
            "intent_ok": ok_intent,
            "tool_ok": ok_tool,
            "hitl_ok": hitl_ok,
            "memory_ok": memory_ok,
            "regulations_ok": ok_reg,
            "success": success,
        }
    finally:
        graph_mod._llm = orig_llm
        graph_mod._telemetry_tool_node = orig_tool
        graph_mod._get_steward = orig_steward
        graph_mod.pit_strategy = orig_strategy
        graph_mod.telemetry.load_session = orig_load


ESCENARIOS = [
    {"id": "telemetry_tool", "pregunta": "Compara la vuelta rapida de Verstappen y Norris en Monza 2024",
     "expected_intent": "telemetry", "tool": True},
    {"id": "chat_sin_datos", "pregunta": "Hola, buenos dias", "expected_intent": "chat"},
    {"id": "regulations_cita", "pregunta": "¿Que sancion se aplica por exceso de velocidad en el pit lane?",
     "expected_intent": "regulations"},
    {"id": "strategy_hitl_approve", "pregunta": "¿Deberia parar Verstappen en boxes?",
     "expected_intent": "strategy", "hitl": "approve",
     "current_session": {"year": 2024, "gp": "Monza", "session": "R"},
     "active_drivers": ["VER"], "last_driver": "VER"},
    {"id": "strategy_hitl_reject", "pregunta": "¿Deberia parar Verstappen en boxes?",
     "expected_intent": "strategy", "hitl": "reject",
     "current_session": {"year": 2024, "gp": "Monza", "session": "R"},
     "active_drivers": ["VER"], "last_driver": "VER"},
    {"id": "multiturno_memoria", "pregunta": "Compara la vuelta rapida de Verstappen y Norris en Monza 2024",
     "expected_intent": "telemetry", "tool": True,
     "seguimiento": "¿Y en el segundo sector quien fue mas rapido?"},
]


def evaluar_p2() -> dict:
    filas = [_ejecutar_escenario(dict(e)) for e in ESCENARIOS]
    return {
        "n": len(filas),
        "success": sum(1 for f in filas if f["success"]),
        "accuracy": round(sum(1 for f in filas if f["success"]) / len(filas), 3),
        "cases": filas,
    }


# --------------------------------------------------------------------------- #
# 3. P3 y costes por rol
# --------------------------------------------------------------------------- #

def resumen_p3() -> dict | None:
    if not P3_SNAPSHOT.exists():
        return None
    datos = json.loads(P3_SNAPSHOT.read_text(encoding="utf-8"))
    casos = datos.get("casos", [])
    def _ratio(clave: str) -> dict:
        vals = [c[clave] for c in casos if c.get(clave) is not None]
        aciertos = sum(1 for v in vals if v is True)
        return {"ok": aciertos, "n": len(vals), "rate": round(aciertos / len(vals), 3) if vals else None}
    coches = [c["coches"] for c in casos if c.get("coches") is not None]
    return {
        "n": len(casos),
        "source": str(P3_SNAPSHOT.relative_to(RAIZ)),
        "deteccion": _ratio("deteccion"),
        "deteccion_estricta": _ratio("deteccion_estricta"),
        "categoria": _ratio("categoria"),
        "coches_cobertura": round(sum(coches) / len(coches), 3) if coches else None,
        "coches_n": len(coches),
        "honesto": sum(1 for c in casos if c.get("honesto")),
    }


def resumen_roles() -> dict | None:
    if not COSTES.exists():
        return None
    return json.loads(COSTES.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live-router", action="store_true", help="mide tambien el router LLM real")
    args = parser.parse_args()
    router = evaluar_router()
    p2 = evaluar_p2()
    p3 = resumen_p3()
    roles = resumen_roles()
    datos = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "router": router,
        "p2_scripted": p2,
        "p3": p3,
        "roles": roles,
    }
    if args.live_router:
        datos["router_live"] = evaluar_router_live()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Router heuristico: {router['correct']}/{router['n']} ({router['accuracy']:.0%})")
    if "router_live" in datos:
        rl = datos["router_live"]
        print(f"Router LLM: {rl['correct']}/{rl['n']} ({rl['accuracy']}) errores={rl['errors']}")
    print(f"P2 guionizado: {p2['success']}/{p2['n']} ({p2['accuracy']:.0%})")
    for f in p2["cases"]:
        print(f"   {f['id']:<24} success={f['success']} intent={f['intent']} hitl={f['hitl_ok']} mem={f['memory_ok']}")
    if p3:
        print(f"P3 n={p3['n']} deteccion={p3['deteccion']} estricta={p3['deteccion_estricta']} "
              f"categoria={p3['categoria']} coches={p3['coches_cobertura']} (n={p3['coches_n']})")
    if roles:
        linea_roles = ", ".join(
            f"{r['role']}={r['latency_ms_mean']}ms/${r['cost_usd_mean']}" for r in roles["roles"]
        )
        print("Roles:", linea_roles)
    print(f"guardado: {SALIDA.relative_to(RAIZ)}")
    return 0 if p2["success"] == p2["n"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
