"""Reglas simbolicas deterministas (Apéndice L / Reglamento Deportivo) sobre predicados.

No es un juez: es una traza reproducible de por qué un conjunto de hechos sugiere
`PENALTY`, `NFA` o `REVIEW`. Cada regla que dispara lleva severidad, razon y referencias
normativas legibles; el veredicto final sigue requiriendo firma humana.

El modo por defecto es `use_title_prior=False` (solo telemetria + categoria explicita).
El modo con titulo existe para medir el sesgo de etiqueta, no para la demo.
"""

from __future__ import annotations

from typing import Any

RULE_VERSION = "triage-rules-2026.1"

REFERENCES = {
    "AL.IV": "Appendix L, Chapter IV (driving conduct / collisions)",
    "DSG": "Driving Standards Guidelines (overtaking, room, rejoining)",
    "SR.33": "Sporting Regulations Art. 33.3 (track limits)",
    "SR.34": "Sporting Regulations Art. 34 (unsafe release)",
    "SR.SC": "Sporting Regulations (Safety Car procedure)",
}


def _fire(
    fired: list[dict[str, Any]],
    rule_id: str,
    severity: str,
    rationale: str,
    references: list[str],
) -> None:
    fired.append(
        {
            "rule_id": rule_id,
            "severity": severity,
            "rationale": rationale,
            "references": references,
        }
    )


