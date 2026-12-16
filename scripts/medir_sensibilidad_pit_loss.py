"""Mejora nº 4 (2a parte) - cuanto MUEVE el pit loss la recomendacion de parada.

Por que existe
--------------
`README.md` y `docs/roadmap.md` afirman que el pit loss "es el parametro que mas mueve el resultado
de la estrategia". Eso tambien es una afirmacion, y por tanto hay que medirla, no repetirla.

Que mide
--------
Barre escenarios REALES a lo largo de cada carrera: por cada GP y cada piloto, se evalua la
recomendacion en muchas vueltas (de la 3 a la penultima, cada 3), no solo en el momento de la
parada. Situar el escenario SOLO en la vuelta de la parada sesga el resultado hacia "quedarse"
(quedan pocas vueltas) y esconderia la sensibilidad real.

Para cada escenario se recalcula la recomendacion con tres valores de pit loss: 20, 22 y 24 s (el 22
por defecto, +/-2 s). Se cuenta en cuantos escenarios cambia la recomendacion (parar/quedarse).

Usa la MISMA funcion que el agente (`strategy.pit_strategy`), no una copia de la regla: si la logica
cambia, esta medicion cambia con ella y no puede quedarse obsoleta en silencio.

Es deterministico y no gasta LLM. Depende de la cache local de FastF1 (los GP de `pit_loss.json`).

Uso
---
    uv run python scripts/medir_sensibilidad_pit_loss.py
    uv run python scripts/medir_sensibilidad_pit_loss.py --json
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.project2_race_engineer import strategy, telemetry  # noqa: E402

# `pit_strategy` carga la sesion con la telemetria de coche (1000+ vueltas x 8 canales) que la
# decision NUNCA usa: la recomendacion solo mira tiempos de vuelta de `session.laps`. Cargarla hace
# que el barrido tarde minutos. Se fuerza la carga sin telemetria (misma informacion, sin el coste).
# No se toca la logica de decision: se sigue llamando a `strategy.pit_strategy`.
_cargar_sesion = telemetry.load_session


def _cargar_sin_telemetria(year, gp, session_code="R", *, telemetry=True):  # noqa: ARG001
    return _cargar_sesion(year, gp, session_code, telemetry=False)


telemetry.load_session = _cargar_sin_telemetria

ENTRADA = ROOT / "data" / "processed" / "pit_loss.json"
OUT = ROOT / "data" / "processed" / "pit_loss_sensibilidad.json"

VALORES_S = [20.0, 22.0, 24.0]  # 22 por defecto, +/-2 s
PASO_VUELTAS = 3  # se evalua cada 3 vueltas para no multiplicar llamadas sin ganar informacion


def _pilotos_y_total(year: int, gp: str) -> tuple[list[str], int]:
    session = telemetry.load_session(year, gp, "R", telemetry=False)
    laps = session.laps
    if laps is None or laps.empty:
        return [], 0
    total = (
        int(session.total_laps)
        if getattr(session, "total_laps", None)
        else int(laps["LapNumber"].max())
    )
    return sorted(laps["Driver"].dropna().unique().tolist()), total


def medir() -> dict:
    circuitos = json.loads(ENTRADA.read_text(encoding="utf-8"))["circuitos"]
    filas: list[dict] = []

    for c in circuitos:
        if c.get("perdida_mediana_s") is None:
            continue
        year, gp = int(c["year"]), c["gp"]
        try:
            pilotos, total = _pilotos_y_total(year, gp)
        except Exception as exc:
            filas.append({"year": year, "gp": gp, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if total < 6:
            continue

        for code in pilotos:
            for at_lap in range(3, total, PASO_VUELTAS):
                recs: dict[float, bool | None] = {}
                stay: float | None = None
                deg: float | None = None
                restantes: int | None = None
                for pl in VALORES_S:
                    try:
                        d = strategy.pit_strategy(year, gp, code, "R", at_lap=at_lap, pit_loss_s=pl)
                    except Exception:
                        recs[pl] = None
                        continue
                    if d["data_quality"] == "insuficiente":
                        recs[pl] = None
                        continue
                    recs[pl] = bool(d["recommend_pit"])
                    if pl == 22.0:
                        stay = d["time_lost_if_stay_s"]
                        deg = d["degradation_s_per_lap"]
                        restantes = d["laps_remaining"]
                validos = {k: v for k, v in recs.items() if v is not None}
                if len(validos) < len(VALORES_S):
                    continue
                filas.append(
                    {
                        "year": year,
                        "gp": gp,
                        "driver": code,
                        "at_lap": at_lap,
                        "deg_s_per_lap": deg,
                        "laps_remaining": restantes,
                        "time_lost_if_stay_s": stay,
                        "rec_20": recs[20.0],
                        "rec_22": recs[22.0],
                        "rec_24": recs[24.0],
                        "cambia": len(set(validos.values())) > 1,
                    }
                )

    total_n = len(filas)
    cambian = sum(1 for f in filas if f.get("cambia"))
    flips_20_22 = sum(1 for f in filas if f["rec_20"] != f["rec_22"])
    flips_22_24 = sum(1 for f in filas if f["rec_24"] != f["rec_22"])
    recomiendan_22 = sum(1 for f in filas if f["rec_22"])
    stays = sorted(f["time_lost_if_stay_s"] for f in filas if f["time_lost_if_stay_s"] is not None)

    def pct_corte(p: int) -> float | None:
        if not stays:
            return None
        return round(float(statistics.quantiles(stays, n=100)[p - 1]), 2)

    return {
        "valores_probados_s": VALORES_S,
        "total_escenarios": total_n,
        "escenarios_que_cambian": cambian,
        "pct_que_cambia": round(100.0 * cambian / total_n, 2) if total_n else None,
        "flips_20_vs_22": flips_20_22,
        "flips_22_vs_24": flips_22_24,
        "escenarios_que_recomiendan_parar_con_22": recomiendan_22,
        "time_lost_if_stay_s_max": round(max(stays), 2) if stays else None,
        "time_lost_if_stay_s_p50": pct_corte(50),
        "time_lost_if_stay_s_p95": pct_corte(95),
        "umbral_a_batir_s": 22.0,
        "detalle": filas,
    }


def main() -> int:
    res = medir()
    OUT.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")

    if "--json" not in sys.argv:
        print(f"Escenarios (GP x piloto x vuelta, cada {PASO_VUELTAS} vueltas): {res['total_escenarios']}")
        print(f"Recomiendan PARAR con 22 s: {res['escenarios_que_recomiendan_parar_con_22']}")
        print(
            "Cambian la recomendacion al mover +/-2 s: "
            f"{res['escenarios_que_cambian']} ({res['pct_que_cambia']} %)"
        )
        print(f"  - flips 22 -> 20 s: {res['flips_20_vs_22']}")
        print(f"  - flips 22 -> 24 s: {res['flips_22_vs_24']}")
        print(
            "Tiempo perdido si se queda (degradacion x vueltas): "
            f"p50={res['time_lost_if_stay_s_p50']} p95={res['time_lost_if_stay_s_p95']} "
            f"max={res['time_lost_if_stay_s_max']}  (umbral a batir: 22 s)"
        )
        print(f"\nEscrito: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
