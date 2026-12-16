"""Diagnostico: que candidatos produce el detector alrededor de cada incidente real de la FIA.

Por que existe
--------------
La primera medicion daba 3/8 de recall, pero al leerla se vio que **el emparejamiento era mio y estaba
mal**: exigia solo UN coche en comun, asi que el incidente de los McLaren ([1, 81]) "casaba" con un
candidato de los coches 1 y 6 — una coincidencia, no el incidente. Este script enseña los candidatos
crudos alrededor de cada aviso para poder juzgar sin la capa del emparejamiento.

    uv run python scripts/diagnostico_detector_sprint.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import fastf1  # noqa: E402

CAND = RAIZ / "data" / "outputs" / "sprint_singapur_candidatos.json"
VENTANA_S = 30.0


def main() -> int:
    fastf1.Cache.enable_cache(str(RAIZ / "data" / "f1_cache"))
    s = fastf1.get_session(2026, 17, "Sprint")
    s.load()

    datos = json.loads(CAND.read_text(encoding="utf-8"))
    proxi = [c for c in datos["candidatos"] if c.get("tipo") == "proximidad"]
    t_salida = float(s.laps["LapStartTime"].dropna().iloc[0].total_seconds())

    rc = s.race_control_messages
    avisos = rc[rc["Message"].str.contains("INCIDENT INVOLVING", case=False, na=False)
                & rc["Message"].str.contains("NOTED", na=False)]

    print(f"candidatos de proximidad: {len(proxi)} | salida en t={t_salida:.1f}s")
    print(f"ventana: +-{VENTANA_S:.0f} s alrededor de cada aviso de la FIA\n")

    for _, m in avisos.iterrows():
        ts = (m["Time"] - s.t0_date).total_seconds()
        coches = sorted({int(c) for c in
                         re.findall(r"\bCAR[S]?\s+(\d+)", m["Message"])
                         + re.findall(r"AND\s+(\d+)\s*\(", m["Message"])})
        cerca = sorted([x for x in proxi if abs(x["t"] - ts) <= VENTANA_S], key=lambda x: x["t"])
        antes_de_salida = ts < t_salida
        etiqueta = "PREVIA (antes de la salida)" if antes_de_salida else f"v{m['Lap']}"
        print(f"FIA t={ts:>7.1f}s  coches={coches}  [{etiqueta}]  ->  {len(cerca)} candidatos")
        for x in cerca[:10]:
            mismos = set(map(str, coches)) <= set(x.get("pilotos") or [])
            marca = "   <<< MISMO PAR" if mismos else ""
            print(f"    t={x['t']:>7.1f}s  coches={str(x.get('pilotos')):<14} "
                  f"dur={x.get('duracion_s')}s  min={x.get('min_dist_m')}m{marca}")
        if len(cerca) > 10:
            print(f"    ... y {len(cerca) - 10} mas")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
