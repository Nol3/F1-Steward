"""Genera packs de triaje REALES etiquetados desde FastF1 + casos FIA documentados.

Fuente de etiquetas: `data/processed/casos_evaluacion.jsonl` (mensajes de race control de la
FIA para la sprint de Singapur 2026). Solo se usan casos con dos coches identificados y con
marca temporal `t=...s` en la fuente; los casos de un solo coche (S2, S4) no se pueden pasar al
triaje de dos coches y se declaran fuera del set.

Mapeo de etiqueta (se guarda en `label_basis` para que nadie lo confunda con una sancion final):
  - categoria FIA `causing_a_collision` -> `PENALTY`
  - sancion `revisado, sin mas investigacion` / `no further action` -> `NFA`
  - resto -> `REVIEW`

El tiempo del mensaje FIA no es necesariamente el instante del contacto; el script busca el
minimo de distancia entre los dos coches en la ventana [inicio+60 s, t_mensaje] con ambos coches
en pista y a mas de 40 km/h, usando la posicion real (resolucion ~11.8 m). Esa limitacion se
guarda en el pack y se explica en `docs/triage_eval.md`.

Uso:
    uv run python scripts/generar_packs_reales_triaje.py
    uv run python scripts/generar_packs_reales_triaje.py --out-dir docs/demo/triage_packs_reales
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from bisect import bisect_left
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.incident_triage.fastf1_pack import pack_from_telemetry  # noqa: E402
from src.project2_race_engineer import telemetry as T  # noqa: E402

CASOS = ROOT / "data" / "processed" / "casos_evaluacion.jsonl"
OUT_DIR = ROOT / "docs" / "demo" / "triage_packs_reales"
HALF_WINDOW_S = 2.0


def _truth_from_fia(caso: dict[str, Any]) -> tuple[str, str]:
    categoria = (caso.get("categoria") or "").lower()
    sancion = (caso.get("sancion") or "").lower()
    if categoria == "causing_a_collision":
        return "PENALTY", "categoria FIA causing_a_collision -> PENALTY"
    if "no further action" in sancion or "sin mas investigacion" in sancion or "revisado" in sancion:
        return "NFA", "sancion FIA revisado/sin mas investigacion o no further action -> NFA"
    return "REVIEW", "sin disposicion final en la fuente FIA -> REVIEW"


def _series(session: Any, num: str) -> dict[str, np.ndarray]:
    pos = session.pos_data[num]
    car = session.car_data[num]
    t = pos["SessionTime"].dt.total_seconds().to_numpy()
    tc = car["SessionTime"].dt.total_seconds().to_numpy()
    idx = np.clip(np.searchsorted(tc, t, side="left"), 0, len(tc) - 1)
    idx2 = np.clip(idx - 1, 0, len(tc) - 1)
    choose = np.where(np.abs(tc[idx] - t) < np.abs(tc[idx2] - t), idx, idx2)
    return {
        "t": t,
        "x": pos["X"].to_numpy(),
        "y": pos["Y"].to_numpy(),
        "status": pos["Status"].astype(str).to_numpy(),
        "speed": car["Speed"].to_numpy()[choose],
        "brake": car["Brake"].to_numpy()[choose],
        "throttle": car["Throttle"].to_numpy()[choose],
        "car_t": tc,
        "car_speed": car["Speed"].to_numpy(),
        "car_brake": car["Brake"].to_numpy(),
        "car_throttle": car["Throttle"].to_numpy(),
    }


def _nearest_value(times: np.ndarray, values: np.ndarray, t: float, tol: float = 0.25) -> Any | None:
    i = int(bisect_left(times, t))
    best = None
    best_dt = tol
    for j in (i - 1, i):
        if 0 <= j < len(times):
            dt = abs(float(times[j]) - t)
            if dt <= best_dt:
                best = values[j]
                best_dt = dt
    return None if best is None else float(best)


def _contact_time(session: Any, cars: tuple[str, str], t_message: float) -> tuple[float, float]:
    race_start = float(session.laps["LapStartTime"].min().total_seconds())
    a = _series(session, cars[0])
    b = _series(session, cars[1])
    n = min(len(a["t"]), len(b["t"]))
    t = a["t"][:n]
    d = np.sqrt((a["x"][:n] - b["x"][:n]) ** 2 + (a["y"][:n] - b["y"][:n]) ** 2)
    mask = (
        (t > race_start + 60.0)
        & (t <= t_message)
        & (a["status"][:n] == "OnTrack")
        & (b["status"][:n] == "OnTrack")
        & (a["speed"][:n] > 40.0)
        & (b["speed"][:n] > 40.0)
        & (d > 0.05)
    )
    if not mask.any():
        window = (t > race_start + 60.0) & (t <= t_message)
        if not window.any():
            window = t <= t_message
        idxs = np.where(window)[0]
    else:
        idxs = np.where(mask)[0]
    if len(idxs) == 0:
        raise ValueError(f"sin muestras para {cars} hasta t={t_message}")
    i = int(idxs[np.argmin(d[idxs])])
    return float(t[i]), float(d[i])


def _rows_for(session: Any, num: str, t_center: float, half_window: float) -> list[dict[str, Any]]:
    pos = session.pos_data[num]
    t = pos["SessionTime"].dt.total_seconds()
    sel = (t >= t_center - half_window) & (t <= t_center + half_window)
    sliced = pos.loc[sel]
    car = session.car_data[num]
    ct = car["SessionTime"].dt.total_seconds().to_numpy()
    speed = car["Speed"].to_numpy()
    brake = car["Brake"].to_numpy()
    throttle = car["Throttle"].to_numpy()
    rows: list[dict[str, Any]] = []
    for _, row in sliced.iterrows():
        ts = float(row["SessionTime"].total_seconds())
        v = _nearest_value(ct, speed, ts)
        if v is None or not np.isfinite(v):
            continue
        bk = _nearest_value(ct, brake.astype(float), ts)
        th = _nearest_value(ct, throttle.astype(float), ts)
        rows.append(
            {
                "Time": ts,
                "X": float(row["X"]),
                "Y": float(row["Y"]),
                "Speed": v,
                "Brake": 0.0 if bk is None else bk,
                "Throttle": 80.0 if th is None else th,
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    session = T.load_session(2026, "Singapore", "S", telemetry=True)
    num_to_code = {}
    for code in session.laps["Driver"].dropna().unique():
        info = session.get_driver(str(code))
        num_to_code[str(info["DriverNumber"])] = str(code)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for old in args.out_dir.glob("*.json"):
        old.unlink()
    summary: list[dict[str, Any]] = []
    for line in CASOS.read_text(encoding="utf-8").splitlines():
        caso = json.loads(line)
        cars = [str(c) for c in (caso.get("coches") or [])]
        if len(cars) != 2 or not str(caso.get("caso")).startswith("S"):
            continue
        match = re.search(r"t=(\d+(?:\.\d+)?)s", str(caso.get("fuente") or ""))
        if not match:
            continue
        t_message = float(match.group(1))
        codes: tuple[str, str] = (str(num_to_code.get(cars[0], cars[0])), str(num_to_code.get(cars[1], cars[1])))
        t_contact, min_gap_raw = _contact_time(session, (cars[0], cars[1]), t_message)
        rows_a = _rows_for(session, cars[0], t_contact, HALF_WINDOW_S)
        rows_b = _rows_for(session, cars[1], t_contact, HALF_WINDOW_S)
        truth, basis = _truth_from_fia(caso)
        category = "collision" if caso.get("categoria") == "causing_a_collision" else None
        case_id = str(caso["caso"])
        pack = pack_from_telemetry(
            rows_a,
            rows_b,
            incident_id=f"fia-2026-singapore-sprint-{case_id.lower()}",
            car_labels=codes,
            t_center=t_contact,
            half_window_s=HALF_WINDOW_S,
            title=f"FIA 2026 Singapur sprint {case_id}: coches {cars[0]}/{cars[1]}",
            category=category,
            source_meta={
                "fia_case": case_id,
                "fia_source": caso.get("fuente"),
                "fia_sanction": caso.get("sancion"),
                "fia_message_t_s": t_message,
                "contact_t_s": round(t_contact, 2),
                "min_gap_raw_m": round(min_gap_raw * 0.1, 2),
                "resolution_note": (
                    "FastF1 posiciones ~11.8 m; el instante del mensaje FIA no es el del contacto; "
                    "t_contact es el minimo de distancia en la ventana previa al mensaje."
                ),
            },
        )
        pack["truth"] = truth
        pack["label_basis"] = basis
        pack["description"] = (
            f"FIA {case_id}: coches {cars[0]}/{cars[1]} ({codes[0]} vs {codes[1]}), "
            f"categoria={caso.get('categoria') or 'ninguna'}, sancion={caso.get('sancion')}"
        )
        path = args.out_dir / f"fia-2026-singapore-sprint-{case_id.lower()}.json"
        path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        summary.append(
            {
                "caso": case_id,
                "coches": cars,
                "pilotos": list(codes),
                "truth": truth,
                "t_contact_s": round(t_contact, 2),
                "min_gap_raw_m": round(min_gap_raw * 0.1, 2),
                "filas": len(pack["rows"]),
            }
        )
        print(f"{path.name}: {summary[-1]}")
    print(f"escritos {len(summary)} packs reales en {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
