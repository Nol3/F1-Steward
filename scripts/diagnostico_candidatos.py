"""Diagnostico del detector: por que produce 438 candidatos para 6 incidentes reales.

Lo que se mide
--------------
1. **Frecuencia por coche.** Si unos pocos coches aparecen en cientos de candidatos y el resto en
   unos pocos, el detector no esta midiendo proximidad: esta midiendo el artefacto de posicion de esos
   coches (canal congelado, coordenada repetida). Es la firma que hay que buscar antes de tocar el
   umbral, porque subirlo esconde el sintoma sin arreglar la causa.
2. **Reparto temporal.** Cuantos candidatos por vuelta. Un detector util da unos pocos por vuelta, no
   veinte.
3. **Emparejamiento ESTRICTO.** Un candidato acierta solo si contiene TODOS los coches del incidente
   de la FIA. El emparejamiento laxo (basta un coche en comun) daba 3/8 y era un artefacto del
   emparejamiento: el incidente de los McLaren [1, 81] "casaba" con un candidato ['1', '6'].

    uv run python scripts/diagnostico_candidatos.py
"""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import fastf1  # noqa: E402

CAND_POR_DEFECTO = RAIZ / "data" / "outputs" / "sprint_singapur_candidatos.json"


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidatos", type=Path, default=CAND_POR_DEFECTO,
                        help="JSON de candidatos a analizar (por defecto, el de antes del filtro)")
    args = parser.parse_args()
    CAND = args.candidatos
    print(f"midiendo: {CAND.name}\n")

    fastf1.Cache.enable_cache(str(RAIZ / "data" / "f1_cache"))
    s = fastf1.get_session(2026, 17, "Sprint")
    s.load()

    datos = json.loads(CAND.read_text(encoding="utf-8"))
    proxi = [c for c in datos["candidatos"] if c.get("tipo") == "proximidad"]
    t_salida = float(s.laps["LapStartTime"].dropna().iloc[0].total_seconds())
    en_carrera = [c for c in proxi if c["t"] >= t_salida]

    # --- 1. Frecuencia por coche ---
    por_coche: collections.Counter[str] = collections.Counter()
    for c in en_carrera:
        for p in c.get("pilotos") or []:
            por_coche[str(p)] += 1
    print(f"candidatos de proximidad: {len(proxi)} | en carrera: {len(en_carrera)}")
    print(f"pilotos distintos en la parrilla: {len(s.drivers)}")
    print("\n--- FRECUENCIA POR COCHE (en carrera) ---")
    for piloto, n in por_coche.most_common(10):
        nombre = s.get_driver(piloto)["FullName"] if piloto in s.drivers else "?"
        print(f"  coche {piloto:<4} {nombre:<24} {n:>4} candidatos")
    print(f"  ... y {len(por_coche) - 10} coches mas, con "
          f"{sum(list(por_coche.values())[10:])} candidatos entre todos")

    # --- 2. Reparto temporal por vuelta ---
    print("\n--- CANDIDATOS POR VUELTA ---")
    vueltas = s.laps[["LapNumber", "LapStartTime"]].dropna()
    inicio = [(int(r.LapNumber), float(r.LapStartTime.total_seconds())) for _, r in vueltas.iterrows()]
    reparto = collections.Counter()
    for c in en_carrera:
        v = max((n for n, t in inicio if t <= c["t"]), default=0)
        reparto[v] += 1
    for v in sorted(reparto):
        print(f"  vuelta {v:<3} {'#' * min(reparto[v], 60)} {reparto[v]}")

    # --- 3. Emparejamiento estricto ---
    rc = s.race_control_messages
    avisos = rc[rc["Message"].str.contains("INCIDENT INVOLVING", case=False, na=False)
                & rc["Message"].str.contains("NOTED", na=False)]
    print("\n--- EMPAREJAMIENTO ESTRICTO (el candidato debe tener TODOS los coches) ---")
    print(f"{'t FIA':>9} {'coches':<12} {'candidato':<18} veredicto")
    aciertos = 0
    casos = 0
    for _, m in avisos.iterrows():
        ts = (m["Time"] - s.t0_date).total_seconds()
        coches = sorted({int(c) for c in
                         re.findall(r"\bCAR[S]?\s+(\d+)", m["Message"])
                         + re.findall(r"AND\s+(\d+)\s*\(", m["Message"])})
        if ts < t_salida:
            continue  # previa: no hay carrera que analizar
        casos += 1
        # Ventana amplia (+-60 s) a proposito: se busca si el detector lo vio EN ALGUN MOMENTO, no si
        # acerto el instante. Lo segundo es otra pregunta y se mide aparte.
        cerca = [x for x in en_carrera
                 if set(map(str, coches)) <= set(map(str, x.get("pilotos") or []))
                 and abs(x["t"] - ts) <= 60]
        if cerca:
            aciertos += 1
            mejor = min(cerca, key=lambda x: abs(x["t"] - ts))
            print(f"{ts:>9.1f} {str(coches):<12} t={mejor['t']:.1f}s dt={mejor['t'] - ts:+.1f}s    SI")
        else:
            print(f"{ts:>9.1f} {str(coches):<12} {'-':<18} NO (ningun candidato con ese par)")

    print(f"\nRECALL ESTRICTO: {aciertos}/{casos} = {100 * aciertos / max(casos, 1):.0f} %")
    print(f"PRECISION: {aciertos} aciertos / {len(en_carrera)} candidatos = "
          f"{100 * aciertos / max(len(en_carrera), 1):.1f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
