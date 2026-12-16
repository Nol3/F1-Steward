"""Vecinos parecidos por cinematica (8 dimensiones) y similitud coseno; sin embeddings.

Es la alternativa barata y explicable a Chroma/MiniLM: mismos rasgos que usan las
reglas, cero descargas y funciona en un clon limpio. El embedding semantico del
reglamento (Qdrant/BGE) y este vecino de incidentes son cosas distintas y se pueden
usar juntas.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

FEATURE_NAMES = (
    "gap_norm",
    "overlap_proxy",
    "both_braking",
    "collision_likely",
    "closing_hard",
    "speed_delta_large",
    "delta_v_a_norm",
    "speed_a_norm",
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def feature_vector(kinematics: dict[str, Any]) -> list[float]:
    """Vector de 8 dims en [0, 1] salvo delta_v (escalado con signo)."""
    gap = kinematics.get("gap_m")
    overlap = kinematics.get("overlap_proxy")
    delta_v_a = kinematics.get("delta_v_a_kmh")
    speed_a = kinematics.get("speed_a_kmh")
    return [
        _clamp((float(gap) if gap is not None else 20.0) / 20.0, 0.0, 1.0),
        _clamp(float(overlap) if overlap is not None else 0.0, 0.0, 1.0),
        1.0 if kinematics.get("both_braking") is True else 0.0,
        1.0 if kinematics.get("collision_likely") is True else 0.0,
        1.0 if kinematics.get("closing_hard") is True else 0.0,
        1.0 if kinematics.get("speed_delta_large") is True else 0.0,
        _clamp((float(delta_v_a) if delta_v_a is not None else 0.0) / 50.0, -1.0, 1.0),
        _clamp((float(speed_a) if speed_a is not None else 0.0) / 300.0, 0.0, 1.0),
    ]


def cosine_similarity(a: Iterable[float], b: Iterable[float]) -> float:
    va = list(a)
    vb = list(b)
    if len(va) != len(vb) or not va:
        return 0.0
    dot = sum(x * y for x, y in zip(va, vb, strict=True))
    na = math.sqrt(sum(x * x for x in va))
    nb = math.sqrt(sum(y * y for y in vb))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def find_similar(
    query_kinematics: dict[str, Any],
    candidates: Iterable[dict[str, Any]],
    *,
    k: int = 5,
    exclude_id: str | None = None,
) -> list[dict[str, Any]]:
    """Top-k por coseno. Cada candidato trae `incident_id` y `kinematics` (o `kin`)."""
    q = feature_vector(query_kinematics)
    query_id = str(query_kinematics.get("incident_id") or "")
    scored: list[dict[str, Any]] = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        cid = str(candidate.get("incident_id") or candidate.get("id") or "")
        if not cid or cid in {exclude_id, query_id}:
            continue
        kin = candidate.get("kinematics") or candidate.get("kin")
        if not isinstance(kin, dict):
            continue
        score = cosine_similarity(q, feature_vector(kin))
        scored.append(
            {
                "incident_id": cid,
                "score": round(score, 4),
                "truth": candidate.get("truth") or candidate.get("gold"),
                "category": candidate.get("category") or kin.get("category"),
                "gap_m": kin.get("gap_m"),
                "overlap_proxy": kin.get("overlap_proxy"),
                "both_braking": kin.get("both_braking"),
                "collision_likely": kin.get("collision_likely"),
            }
        )
    scored.sort(key=lambda item: (-float(item["score"]), item["incident_id"]))
    return scored[: max(0, k)]
