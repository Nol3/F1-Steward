"""Configuracion compartida del paquete.

Existe para no duplicar rutas y constantes entre modulos, y para evitar imports circulares
(rag_chain importa QueryTranslator, y QueryTranslator necesita el endpoint del proveedor).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]

# Se carga aqui, y no en cada modulo, para que el .env este disponible sin depender del orden
# de imports (un modulo que se importe antes de que se llame a load_dotenv vera el entorno vacio).
load_dotenv(ROOT / ".env")

# Groq expone una API compatible con la de OpenAI: no hace falta un SDK aparte.
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Modelo de generacion de respuestas y modelo economico para juzgar/traducir.
# Se leen del entorno para poder cambiarlos sin tocar codigo.
DEFAULT_LLM_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
DEFAULT_EVAL_MODEL = os.getenv("EVAL_LLM_MODEL", "openai/gpt-oss-20b")

# LangSmith tiene DOS nubes independientes y una clave de una region contra el endpoint de la
# otra devuelve 403 Forbidden (que parece "clave invalida" y no lo es). Centralizado aqui para
# que no haya que recordarlo en cada modulo.
LANGSMITH_HOSTS = {
    "US": "https://api.smith.langchain.com",
    "EU": "https://eu.api.smith.langchain.com",
}
LANGSMITH_DEFAULT_HOST = os.getenv("LANGCHAIN_ENDPOINT", LANGSMITH_HOSTS["US"]).rstrip("/")

# Los modelos de razonamiento (gpt-oss) gastan tokens pensando: hay que dejar margen o
# devuelven contenido vacio con la llamada en 200 OK.
DEFAULT_MAX_TOKENS = 1800
