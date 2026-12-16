"""Hito 2.1 - Las herramientas que el agente puede llamar.

Por que herramientas con `@tool` y no "codegen" (que el LLM escriba y ejecute pandas)
-------------------------------------------------------------------------------------
La tentacion es dejar que el modelo genere codigo Python y ejecutarlo. Es una mala idea aqui:

- **Seguridad**: ejecutar codigo generado por un modelo sobre el equipo del usuario.
- **Testabilidad**: no se puede escribir un test para "el codigo que el modelo escriba manana".
- **Trazabilidad**: en Langfuse se ve *que* herramienta se llamo con *que* argumentos. Con codegen
  solo ves un bloque de texto que quiza funciono.
- **Fiabilidad**: un `@tool` con schema Pydantic valida los argumentos ANTES de ejecutar. El
  modelo no puede inventarse un parametro que no existe.

Contrato importante para el modelo: **cada herramienta devuelve agregados y rutas de ficheros,
nunca datos crudos**. Una vuelta de telemetria son ~700 filas; eso no entra en un prompt, ni hace
falta que entre.
"""

from __future__ import annotations

import json

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.project2_race_engineer import telemetry
from src.project2_race_engineer.telemetry import SessionError


def _error(exc: Exception) -> str:
    """Devuelve el error como texto para el modelo, no como excepcion.

    Un fallo esperado (GP inexistente, piloto mal escrito) no debe reventar el grafo: el agente
    tiene que leer el motivo y poder corregir en el siguiente intento.
    """
    return json.dumps({"error": str(exc)}, ensure_ascii=False)


def _ok(datos: dict) -> str:
    return json.dumps(datos, ensure_ascii=False, default=str)


# --------------------------------------------------------------------------- #
# Schemas (lo que valida el runtime de LangChain antes de ejecutar)
# --------------------------------------------------------------------------- #

SESSION_FIELD = Field(
    default="R",
    description=(
        "Session code: R (race), Q (qualifying), FP1, FP2, FP3, S (sprint), SQ (sprint qualifying)."
    ),
)


class CompareTelemetryInput(BaseModel):
    year: int = Field(description="Season year, e.g. 2024.")
    gp: str = Field(description="Grand Prix name or official code, e.g. 'Monza', 'Italian GP', 'Silverstone'.")
    session: str = SESSION_FIELD
    driver_1: str = Field(description="First driver: 3-letter code ('VER') or full name ('Verstappen').")
    driver_2: str = Field(description="Second driver to compare against driver_1.")


class StintDegradationInput(BaseModel):
    year: int = Field(description="Season year, e.g. 2024.")
    gp: str = Field(description="Grand Prix name, e.g. 'Monza'.")
    driver: str = Field(description="Driver: 3-letter code ('VER') or full name ('Verstappen').")
    session: str = SESSION_FIELD


class SessionResultsInput(BaseModel):
    year: int = Field(description="Season year, e.g. 2024.")
    gp: str = Field(description="Grand Prix name, e.g. 'Monza'.")
    session: str = SESSION_FIELD
    limit: int = Field(default=20, description="Maximum number of classified entries to return.")


class ListDriversInput(BaseModel):
    year: int = Field(description="Season year, e.g. 2024.")
    gp: str = Field(description="Grand Prix name, e.g. 'Monza'.")
    session: str = SESSION_FIELD


# --------------------------------------------------------------------------- #
# Herramientas
# --------------------------------------------------------------------------- #

@tool("compare_telemetry", args_schema=CompareTelemetryInput)
def compare_telemetry_tool(
    year: int, gp: str, session: str = "R", driver_1: str = "", driver_2: str = ""
) -> str:
    """Compare two drivers' fastest laps: lap times, speed/throttle/brake aggregates and the
    differences per third of the lap. Also generates a PNG chart and returns its path.

    Use this to explain where one driver gains or loses time (braking later, more full throttle,
    higher top speed). Raw telemetry is NOT returned: only compact aggregates plus the chart path.
    """
    try:
        return _ok(telemetry.compare_telemetry(year, gp, session, driver_1, driver_2))
    except SessionError as exc:
        return _error(exc)
    except Exception as exc:  # fallo inesperado de FastF1: se informa, no se oculta
        return _error(RuntimeError(f"compare_telemetry fallo: {type(exc).__name__}: {exc}"))


@tool("get_stint_degradation", args_schema=StintDegradationInput)
def get_stint_degradation_tool(year: int, gp: str, driver: str, session: str = "R") -> str:
    """Per-stint tyre degradation for one driver: lap times by compound and the average time lost
    per lap within each stint.

    Pit laps and laps under safety car / yellow flags are excluded, so the numbers describe real
    racing pace. Use this for pit strategy questions (how long a stint can last, when to stop).
    """
    try:
        return _ok(telemetry.stint_degradation(year, gp, driver, session))
    except SessionError as exc:
        return _error(exc)
    except Exception as exc:
        return _error(RuntimeError(f"get_stint_degradation fallo: {type(exc).__name__}: {exc}"))


@tool("get_session_results", args_schema=SessionResultsInput)
def get_session_results_tool(year: int, gp: str, session: str = "R", limit: int = 20) -> str:
    """Classification of a session: position, driver, team, grid position, status and points.

    Use this to answer 'who won', 'where did X finish' or to know the running order before giving
    strategy advice.
    """
    try:
        return _ok(telemetry.session_results(year, gp, session, limit))
    except SessionError as exc:
        return _error(exc)
    except Exception as exc:
        return _error(RuntimeError(f"get_session_results fallo: {type(exc).__name__}: {exc}"))


@tool("list_drivers", args_schema=ListDriversInput)
def list_drivers_tool(year: int, gp: str, session: str = "R") -> str:
    """List the drivers that took part in a session, with codes and teams.

    Call this first when a driver name is unknown or a previous call failed with 'unknown driver':
    it gives the exact codes and spellings to use.
    """
    try:
        return _ok(telemetry.list_drivers(year, gp, session))
    except SessionError as exc:
        return _error(exc)
    except Exception as exc:
        return _error(RuntimeError(f"list_drivers fallo: {type(exc).__name__}: {exc}"))


# Lista que consumira el grafo del Hito 2.2.
TELEMETRY_TOOLS = [
    compare_telemetry_tool,
    get_stint_degradation_tool,
    get_session_results_tool,
    list_drivers_tool,
]
