"""Hito 2.4 (calculo) - Estrategia de parada en boxes, en codigo determinista.

Por que esto no lo decide el LLM
--------------------------------
Decidir si merece la pena parar es una comparacion de dos numeros: el tiempo que se pierde en
boxes frente al tiempo que se gana con neumatico nuevo en las vueltas restantes. Eso es aritmetica,
y la aritmetica se hace en Python: es reproducible, testeable y auditable.

El LLM entra **despues**, para explicar la recomendacion y para negociar la aprobacion humana.
Tambien entra en un punto concreto: valorar si el contexto (lluvia, safety car) cambia el resultado,
porque eso no esta en los numeros.

Regla de decision
-----------------
    si degradacion_por_vuelta x vueltas_restantes > perdida_en_boxes  ->  merece la pena parar

La "perdida en boxes" es el tiempo que se tarda en entrar, parar y salir menos lo que se tarda en
pasar por la recta de boxes sin parar. Depende del circuito, y desde la Mejora nº 4 ya no se afirma:
se **mide** (21,9-26,6 s entre los circuitos medidos; ver `docs/hallazgos_pit_loss.md`). Solo cuando el
circuito no esta medido se cae al valor por defecto, y la procedencia viaja en la decision.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from src.project2_race_engineer import telemetry
from src.project2_race_engineer.config import STRATEGY_CONFIDENCE_THRESHOLD

# Perdida de tiempo en una parada, en segundos. Valor por defecto: tipico en circuitos donde la
# calle de boxes no es especialmente larga. Se usa SOLO cuando el circuito no esta medido (ver
# `pit_loss_for_session`).
DEFAULT_PIT_LOSS_S = 22.0

# Perdida MEDIDA por circuito (Mejora nº 4), en segundos. Ya no se afirma: se mide desde los datos
# con `scripts/medir_pit_loss.py`, que compara la vuelta de entrada y la de salida de cada parada con
# el ritmo limpio del propio piloto (ver `docs/hallazgos_pit_loss.md` y `data/processed/pit_loss.json`).
# Se indexa por la `Location` de FastF1 (mas estable que el nombre del GP: "United States Grand Prix"
# es Austin, pero podria ser Miami). Solo se incluyen los circuitos medidos de forma FIABLE (condiciones
# estables y muestra suficiente); un GP mojado o con muy pocas paradas se queda fuera a proposito.
PIT_LOSS_POR_CIRCUITO_S: dict[str, float] = {
    "Suzuka": 22.80,
    "Barcelona": 22.41,
    "Monza": 26.55,
    "Austin": 21.87,
    "Marina Bay": 24.06,
}


def pit_loss_for_session(session) -> tuple[float, str]:
    """(segundos, procedencia) de la perdida por parada para una sesion.

    Devuelve el valor MEDIDO del circuito si esta en `PIT_LOSS_POR_CIRCUITO_S`; si no, el valor por
    defecto. La procedencia ("medido" / "por defecto") viaja con la decision para que quede a la vista
    de donde sale el numero: sustituir un valor afirmado por uno medido no sirve si nadie puede
    distinguirlos.
    """
    try:
        location = str(session.event.get("Location") or "")
    except Exception:
        location = ""
    if location in PIT_LOSS_POR_CIRCUITO_S:
        return PIT_LOSS_POR_CIRCUITO_S[location], "medido"
    return DEFAULT_PIT_LOSS_S, "por defecto"


@dataclass
class PitDecision:
    """Recomendacion de parada, con el calculo a la vista para poder discutirlo."""

    driver: str
    compound: str
    degradation_s_per_lap: float | None
    laps_on_tyre: int
    laps_remaining: int
    pit_loss_s: float
    pit_loss_source: str
    time_lost_if_stay_s: float | None
    time_lost_if_pit_s: float
    recommend_pit: bool
    confidence: float
    reasoning: list[str]
    requires_approval: bool
    data_quality: str

    def as_dict(self) -> dict:
        return asdict(self)


def estimate_laps_remaining(session, total_laps: int | None = None, at_lap: int | None = None) -> int:
    """Vueltas que faltan desde `at_lap` (o desde el final de la sesion si no se indica).

    Ojo con el caso historico: en una carrera YA TERMINADA quedan 0 vueltas, y calcular la
    estrategia "ahora" no significa nada. Para analizar una carrera pasada hay que situarse en un
    momento concreto (`at_lap`), que es el modo de uso real de este agente (no hay telemetria en
    vivo: ver la auditoria del roadmap).
    """
    if total_laps is None:
        try:
            total_laps = int(session.total_laps) if session.total_laps else None
        except Exception:
            total_laps = None
    if not total_laps:
        # Sin dato de vueltas totales no se inventa: se devuelve 0 y la decision lo refleja.
        return 0
    if at_lap is not None:
        return max(0, int(total_laps) - int(at_lap))
    completadas = int(session.laps["LapNumber"].max()) if len(session.laps) else 0
    return max(0, total_laps - completadas)


def pit_strategy(
    year: int,
    gp: str,
    driver: str,
    session_code: str = "R",
    *,
    laps_remaining: int | None = None,
    pit_loss_s: float | None = None,
    at_lap: int | None = None,
) -> dict:
    """Evalua si merece la pena parar. Determinista y sin LLM.

    `at_lap` permite preguntar por un momento concreto de una carrera ya disputada ("en la vuelta
    40, merecia la pena parar?"), que es el caso de uso real al no haber datos en vivo.

    `pit_loss_s`: si se omite, se usa el valor MEDIDO del circuito (Mejora nº 4) y, si el circuito no
    esta medido, el valor por defecto. La procedencia viaja en la salida (`pit_loss_source`).
    """
    session = telemetry.load_session(year, gp, session_code)
    code = telemetry.resolve_driver(session, driver)
    degradacion = telemetry.stint_degradation(year, gp, code, session_code)

    if pit_loss_s is None:
        pit_loss_s, pit_loss_source = pit_loss_for_session(session)
    else:
        pit_loss_source = "explicito"

    stints = degradacion["stints"]
    if not stints:
        raise telemetry.SessionError(f"Sin datos de stints para {code}: no se puede evaluar la parada.")

    if at_lap is not None:
        # El stint que estaba en pista en ese momento, no el ultimo de la carrera.
        en_curso = [
            v for v in stints.values()
            if min(v["lap_numbers"]) <= at_lap <= max(v["lap_numbers"])
        ]
        ultimo = en_curso[0] if en_curso else stints[sorted(stints)[-1]]
    else:
        # Se evalua el stint ACTUAL (el ultimo del piloto), que es el que se esta viviendo.
        ultimo = stints[sorted(stints)[-1]]
    deg = ultimo.get("tyre_degradation_s_per_lap")
    laps_on = int(ultimo["laps"])

    if laps_remaining is not None:
        restantes = max(0, int(laps_remaining))
    else:
        restantes = estimate_laps_remaining(session, at_lap=at_lap)

    razones = [
        f"{code} lleva {laps_on} vueltas con el compuesto {ultimo['compound']}.",
        f"Degradacion estimada: {deg} s/vuelta." if deg is not None else "No hay degradacion estimable.",
        f"Vueltas restantes: {restantes}"
        + (f" (analizando desde la vuelta {at_lap})." if at_lap is not None else "."),
        f"Coste de una parada: {pit_loss_s} s.",
    ]

    if deg is None or restantes == 0:
        # Sin degradacion o sin vueltas restantes no hay decision posible: se dice, no se inventa.
        decision = PitDecision(
            driver=code,
            compound=ultimo["compound"],
            degradation_s_per_lap=deg,
            laps_on_tyre=laps_on,
            laps_remaining=restantes,
            pit_loss_s=pit_loss_s,
            pit_loss_source=pit_loss_source,
            time_lost_if_stay_s=None,
            time_lost_if_pit_s=pit_loss_s,
            recommend_pit=False,
            confidence=0.0,
            reasoning=razones + ["Faltan datos: no se emite recomendacion."],
            requires_approval=False,
            data_quality="insuficiente",
        )
        return decision.as_dict()

    perdida_si_se_queda = deg * restantes
    recomendar = perdida_si_se_queda > pit_loss_s
    razones.append(
        f"Si se queda: perderia {perdida_si_se_queda:.1f} s por degradacion. "
        f"Si para: pierde {pit_loss_s:.1f} s ahora."
    )
    razones.append(
        "Merece la pena parar." if recomendar else "Merece la pena quedarse en pista."
    )

    # Confianza: cuantos mas datos y mas estable la degradacion, mas se fia uno del calculo.
    margen = abs(perdida_si_se_queda - pit_loss_s)
    confianza = min(1.0, 0.5 + margen / max(pit_loss_s, 1.0) * 0.5)
    if laps_on < 5:
        confianza *= 0.6  # pocas vueltas = degradacion poco fiable
        razones.append("Stint corto: la degradacion se estima con pocas vueltas, confianza reducida.")
    calidad = "buena" if (deg is not None and laps_on >= 5 and restantes > 3) else "limitada"

    decision = PitDecision(
        driver=code,
        compound=ultimo["compound"],
        degradation_s_per_lap=deg,
        laps_on_tyre=laps_on,
        laps_remaining=restantes,
        pit_loss_s=pit_loss_s,
        pit_loss_source=pit_loss_source,
        time_lost_if_stay_s=round(perdida_si_se_queda, 2),
        time_lost_if_pit_s=pit_loss_s,
        recommend_pit=recomendar,
        confidence=round(confianza, 2),
        reasoning=razones,
        # HITL: si la decision no es clara o el dato es pobre, decide una persona (Hito 2.4).
        requires_approval=confianza < STRATEGY_CONFIDENCE_THRESHOLD or calidad != "buena",
        data_quality=calidad,
    )
    return decision.as_dict()
