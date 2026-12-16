"""Hechos (predicados) construidos a partir de cinematica + metadatos del pack.

Regla de oro: un predicado sin procedencia no se puede auditar. Cada booleano que sale
de aqui lleva su `provenance` (cinematica, categoria explicita o titulo). Por defecto
`use_title_prior=False`: el titulo de una decision ("Offence...", "Decision...") es una
etiqueta y usarlo como pista infla la metrica; se deja como ablation explicita.
"""

from __future__ import annotations

import re
from typing import Any

CATEGORY_SEEDS: dict[str, list[str]] = {
    "collision": [
        "Appendix L overtaking collision causing contact",
        "Driving Standards Guidelines overtaking inside room",
    ],
    "impeding": ["impeding another driver session", "Sporting Regulations impeding"],
    "track_limits": ["track limits white lines Article 33.3", "leaving the track without justifiable reason"],
    "unsafe_release": ["unsafe release pit stop", "released in an unsafe condition Article 34"],
    "forced_off": ["forcing another driver off the track", "leaving room overtaking defending"],
    "rejoin": ["rejoining the track safely without lasting advantage", "leaving the track rejoin"],
    "safety_car": ["overtaking under the safety car", "Safety Car Sporting Regulations"],
}


def infer_category(title: str) -> str | None:
    text = (title or "").lower()
    if "unsafe release" in text or "unsafe condition" in text:
        return "unsafe_release"
    if "impeding" in text:
        return "impeding"
    if "track limit" in text or "did not use the track" in text:
        return "track_limits"
    if "safety car" in text or "overtaking under" in text:
        return "safety_car"
    if "re-join" in text or "rejoin" in text or "leaving the track" in text:
        return "rejoin"
    if "forcing" in text or "forced" in text or "off the track" in text:
        return "forced_off"
    if "collision" in text or "incident with" in text or "contact" in text:
        return "collision"
    return None


def parse_doc_kind(title: str) -> str:
    text = (title or "").lower()
    if text.startswith("offence") or text.startswith("offense") or " offence " in f" {text} ":
        return "offence"
    if text.startswith("infringement") or " infringement " in f" {text} ":
        return "infringement"
    if text.startswith("decision") or " decision " in f" {text} ":
        return "decision"
    return "unknown"


def parse_alleged(title: str) -> bool:
    return "alleged" in (title or "").lower()


def category_from_kinematics(kinematics: dict[str, Any]) -> str | None:
    """Infiere una categoria gruesa SOLO con telemetria (sin titulo)."""
    if kinematics.get("collision_likely") is True:
        return "collision"
    if kinematics.get("significant_overlap") is True:
        return "collision"
    gap = kinematics.get("gap_m")
    if gap is not None and gap <= 8.0:
        return "collision"
    return None


def build_query_seeds(
    predicates: dict[str, Any],
    *,
    category: str | None = None,
    title: str | None = None,
    use_title_prior: bool = False,
) -> list[str]:
    """Frases de busqueda para FTS5; nunca usa el titulo salvo ablation explicita."""
    seeds: list[str] = []
    cat = category if category is not None else predicates.get("category")
    if cat and cat in CATEGORY_SEEDS:
        seeds.extend(CATEGORY_SEEDS[cat])

    if predicates.get("unsafe_release"):
        seeds.append("unsafe release pit lane Sporting Regulations")
    if predicates.get("impeding"):
        seeds.append("impeding another driver qualifying session")
    if predicates.get("track_limits"):
        seeds.append("track limits Article 33.3 white lines")
    if predicates.get("safety_car"):
        seeds.append("overtaking under safety car")
    if predicates.get("forced_off_track"):
        seeds.append("forcing driver off track Appendix L")
    if predicates.get("collision") and predicates.get("significant_overlap"):
        seeds.append("causing collision significant contact Appendix L")
    elif predicates.get("collision"):
        seeds.append("racing incident collision Appendix L Chapter IV")
    else:
        seeds.append("Appendix L overtaking car control track limits")
    for seed in predicates.get("rag_query_seeds") or []:
        if seed not in seeds:
            seeds.append(seed)

    if use_title_prior and title:
        short = re.sub(r"^(offence|decision|infringement)\s*-\s*", "", title, flags=re.I)
        if len(short) > 12:
            seeds.insert(0, short[:120])

    out: list[str] = []
    seen: set[str] = set()
    for seed in seeds:
        key = seed.lower().strip()
        if key and key not in seen:
            seen.add(key)
            out.append(seed)
    return out[:8]


