"""Configuracion del Proyecto 2 (F1 Race Engineer): rutas y modelos en un solo sitio.

Existe por el mismo motivo que en el Proyecto 1: cuando varias capas (telemetria, herramientas,
grafo, API) necesitan las mismas rutas, centralizarlas evita imports circulares y rutas duplicadas.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]

load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "f1_cache"
PLOTS_DIR = DATA_DIR / "outputs" / "telemetry"
OUT_DIR = DATA_DIR / "outputs"
THREADS_DB = DATA_DIR / "threads.sqlite"  # memoria conversacional por thread_id (Hito 2.3)
AGENT_STATE_DIR = DATA_DIR / "agent_state"

# --------------------------------------------------------------------------- #
# Modelo del agente
# --------------------------------------------------------------------------- #
# El agente razona y decide que herramienta llamar; la respuesta final la redacta el mismo modelo.
# Se usa un modelo con buen soporte de tool-calling (los de razonamiento puro se enredan con el
# formato de tools y con `parallel_tool_calls`).
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
DEFAULT_AGENT_MODEL = os.getenv("AGENT_LLM_MODEL", "openai/gpt-oss-120b")
DEFAULT_AGENT_TEMPERATURE = float(os.getenv("AGENT_TEMPERATURE", "0"))

# Umbrales de negocio del Hito 2.4 (HITL). Viven aqui para poder ajustarlos sin tocar la logica.
STRATEGY_CONFIDENCE_THRESHOLD = float(os.getenv("STRATEGY_CONFIDENCE_THRESHOLD", "0.7"))
SAFETY_CAR_PIT_LOSS_S = float(os.getenv("SAFETY_CAR_PIT_LOSS_S", "20.0"))

# P0.5 - presupuesto de contexto, pasos y tiempo del agente.
# Ventana de mensajes que se envia al LLM (el estado persistido sigue completo para memoria/HITL):
# ultimos N turnos de usuario y un tope de caracteres; se recorta por turnos completos para no
# romper pares AI-tool_call / ToolMessage.
AGENT_HISTORY_MAX_TURNS = int(os.getenv("AGENT_HISTORY_MAX_TURNS", "4"))
AGENT_HISTORY_MAX_CHARS = int(os.getenv("AGENT_HISTORY_MAX_CHARS", "12000"))
# Limite de pasos del grafo por invocacion (router, tools, synthesizer...). Evita bucles ReAct
# infinitos; el SDK por defecto es 25 y aqui se deja explicito y configurable.
AGENT_RECURSION_LIMIT = int(os.getenv("AGENT_RECURSION_LIMIT", "20"))
# Timeout de cada llamada al LLM y timeout total por peticion HTTP (lo aplica el gateway/API).
AGENT_LLM_TIMEOUT_S = float(os.getenv("AGENT_LLM_TIMEOUT_S", "45"))


def ensure_dirs() -> None:
    """Crea los directorios de trabajo. Idempotente."""
    for directorio in (CACHE_DIR, PLOTS_DIR, OUT_DIR, AGENT_STATE_DIR):
        directorio.mkdir(parents=True, exist_ok=True)