def evaluate_rules(
    predicates: dict[str, Any],
    *,
    cited_articles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Devuelve `{fired_rules, suggested_verdict, ...}` de forma determinista."""
    fired: list[dict[str, Any]] = []
    cites = cited_articles or []
    alleged = bool(predicates.get("alleged"))
    sanction_doc = bool(predicates.get("sanction_doc"))
    doc_kind = str(predicates.get("doc_kind") or "unknown")
    use_title_prior = predicates.get("use_title_prior") is True

    # --- Procedimiento / conducta sin contacto -----------------------------------------
    procedural = {
        "unsafe_release": predicates.get("unsafe_release") is True,
        "impeding": predicates.get("impeding") is True,
        "track_limits": predicates.get("track_limits") is True,
        "safety_car": predicates.get("safety_car") is True,
        "unsafe_rejoin": predicates.get("unsafe_rejoin") is True,
        "forced_off": predicates.get("forced_off_track") is True,
    }
    non_collision = any(procedural.values())
    if procedural["unsafe_release"]:
        _fire(
            fired,
            "SR.unsafe_release",
            "high",
            "Unsafe release / release in unsafe condition.",
            [REFERENCES["SR.34"]],
        )
    if procedural["impeding"]:
        _fire(
            fired,
            "SR.impeding",
            "high" if sanction_doc else "medium",
            "Impeding another driver during a session.",
            ["Sporting Regulations (impeding)"],
        )
    if procedural["track_limits"]:
        _fire(fired, "SR.track_limits", "medium", "Track-limits breach (white lines).", [REFERENCES["SR.33"]])
    if procedural["safety_car"]:
        _fire(fired, "SR.safety_car", "high", "Safety-car procedure breach.", [REFERENCES["SR.SC"]])
    if procedural["unsafe_rejoin"]:
        _fire(fired, "AL.IV.rejoin", "medium", "Unsafe rejoin / leaving the track.", [REFERENCES["AL.IV"]])
    if procedural["forced_off"]:
        if alleged or doc_kind == "decision":
            _fire(
                fired,
                "AL.IV.forced_off_alleged",
                "low",
                "Alleged forced-off / Decision: no automatic penalty without clear squeeze.",
                [REFERENCES["AL.IV"], REFERENCES["DSG"]],
            )
        else:
            _fire(
                fired,
                "AL.IV.forced_off",
                "high",
                "Forcing another driver off track.",
                [REFERENCES["AL.IV"], REFERENCES["DSG"]],
            )

    # --- Contacto ----------------------------------------------------------------------
    collision = predicates.get("collision")
    overlap = predicates.get("significant_overlap")
    both_braking = predicates.get("both_braking") is True
    closing_hard = predicates.get("closing_hard") is True
    speed_delta = predicates.get("speed_delta_large") is True
    gap = predicates.get("gap_m")
    causing = predicates.get("causing_collision") is True

    if not non_collision and collision is None:
        _fire(
            fired,
            "DATA.missing_kinematics",
            "medium",
            "No hay senal suficiente de contacto (faltan posiciones o muestras).",
            ["Kinematics"],
        )
        return _result(fired, "REVIEW", cites, note="insufficient_kinematics")

    if not non_collision and collision is True:
        if not use_title_prior:
            if overlap is True and both_braking and not closing_hard and not speed_delta:
                _fire(
                    fired,
                    "AL.IV.collision_mutual_braking",
                    "low",
                    "Contacto con solapamiento y frenada mutua sin cierre duro: racing incident.",
                    [REFERENCES["AL.IV"]],
                )
            elif overlap is True or (gap is not None and gap <= 3.5):
                _fire(
                    fired,
                    "AL.IV.collision_tight",
                    "high",
                    "Contacto con solapamiento / hueco minimo sin frenada mutua que lo atenue.",
                    [REFERENCES["AL.IV"], REFERENCES["DSG"]],
                )
            elif closing_hard or speed_delta:
                _fire(
                    fired,
                    "AL.IV.collision_closing",
                    "high",
                    "Contacto con cierre duro o delta de velocidad grande.",
                    [REFERENCES["AL.IV"]],
                )
            else:
                _fire(
                    fired,
                    "AL.IV.collision_review",
                    "medium",
                    "Contacto indicado sin evidencia clara de solapamiento ni de cierre.",
                    [REFERENCES["AL.IV"]],
                )
        else:
            if overlap is True:
                if doc_kind == "decision" and not sanction_doc and not causing:
                    _fire(
                        fired,
                        "AL.IV.collision_decision",
                        "low",
                        "Decision con contacto y solapamiento: inclinacion a racing incident.",
                        [REFERENCES["AL.IV"]],
                    )
                elif sanction_doc or causing:
                    _fire(
                        fired,
                        "AL.IV.collision_with_overlap",
                        "high",
                        "Offence/Infringement o 'causing collision' con solapamiento.",
                        [REFERENCES["AL.IV"]],
                    )
                elif both_braking and not closing_hard and not speed_delta:
                    _fire(
                        fired,
                        "AL.IV.collision_mutual_braking",
                        "low",
                        "Contacto con solapamiento y frenada mutua sin cierre duro: racing incident.",
                        [REFERENCES["AL.IV"]],
                    )
                elif gap is not None and gap <= 3.5:
                    _fire(
                        fired,
                        "AL.IV.collision_with_overlap",
                        "high",
                        "Contacto con solapamiento y hueco minimo.",
                        [REFERENCES["AL.IV"]],
                    )
                else:
                    _fire(
                        fired,
                        "AL.IV.collision_with_overlap",
                        "medium",
                        "Contacto con solapamiento: revisar responsabilidad.",
                        [REFERENCES["AL.IV"]],
                    )
            else:
                if sanction_doc or causing:
                    _fire(
                        fired,
                        "AL.IV.collision_offence",
                        "high",
                        "Offence/Infringement con 'causing collision'.",
                        [REFERENCES["AL.IV"]],
                    )
                elif doc_kind == "decision":
                    _fire(
                        fired,
                        "AL.IV.collision_decision",
                        "low",
                        "Decision con contacto sin solapamiento: posible racing incident.",
                        [REFERENCES["AL.IV"]],
                    )
                elif closing_hard or speed_delta or (gap is not None and gap <= 3.5):
                    _fire(
                        fired,
                        "AL.IV.collision_closing",
                        "high",
                        "Contacto con cierre duro, delta grande o hueco minimo.",
                        [REFERENCES["AL.IV"]],
                    )
                else:
                    _fire(
                        fired,
                        "AL.IV.collision_review",
                        "medium",
                        "Contacto indicado: revisar Appendix L Chapter IV.",
                        [REFERENCES["AL.IV"]],
                    )

        if predicates.get("left_room") is False and overlap is True:
            _fire(
                fired,
                "DSG.inside_room",
                "medium" if sanction_doc else "low",
                "Solapamiento sin espacio claro a la izquierda: posible derecho de espacio.",
                [REFERENCES["DSG"]],
            )
        if both_braking and collision is True:
            _fire(
                fired,
                "AL.IV.both_braking_contact",
                "low",
                "Ambos frenan en el contacto: puede apoyar racing incident / culpa compartida.",
                [REFERENCES["AL.IV"]],
            )

    if not cites:
        _fire(
            fired,
            "RAG.missing_cites",
            "low",
            "Sin articulos citados: la capa RAG no aporto fuentes a este veredicto.",
            ["Retrieval sources"],
        )

    suggested = _suggest(
        fired,
        procedural,
        collision,
        both_braking,
        closing_hard,
        speed_delta,
        gap,
        overlap,
        alleged,
        doc_kind,
        sanction_doc,
        causing,
        non_collision,
    )

    return _result(fired, suggested, cites)


def _suggest(
    fired: list[dict[str, Any]],
    procedural: dict[str, bool],
    collision: Any,
    both_braking: bool,
    closing_hard: bool,
    speed_delta: bool,
    gap: Any,
    overlap: Any,
    alleged: bool,
    doc_kind: str,
    sanction_doc: bool,
    causing: bool,
    non_collision: bool,
) -> str:
    severities = {f["severity"] for f in fired if f["rule_id"] != "RAG.missing_cites"}
    if "high" in severities:
        suggested = "PENALTY"
    elif not severities:
        suggested = "NFA"
    elif severities == {"low"}:
        suggested = "NFA"
    elif "medium" in severities:
        suggested = "PENALTY" if non_collision else "REVIEW"
    else:
        suggested = "REVIEW"

    if (
        suggested == "PENALTY"
        and doc_kind == "decision"
        and not sanction_doc
        and both_braking
        and not procedural.get("forced_off")
        and not non_collision
    ):
        suggested = "NFA"

    # Camino sin titulo: la telemetria manda y no se heredan atajos de "Offence".
    if not non_collision and collision is True:
        racing_incident = (
            overlap is True and both_braking and not closing_hard and not speed_delta
        )
        if racing_incident:
            suggested = "NFA"
        elif overlap is True or (gap is not None and gap <= 3.5):
            suggested = "PENALTY"
        elif closing_hard or speed_delta:
            suggested = "PENALTY"
        elif gap is not None and gap <= 5.0:
            suggested = "PENALTY"
        else:
            suggested = "NFA"
    return suggested


def _result(
    fired: list[dict[str, Any]],
    suggested: str,
    cites: list[dict[str, Any]],
    *,
    note: str | None = None,
) -> dict[str, Any]:
    return {
        "rules_version": RULE_VERSION,
        "fired_rules": fired,
        "n_rules_fired": len(fired),
        "suggested_verdict": suggested,
        "abstain": suggested == "REVIEW",
        "cited_article_ids": [c.get("article") or c.get("article_id") or c.get("chunk_id") for c in cites if c],
        "note": note,
    }