def build_predicates(
    kinematics: dict[str, Any],
    *,
    title_hints: str | None = None,
    category: str | None = None,
    vlm: dict[str, Any] | None = None,
    use_title_prior: bool = False,
    detector_prior: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Devuelve predicados booleanos/numericos + `provenance` por campo."""
    raw_title = title_hints or str(kinematics.get("incident_id") or "")
    lower_title = raw_title.lower()
    vlm = vlm or {}
    provenance: dict[str, list[str]] = {}

    if use_title_prior:
        cat = category or infer_category(raw_title)
        doc_kind = parse_doc_kind(raw_title)
        alleged = parse_alleged(raw_title)
        sanction_doc = doc_kind in {"offence", "infringement"}
        causing_collision = "causing a collision" in lower_title or "causing collision" in lower_title
        if cat:
            provenance["category"] = ["title"]
    else:
        cat = category or category_from_kinematics(kinematics)
        doc_kind = "unknown"
        alleged = False
        sanction_doc = False
        causing_collision = False
        if cat:
            provenance["category"] = ["explicit_category"] if category else ["kinematics"]

    collision = kinematics.get("collision_likely")
    if use_title_prior:
        if collision is not True and cat == "collision" and causing_collision:
            collision = True
            provenance["collision"] = ["title"]
        if collision is None and cat == "collision" and sanction_doc:
            collision = True
            provenance["collision"] = ["title"]
    if collision is not True and kinematics.get("significant_overlap") is True:
        collision = True
        provenance["collision"] = ["kinematics:overlap"]
    if collision is None:
        gap = kinematics.get("gap_m")
        if gap is not None and gap <= 3.5:
            collision = True
            provenance["collision"] = ["kinematics:gap"]
        elif gap is not None and gap <= 8.0:
            collision = bool(kinematics.get("both_braking"))
            if collision:
                provenance["collision"] = ["kinematics:gap+braking"]

    overlap = kinematics.get("significant_overlap")
    left_room = None
    if kinematics.get("overlap_proxy") is not None:
        left_room = float(kinematics["overlap_proxy"]) < 0.35

    if category:
        forced_off = category == "forced_off"
        track_limits = category == "track_limits"
        unsafe_release = category == "unsafe_release"
        impeding = category == "impeding"
        safety_car = category == "safety_car"
        rejoin = category in {"rejoin", "unsafe_rejoin"}
        if any((forced_off, track_limits, unsafe_release, impeding, safety_car, rejoin)):
            provenance["category_flags"] = ["explicit_category"]
    elif use_title_prior:
        forced_off = cat == "forced_off" or "forcing" in lower_title or "forced" in lower_title
        track_limits = cat == "track_limits" or "track limit" in lower_title or "did not use the track" in lower_title
        unsafe_release = cat == "unsafe_release" or "unsafe release" in lower_title
        impeding = cat == "impeding" or "impeding" in lower_title
        safety_car = cat == "safety_car" or "safety car" in lower_title or "overtaking under" in lower_title
        rejoin = cat == "rejoin" or "re-join" in lower_title or "rejoin" in lower_title
        if any((forced_off, track_limits, unsafe_release, impeding, safety_car, rejoin)):
            provenance["category_flags"] = ["title"]
    else:
        forced_off = None
        track_limits = False
        unsafe_release = False
        impeding = False
        safety_car = False
        rejoin = False

    if vlm:
        if vlm.get("contact") is True and collision is not True:
            collision = True
            provenance["collision"] = ["vlm"]
        if vlm.get("forced_off") is True and forced_off is not True:
            forced_off = True
            provenance["forced_off_track"] = ["vlm"]
        provenance["vlm"] = ["vlm"]

    predicates: dict[str, Any] = {
        "collision": collision,
        "significant_overlap": overlap,
        "left_room": left_room,
        "both_braking": kinematics.get("both_braking"),
        "brake_a": kinematics.get("brake_a"),
        "brake_b": kinematics.get("brake_b"),
        "stop_distance_plausible": kinematics.get("stop_distance_plausible"),
        "forced_off_track": forced_off if forced_off else None,
        "track_limits": track_limits,
        "unsafe_release": unsafe_release,
        "impeding": impeding,
        "safety_car": safety_car,
        "unsafe_rejoin": rejoin,
        "gap_m": kinematics.get("gap_m"),
        "delta_v_a_kmh": kinematics.get("delta_v_a_kmh"),
        "delta_v_ab_kmh": kinematics.get("delta_v_ab_kmh"),
        "overlap_proxy": kinematics.get("overlap_proxy"),
        "closing_hard": kinematics.get("closing_hard"),
        "speed_delta_large": kinematics.get("speed_delta_large"),
        "speed_dump": kinematics.get("speed_dump"),
        "category": cat,
        "doc_kind": doc_kind,
        "alleged": alleged,
        "sanction_doc": sanction_doc,
        "causing_collision": causing_collision,
        "use_title_prior": use_title_prior,
        "detector_prior": detector_prior,
        "provenance": provenance,
    }
    predicates["rag_query_seeds"] = build_query_seeds(
        predicates, category=cat, title=raw_title, use_title_prior=use_title_prior
    )
    return predicates
