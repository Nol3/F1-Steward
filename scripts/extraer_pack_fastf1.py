"""Extrae un pack de triaje desde una sesion FastF1 (caché local o descarga).

Uso:
    uv run python scripts/extraer_pack_fastf1.py --year 2024 --gp Monza --session R \
        --drivers VER NOR --lap 1 --t-center 0 --half-window 3 --out pack.json

FastF1 guarda X/Y en decimos de metro; el adaptador los pasa a metros. Si la sesion no
esta en cache, FastF1 puede descargarla (requiere red); este script no se usa en tests
ni en CI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.incident_triage.fastf1_pack import pack_from_fastf1_laps  # noqa: E402


def _pick_lap(session: Any, driver: str, lap: int | None):
    laps = session.laps
    data = laps.pick_drivers(driver) if hasattr(laps, "pick_drivers") else laps
    if lap is not None and "LapNumber" in getattr(data, "columns", []):
        selected = data[data["LapNumber"] == lap]
        if len(selected) == 0:
            raise SystemExit(f"{driver}: no hay vuelta {lap}")
        return selected.iloc[0]
    if hasattr(data, "pick_fastest"):
        return data.pick_fastest()
    return data.iloc[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--gp", required=True)
    parser.add_argument("--session", default="R")
    parser.add_argument("--drivers", nargs=2, required=True, metavar=("A", "B"))
    parser.add_argument("--lap", type=int, default=None)
    parser.add_argument("--t-center", type=float, default=0.0)
    parser.add_argument("--half-window", type=float, default=3.0)
    parser.add_argument("--title", default="")
    parser.add_argument("--category", default=None)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from src.project2_race_engineer import telemetry

    session = telemetry.load_session(args.year, args.gp, args.session)
    a, b = args.drivers
    lap_a = _pick_lap(session, a, args.lap)
    lap_b = _pick_lap(session, b, args.lap)
    pack = pack_from_fastf1_laps(
        lap_a,
        lap_b,
        incident_id=f"fastf1-{args.year}-{args.gp}-{args.session}-{a}-{b}",
        t_center=args.t_center,
        half_window_s=args.half_window,
        car_labels=(a, b),
        title=args.title,
        category=args.category,
        source_meta={
            "year": args.year,
            "gp": args.gp,
            "session": args.session,
            "drivers": [a, b],
            "lap": args.lap,
        },
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {args.out} ({len(pack['rows'])} filas; warnings={pack['meta']['warnings']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
