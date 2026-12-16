"""Cinematica alrededor del contacto, en Python puro y sin dependencias externas.

Formato de pack (JSON) aceptado
-------------------------------
Formato A (frames, el que usa la API):

    {
      "incident_id": "syn-001",
      "cars": ["A", "B"],
      "telemetry": [
        {"t": -1.0, "A": {"x": 0.0, "y": 0.0, "speed": 200.0, "brake": false},
                      "B": {"x": 6.0, "y": 0.0, "speed": 198.0, "brake": false}},
        ...
      ]
    }

Formato B (filas largas, comodo para CSV/parquet exportado a JSON):

    {"cars": ["A", "B"], "rows": [
        {"t": -1.0, "car": "A", "x": 0.0, "y": 0.0, "speed": 200.0, "brake": 0},
        ...
    ]}

Los campos ausentes se devuelven como `None` y se anotan en `warnings`: no se rellenan
con valores inventados. Las unidades son SI "de boxes": x/y en metros, speed en km/h,
t en segundos, throttle en porcentaje 0-100.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

DEFAULT_CONTACT_T = 0.0
DEFAULT_PRE_WINDOW_S = 1.0
DEFAULT_POST_WINDOW_S = 1.5
DEFAULT_OVERLAP_GAP_M = 8.0
DEFAULT_COLLISION_GAP_M = 3.5
SCHEMA_VERSION = "triage-kinematics-2026.1"
UNITS = {
    "t": "s",
    "x": "m",
    "y": "m",
    "speed": "km/h",
    "throttle": "%",
    "gap": "m",
    "delta_v": "km/h",
    "overlap_proxy": "ratio",
}


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _as_brake(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    number = _as_float(value)
    if number is None:
        return None
    # Un porcentaje de freno (FastF1 suele dar 0-100) o un booleano 0/1: ambos valen.
    return 1.0 if number >= 0.5 else 0.0


def _normalizar_series(
    pack: dict[str, Any],
) -> tuple[list[str], dict[str, list[tuple[float, dict[str, Any]]]], list[str]]:
    """Devuelve (cars, series_por_coche, warnings) a partir de frames o filas largas."""
    warnings: list[str] = []
    raw_cars = pack.get("cars")
    if isinstance(raw_cars, list) and raw_cars:
        cars = [str(c) for c in raw_cars]
    else:
        cars = []
    series: dict[str, list[tuple[float, dict[str, Any]]]] = {c: [] for c in cars}

    def add(car: str, t: float, values: dict[str, Any]) -> None:
        if car not in series:
            series[car] = []
        series[car].append((t, values))

    telemetry = pack.get("telemetry")
    rows = pack.get("rows")
    if isinstance(telemetry, list) and telemetry:
        for frame in telemetry:
            if not isinstance(frame, dict):
                continue
            t = _as_float(frame.get("t"))
            if t is None:
                continue
            for key, value in frame.items():
                if key == "t" or not isinstance(value, dict):
                    continue
                if cars and key not in cars:
                    continue
                add(str(key), t, value)
    elif isinstance(rows, list) and rows:
        for row in rows:
            if not isinstance(row, dict):
                continue
            t = _as_float(row.get("t"))
            car = row.get("car")
            if t is None or car is None:
                continue
            if cars and str(car) not in cars:
                continue
            add(str(car), t, row)
    else:
        warnings.append("pack sin telemetria (se esperaba 'telemetry' o 'rows')")

    if not cars:
        cars = sorted(series)
    for car in cars:
        series.setdefault(car, [])
        series[car].sort(key=lambda item: item[0])
        if not series[car]:
            warnings.append(f"sin muestras para el coche {car}")
    return cars, series, warnings


def _muestra_en(series: list[tuple[float, dict[str, Any]]], t: float) -> dict[str, Any] | None:
    if not series:
        return None
    return min(series, key=lambda item: abs(item[0] - t))[1]


def _valor(series: list[tuple[float, dict[str, Any]]], t: float, col: str, *, brake: bool = False) -> float | None:
    sample = _muestra_en(series, t)
    if sample is None:
        return None
    return _as_brake(sample.get(col)) if brake else _as_float(sample.get(col))


def _posicion(series: list[tuple[float, dict[str, Any]]], t: float) -> tuple[float, float] | None:
    sample = _muestra_en(series, t)
    if sample is None:
        return None
    x = _as_float(sample.get("x"))
    y = _as_float(sample.get("y"))
    if x is None or y is None:
        return None
    return x, y


def _hueco(a: list[tuple[float, dict[str, Any]]], b: list[tuple[float, dict[str, Any]]], t: float) -> float | None:
    pa = _posicion(a, t)
    pb = _posicion(b, t)
    if pa is None or pb is None:
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def compute_kinematics(
    pack: dict[str, Any],
    *,
    contact_t: float = DEFAULT_CONTACT_T,
    pre_window_s: float = DEFAULT_PRE_WINDOW_S,
    post_window_s: float = DEFAULT_POST_WINDOW_S,
    overlap_gap_m: float = DEFAULT_OVERLAP_GAP_M,
    collision_gap_m: float = DEFAULT_COLLISION_GAP_M,
) -> dict[str, Any]:
    """Mide el incidente alrededor de `contact_t`.

    `gap_m` es el minimo hueco muestreado en `[contact_t-1.5, contact_t+1.5]`, no solo
    el valor en el instante exacto: un contacto real casi nunca cae en la misma muestra
    que el instante nominal, y comparar solo `t=0` esconde el acercamiento.
    """
    cars, series, warnings = _normalizar_series(pack)
    primary = cars[0] if cars else "A"
    secondary = cars[1] if len(cars) > 1 else None
    a = series.get(primary, [])
    b = series.get(secondary, []) if secondary else []

    speed_a0 = _valor(a, contact_t, "speed")
    speed_a_pre = _valor(a, contact_t - pre_window_s, "speed")
    speed_a_post = _valor(a, contact_t + post_window_s, "speed")
    brake_a = _valor(a, contact_t, "brake", brake=True)
    throttle_a = _valor(a, contact_t, "throttle")
    speed_b0 = _valor(b, contact_t, "speed") if b else None
    speed_b_pre = _valor(b, contact_t - pre_window_s, "speed") if b else None
    brake_b = _valor(b, contact_t, "brake", brake=True) if b else None

    gap_at_t = _hueco(a, b, contact_t) if b else None
    gap_pre = _hueco(a, b, contact_t - pre_window_s) if b else None

    window_gaps: list[float] = []
    if b:
        steps = 13  # de -1.5 s a +1.5 s cada 0.25 s
        for index in range(steps):
            t = contact_t - 1.5 + index * 0.25
            gap = _hueco(a, b, t)
            if gap is not None:
                window_gaps.append(gap)
    meta_gap = _as_float((pack.get("meta") or {}).get("min_gap_m") if isinstance(pack.get("meta"), dict) else None)
    candidates = [g for g in (gap_at_t, meta_gap, *window_gaps) if g is not None]
    gap0 = min(candidates) if candidates else None

    delta_v_a = speed_a0 - speed_a_pre if speed_a0 is not None and speed_a_pre is not None else None
    delta_v_ab = speed_a0 - speed_b0 if speed_a0 is not None and speed_b0 is not None else None

    both_braking = None
    if brake_a is not None and brake_b is not None:
        both_braking = brake_a >= 0.5 and brake_b >= 0.5

    closing_hard = False
    if gap_pre is not None and gap0 is not None and gap_pre - gap0 >= 5.0 and gap0 <= collision_gap_m:
        closing_hard = True
    if not closing_hard and window_gaps and gap0 is not None:
        spread = max(window_gaps) - gap0
        closing_hard = spread >= 8.0 and gap0 <= collision_gap_m

    speed_dump = delta_v_a is not None and delta_v_a <= -25.0
    speed_delta_large = delta_v_ab is not None and abs(delta_v_ab) >= 30.0

    overlap_proxy = max(0.0, min(1.0, 1.0 - gap0 / overlap_gap_m)) if gap0 is not None else None
    collision_likely: bool | None = None if gap0 is None else gap0 <= collision_gap_m
    if collision_likely is not True and gap0 is not None and gap0 <= overlap_gap_m:
        if closing_hard or speed_dump or speed_delta_large:
            collision_likely = True
    significant_overlap: bool | None = None if overlap_proxy is None else overlap_proxy >= 0.30
    if significant_overlap is not True and collision_likely is True and gap0 is not None and gap0 <= 5.0:
        significant_overlap = True

    stop_distance_plausible: bool | None = None
    if speed_a0 is not None and brake_a is not None:
        v = speed_a0 / 3.6
        if brake_a >= 0.5 and v > 1.0:
            stop_distance = (v * v) / (2 * 1.2 * 9.81)
            stop_distance_plausible = True if gap0 is None else gap0 > 0.25 * stop_distance
        else:
            stop_distance_plausible = True

    if b and gap_pre is None:
        warnings.append("sin posiciones suficientes para gap_pre")
    if not b:
        warnings.append("pack con un solo coche: sin hueco relativo")

    return {
        "incident_id": str(pack.get("incident_id") or "sin-id"),
        "schema_version": SCHEMA_VERSION,
        "units": dict(UNITS),
        "cars": cars,
        "contact_t_s": float(contact_t),
        "samples_a": len(a),
        "samples_b": len(b),
        "speed_a_kmh": _r(speed_a0),
        "speed_b_kmh": _r(speed_b0),
        "speed_a_pre_kmh": _r(speed_a_pre),
        "speed_a_post_kmh": _r(speed_a_post),
        "speed_b_pre_kmh": _r(speed_b_pre),
        "delta_v_a_kmh": _r(delta_v_a),
        "delta_v_ab_kmh": _r(delta_v_ab),
        "gap_m": _r(gap0),
        "gap_at_contact_t_m": _r(gap_at_t),
        "gap_pre_m": _r(gap_pre),
        "gap_window_min_m": _r(min(window_gaps) if window_gaps else None),
        "gap_window_max_m": _r(max(window_gaps) if window_gaps else None),
        "closing_hard": closing_hard,
        "speed_dump": speed_dump,
        "speed_delta_large": speed_delta_large,
        "overlap_proxy": _r(overlap_proxy),
        "brake_a": None if brake_a is None else brake_a >= 0.5,
        "brake_b": None if brake_b is None else brake_b >= 0.5,
        "both_braking": both_braking,
        "throttle_a_pct": _r(throttle_a),
        "stop_distance_plausible": stop_distance_plausible,
        "collision_likely": collision_likely,
        "significant_overlap": significant_overlap,
        "warnings": sorted(set(warnings)),
    }


def _r(value: float | None, digits: int = 3) -> float | None:
    if value is None:
        return None
    return round(float(value), digits)


def gap_series(pack: dict[str, Any], *, steps: int = 25, half_window_s: float = 3.0) -> list[dict[str, float]]:
    """Serie (t, gap_m) para dibujar en UI o depurar un pack; vacia si faltan posiciones."""
    cars, series, _ = _normalizar_series(pack)
    if len(cars) < 2:
        return []
    a, b = series[cars[0]], series[cars[1]]
    out: list[dict[str, float]] = []
    for index in range(steps):
        t = -half_window_s + index * (2 * half_window_s / max(1, steps - 1))
        gap = _hueco(a, b, t)
        if gap is not None:
            out.append({"t": round(t, 3), "gap_m": round(gap, 3)})
    return out


def summarize_for_prompt(kin: dict[str, Any]) -> str:
    """Resumen corto (para el LLM o para una tarjeta de UI) sin volcar series crudas."""
    return (
        f"gap={kin.get('gap_m')} m, overlap={kin.get('overlap_proxy')}, "
        f"both_braking={kin.get('both_braking')}, closing_hard={kin.get('closing_hard')}, "
        f"delta_v_a={kin.get('delta_v_a_kmh')} km/h, delta_v_ab={kin.get('delta_v_ab_kmh')} km/h"
    )


def iter_feature_names() -> Iterable[str]:
    return (
        "gap_norm",
        "overlap_proxy",
        "both_braking",
        "collision_likely",
        "closing_hard",
        "speed_delta_large",
        "delta_v_a_norm",
        "speed_a_norm",
    )
