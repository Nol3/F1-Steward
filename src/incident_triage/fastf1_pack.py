"""Adaptador FastF1 -> pack de triaje (x/y en metros, t relativo al contacto).

FastF1 entrega X/Y en decimos de metro (escala 0.1); el contrato del triaje usa SI:
x/y metros, speed km/h, t segundos. Este modulo hace la conversion en un unico sitio
y conserva la trazabilidad (ano, GP, sesion, piloto, ventana) en `meta` para que el
pack se pueda auditar y reproducir.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

FASTF1_XY_SCALE = 0.1
SCHEMA_VERSION = "triage-pack-2026.1"


def _seconds(value: Any) -> float | None:
    if value is None:
        return None
    if hasattr(value, "total_seconds"):
        try:
            return float(value.total_seconds())
        except (TypeError, ValueError):
            return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_records(obj: Any) -> list[dict[str, Any]]:
    """Acepta DataFrame, lista de dicts o un objeto con get_telemetry()/telemetry."""
    if obj is None:
        return []
    if hasattr(obj, "get_telemetry") and callable(obj.get_telemetry):
        obj = obj.get_telemetry()
    elif hasattr(obj, "telemetry") and not isinstance(obj, (list, tuple, dict)):
        obj = obj.telemetry
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        try:
            return list(obj.to_dict("records"))
        except TypeError:
            return list(obj.to_dict())
    if isinstance(obj, Iterable) and not isinstance(obj, (str, bytes, Mapping)):
        return [dict(item) for item in obj if isinstance(item, Mapping)]
    return []


def _column(row: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in row:
            return row[name]
        lower = {str(key).lower(): value for key, value in row.items()}
        if name.lower() in lower:
            return lower[name.lower()]
    return None


def _brake_value(value: Any) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return 1.0 if float(value) >= 0.5 else 0.0
    except (TypeError, ValueError):
        return 0.0


def pack_from_telemetry(
    rows_a: Any,
    rows_b: Any,
    *,
    incident_id: str,
    car_labels: tuple[str, str] = ("A", "B"),
    t_center: float = 0.0,
    half_window_s: float = 3.0,
    xy_scale: float = FASTF1_XY_SCALE,
    title: str = "",
    category: str | None = None,
    source_meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Convierte telemetria de dos coches (formato FastF1) en un pack JSON aceptado por triaje.

    - `Time` puede ser timedelta, Timedelta de pandas o segundos; se pasa a segundos desde
      `t_center` (el contacto) y se recorta a `[t_center-half_window_s, t_center+half_window_s]`.
    - `X`/`Y` se multiplican por `xy_scale` (0.1 por defecto: decimos de metro de FastF1 -> metros).
    - Si falta una fila de tiempo/posicion se conserva la fila? No: se descarta y queda un
      warning en `meta["warnings"]`; nunca se rellena con ceros inventados.
    """
    warnings: list[str] = []
    out_rows: list[dict[str, Any]] = []
    kept = {label: 0 for label in car_labels}
    total = {label: 0 for label in car_labels}
    for label, raw in zip(car_labels, (rows_a, rows_b), strict=True):
        records = _as_records(raw)
        for row in records:
            total[label] += 1
            t_abs = _seconds(_column(row, "Time", "t", "time"))
            if t_abs is None:
                warnings.append(f"{label}: fila sin tiempo")
                continue
            t_rel = t_abs - t_center
            if t_rel < -half_window_s - 1e-9 or t_rel > half_window_s + 1e-9:
                continue
            x = _column(row, "X", "x")
            y = _column(row, "Y", "y")
            speed = _column(row, "Speed", "speed")
            brake = _brake_value(_column(row, "Brake", "brake"))
            throttle = _column(row, "Throttle", "throttle")
            if x is None or y is None or speed is None:
                warnings.append(f"{label}: fila sin X/Y/Speed")
                continue
            try:
                out_rows.append(
                    {
                        "t": round(float(t_rel), 6),
                        "car": label,
                        "x": round(float(x) * float(xy_scale), 6),
                        "y": round(float(y) * float(xy_scale), 6),
                        "speed": round(float(speed), 3),
                        "brake": brake,
                        "throttle": round(float(throttle), 3) if throttle is not None else None,
                    }
                )
                kept[label] += 1
            except (TypeError, ValueError):
                warnings.append(f"{label}: fila con valor no numerico")
    out_rows.sort(key=lambda item: (item["t"], item["car"]))
    if not all(kept.values()):
        warnings.append("ventana sin muestras de uno de los coches")
    if any(count < 2 for count in kept.values()):
        warnings.append("menos de 2 muestras por coche en la ventana")

    meta: dict[str, Any] = {
        "source": "fastf1",
        "schema_version": SCHEMA_VERSION,
        "xy_scale": float(xy_scale),
        "units": {"t": "s", "x": "m", "y": "m", "speed": "km/h", "brake": "0/1", "throttle": "%"},
        "window": {"t_center_s": float(t_center), "half_window_s": float(half_window_s)},
        "samples": {**kept, "total": dict(total)},
        "warnings": sorted(set(warnings)),
    }
    if source_meta:
        meta.update({str(k): v for k, v in source_meta.items()})
    pack: dict[str, Any] = {
        "incident_id": incident_id,
        "title": title,
        "cars": list(car_labels),
        "rows": out_rows,
        "meta": meta,
    }
    if category:
        pack["category"] = category
    return pack


def pack_from_fastf1_laps(
    lap_a: Any,
    lap_b: Any,
    *,
    incident_id: str,
    t_center: float = 0.0,
    half_window_s: float = 3.0,
    car_labels: tuple[str, str] = ("A", "B"),
    title: str = "",
    category: str | None = None,
    source_meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Atajo: dos objetos Lap (o telemetria) de FastF1 -> pack."""
    return pack_from_telemetry(
        lap_a,
        lap_b,
        incident_id=incident_id,
        car_labels=car_labels,
        t_center=t_center,
        half_window_s=half_window_s,
        title=title,
        category=category,
        source_meta=source_meta,
    )
