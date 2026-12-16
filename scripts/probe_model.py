"""Sondea un modelo: ¿sirve para ESTE proyecto y para que ROL?

Por que no basta con "el modelo existe"
----------------------------------------
Que un modelo aparezca en el catalogo no dice si sirve para lo que se le va a pedir. Cada rol del
proyecto exige cosas distintas, y la que mas descarta modelos es el **function calling**: sin el,
el agente de telemetria no puede llamar a ninguna herramienta.

Este script comprueba, por modelo:

  1. `catalogo`  - aparece en `GET /models` del proveedor (no gasta tokens).
  2. `chat`      - responde a una pregunta trivial.
  3. `tools`     - **devuelve una llamada a herramienta bien formada** (rol `agent`).
  4. `structured`- respeta un esquema Pydantic (rol `router`).
  5. `latencia`, `tokens` y `coste` de cada prueba.

Uso:
    uv run python scripts/probe_model.py gpt-6-luna
    uv run python scripts/probe_model.py gpt-6-luna deepseek-v4-pro qwen3.8-flash
    uv run python scripts/probe_model.py --all-cheap     # los mas baratos del catalogo
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests
from langchain_core.tools import tool
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.common.llm import (  # noqa: E402
    PRICING_PER_MTOK,
    PROVIDERS,
    api_flavor,
    estimate_cost_usd,
    load_env,
    message_text,
)

OUT_DIR = ROOT / "data" / "outputs"

PROVEEDOR = "opencode"
# Identificador de sesion estable: OpenCode Go lo exige para enrutar.
SESION = "f1-llm-lab-probe"


@tool
def velocidad_punta(piloto: str) -> str:
    """Devuelve la velocidad punta de un piloto en la sesion indicada."""
    return json.dumps({"piloto": piloto, "max_speed_kph": 339.0})


class Clasificacion(BaseModel):
    """Esquema que debe respetar el router."""

    intencion: str = Field(description="Una de: telemetria, reglamento, estrategia.")
    motivo: str = Field(description="Motivo breve.")


def _catalogo(key: str) -> set[str]:
    base = PROVIDERS[PROVEEDOR].base_url.rstrip("/")
    resp = requests.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
    resp.raise_for_status()
    return {m["id"] for m in resp.json().get("data", []) if isinstance(m, dict)}


def _tokens(respuesta) -> tuple[int, int]:
    uso = getattr(respuesta, "usage_metadata", None) or {}
    return int(uso.get("input_tokens", 0)), int(uso.get("output_tokens", 0))


def _coste(modelo: str, entrada: int, salida: int) -> float | None:
    return estimate_cost_usd(modelo, entrada, salida)


def sondear(modelo: str, key: str, catalogo: set[str]) -> dict:
    from src.common.llm import chat_model

    resultado: dict = {"modelo": modelo, "en_catalogo": modelo in catalogo}
    if modelo not in catalogo:
        resultado["veredicto"] = "NO DISPONIBLE en este plan"
        return resultado

    entrada_total = salida_total = 0
    coste_total = 0.0

    # --- 1. Chat basico -------------------------------------------------------------------
    try:
        t0 = time.perf_counter()
        llm = chat_model("judge", model=modelo, session_id=SESION, temperature=0, max_tokens=200, timeout=90)
        respuesta = llm.invoke("Responde solo con la palabra: ok")
        latencia = time.perf_counter() - t0
        entrada, salida = _tokens(respuesta)
        entrada_total += entrada
        salida_total += salida
        texto = message_text(respuesta).strip()
        resultado["chat"] = {
            "ok": bool(texto),
            "latencia_s": round(latencia, 2),
            "respuesta": texto[:60],
            "tokens_in": entrada,
            "tokens_out": salida,
        }
    except Exception as exc:
        resultado["chat"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:150]}"}
        resultado["veredicto"] = "NO SIRVE: falla el chat basico"
        return resultado

    # --- 2. Function calling (el requisito que mas modelos descarta) ------------------------
    try:
        t0 = time.perf_counter()
        llm_tools = chat_model("agent", model=modelo, session_id=SESION, temperature=0, max_tokens=2000, timeout=90)
        con_tools = llm_tools.bind_tools([velocidad_punta])
        respuesta = con_tools.invoke(
            "Usa la herramienta velocidad_punta para saber la velocidad de VER."
        )
        latencia = time.perf_counter() - t0
        entrada, salida = _tokens(respuesta)
        entrada_total += entrada
        salida_total += salida
        llamadas = getattr(respuesta, "tool_calls", None) or []
        nombre = llamadas[0]["name"] if llamadas else None
        args = llamadas[0].get("args") if llamadas else None
        resultado["tools"] = {
            "ok": bool(llamadas),
            "latencia_s": round(latencia, 2),
            "herramienta": nombre,
            "argumentos": args,
        }
    except Exception as exc:
        resultado["tools"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:150]}"}

    # --- 3. Salida estructurada (rol router) ----------------------------------------------
    try:
        t0 = time.perf_counter()
        # Presupuesto generoso: los modelos de RAZONAMIENTO se gastan los tokens pensando y con un
        # limite corto fallan por longitud ("Could not parse response content as the length limit
        # was reached"), lo que parecia un problema del modelo y era de la prueba.
        llm_router = chat_model("router", model=modelo, session_id=SESION, temperature=0, max_tokens=2500, timeout=90)
        respuesta = llm_router.with_structured_output(Clasificacion).invoke(
            "Compara la vuelta rapida de Verstappen y Norris en Monza"
        )
        latencia = time.perf_counter() - t0
        resultado["structured"] = {
            "ok": isinstance(respuesta, Clasificacion),
            "latencia_s": round(latencia, 2),
            "intencion": getattr(respuesta, "intencion", None),
        }
    except Exception as exc:
        resultado["structured"] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:150]}"}

    # --- 4. Veredicto por rol --------------------------------------------------------------
    roles = []
    if resultado["chat"]["ok"]:
        roles += ["judge", "translation"]  # solo necesitan responder texto
    if resultado.get("tools", {}).get("ok"):
        roles.append("agent")  # imprescindible para llamar a las herramientas de FastF1
    if resultado.get("structured", {}).get("ok"):
        roles.append("router")
    if resultado["chat"]["ok"]:
        roles.append("rag_answer")

    coste_total = _coste(modelo, entrada_total, salida_total)
    resultado["roles_aptos"] = roles
    resultado["tokens_totales"] = {"in": entrada_total, "out": salida_total}
    resultado["coste_sonda_usd"] = coste_total
    resultado["precio_por_mtok"] = PRICING_PER_MTOK.get(modelo)
    if not resultado.get("tools", {}).get("ok"):
        resultado["veredicto"] = "SIRVE para texto, pero NO para el agente (sin function calling)"
    elif not resultado.get("structured", {}).get("ok"):
        resultado["veredicto"] = "SIRVE para agente y texto; el router necesitara otro modelo"
    else:
        resultado["veredicto"] = "APTO para todos los roles"
    return resultado


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modelos", nargs="*", help="modelos a sondear")
    parser.add_argument("--all-cheap", action="store_true", help="sonda los mas baratos del catalogo")
    args = parser.parse_args()

    # Cargar el .env ANTES de leer la clave: `src.common.llm` solo lo carga al resolver, y este
    # script lee la variable directamente. Sin esto decia "falta la clave" teniendola puesta.
    load_env()

    key = (os.environ.get(PROVIDERS[PROVEEDOR].key_env, "") or "").strip()
    if not key:
        print(
            f"FALTA {PROVIDERS[PROVEEDOR].key_env}.\n"
            f"Añadela a F1/.env (el asistente no maneja claves) y vuelve a ejecutar.\n"
            f"Sin clave solo puedo comprobar el catalogo, no que el modelo responda."
        )
        return 1
    try:
        catalogo = _catalogo(key)
    except Exception as exc:
        print(f"No se pudo leer el catalogo: {type(exc).__name__}: {exc}")
        return 1

    modelos = list(args.modelos)
    if args.all_cheap:
        baratos = sorted(
            (m for m in catalogo if m in PRICING_PER_MTOK),
            key=lambda m: PRICING_PER_MTOK[m]["input"] + PRICING_PER_MTOK[m]["output"],
        )
        modelos += [m for m in baratos[:6] if m not in modelos]
    if not modelos:
        parser.error("indica al menos un modelo, o usa --all-cheap")

    print(f"Catalogo de {PROVEEDOR}: {len(catalogo)} modelos\n")
    resultados = []
    for modelo in modelos:
        print(f"--- {modelo} ---")
        print(f"  endpoint    : {api_flavor(modelo, PROVEEDOR)}")
        r = sondear(modelo, key, catalogo)
        resultados.append(r)
        print(f"  en catalogo : {r['en_catalogo']}")
        if "chat" in r:
            print(f"  chat        : {'OK' if r['chat']['ok'] else 'FALLA'} "
                  f"{r['chat'].get('latencia_s', '')}s {r['chat'].get('respuesta', r['chat'].get('error', ''))}")
        if "tools" in r:
            print(f"  tools       : {'OK' if r['tools']['ok'] else 'FALLA'} "
                  f"{r['tools'].get('herramienta', '')} {r['tools'].get('error', '')}")
        if "structured" in r:
            print(f"  structured  : {'OK' if r['structured']['ok'] else 'FALLA'} "
                  f"{r['structured'].get('intencion', '')} {r['structured'].get('error', '')}")
        if "roles_aptos" in r:
            print(f"  roles aptos : {', '.join(r['roles_aptos'])}")
            print(f"  coste sonda : ${r['coste_sonda_usd']}")
        print(f"  VEREDICTO   : {r.get('veredicto', '-')}\n")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    salida = OUT_DIR / "probe_modelos.json"
    salida.write_text(json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Informe: {salida.relative_to(ROOT)}")

    aptos = [r["modelo"] for r in resultados if "agent" in r.get("roles_aptos", [])]
    print(f"\nAptos para el AGENTE (function calling OK): {', '.join(aptos) or 'ninguno'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
