"""Panel de tres dictamenes: Strict, LetThemRace y Data.

Por defecto los tres son deterministas (sin red, sin coste) y votan con reglas distintas
sobre el mismo bundle de evidencia. Se puede inyectar `llm_voter` para sustituir los
votos por llamadas a un LLM; un fallo o una respuesta invalida se convierte en REVIEW,
nunca en un voto silencioso. El consenso es mayoria de 2/3; un 1-1-1 o un empate es REVIEW.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

VERDICTS = ("PENALTY", "NFA", "REVIEW")
PERSONAS = ("Strict", "LetThemRace", "Data")
LLMVoter = Callable[[str, dict[str, Any]], dict[str, Any]]


def _cite_lines(cites: list[dict[str, Any]], limit: int = 3) -> list[str]:
    lines: list[str] = []
    for cite in cites[:limit]:
        article = cite.get("article") or cite.get("article_id") or "?"
        doc_type = cite.get("doc_type") or cite.get("section") or "regulation"
        preview = str(cite.get("text") or "").replace("\n", " ")[:120]
        lines.append(f"{doc_type} art={article}: {preview}")
    return lines


def _fact_lines(predicates: dict[str, Any]) -> list[str]:
    bits: list[str] = []
    gap = predicates.get("gap_m")
    if gap is not None:
        bits.append(f"gap={float(gap):.2f} m")
    overlap = predicates.get("overlap_proxy")
    if overlap is not None:
        bits.append(f"overlap={float(overlap):.2f}")
    if predicates.get("both_braking") is not None:
        bits.append(f"both_braking={bool(predicates.get('both_braking'))}")
    if predicates.get("closing_hard"):
        bits.append("closing_hard=True")
    if predicates.get("delta_v_a_kmh") is not None:
        bits.append(f"delta_v_a={float(predicates['delta_v_a_kmh']):.1f} km/h")
    return bits


def _procedural_breaches(predicates: dict[str, Any]) -> list[str]:
    return [
        key
        for key in ("unsafe_release", "impeding", "track_limits", "safety_car", "unsafe_rejoin")
        if predicates.get(key) is True
    ]


def _vote_strict(predicates: dict[str, Any], rules: dict[str, Any], cites: list[dict[str, Any]]) -> str:
    if predicates.get("use_title_prior") is True and not cites:
        return "REVIEW"
    breaches = _procedural_breaches(predicates)
    if predicates.get("unsafe_release") or predicates.get("safety_car"):
        return "PENALTY"
    if predicates.get("impeding"):
        return "PENALTY" if predicates.get("sanction_doc") else "REVIEW"
    if predicates.get("track_limits") or predicates.get("unsafe_rejoin"):
        return "PENALTY"
    if predicates.get("forced_off_track"):
        if predicates.get("alleged"):
            return "NFA"
        return "PENALTY"
    if breaches:
        return "PENALTY"
    if predicates.get("collision") is True:
        both = predicates.get("both_braking") is True
        local = both and not predicates.get("closing_hard") and not predicates.get("speed_delta_large")
        gap = predicates.get("gap_m")
        if local:
            return "NFA"
        if predicates.get("significant_overlap") is True or (gap is not None and float(gap) <= 3.5):
            return "PENALTY"
        if predicates.get("closing_hard") or predicates.get("speed_delta_large"):
            return "PENALTY"
        return "REVIEW"
    if predicates.get("collision") is None:
        return "REVIEW"
    return "NFA"


def _vote_let_them_race(predicates: dict[str, Any], rules: dict[str, Any], cites: list[dict[str, Any]]) -> str:
    if predicates.get("unsafe_release") or predicates.get("safety_car"):
        return "PENALTY"
    if predicates.get("impeding"):
        return "PENALTY" if predicates.get("sanction_doc") else "REVIEW"
    if predicates.get("track_limits") or predicates.get("unsafe_rejoin"):
        return "PENALTY"
    if predicates.get("forced_off_track"):
        return "NFA" if predicates.get("alleged") else "PENALTY"
    if predicates.get("collision") is True:
        both = predicates.get("both_braking") is True
        gentle = both and not predicates.get("closing_hard") and not predicates.get("speed_delta_large")
        if gentle:
            return "NFA"
        if (
            not predicates.get("significant_overlap")
            and not predicates.get("closing_hard")
            and not predicates.get("speed_delta_large")
        ):
            return "NFA"
        if predicates.get("significant_overlap") is True:
            return "PENALTY"
        if predicates.get("closing_hard") or predicates.get("speed_delta_large"):
            return "PENALTY"
        return "REVIEW"
    if predicates.get("collision") is None:
        return "REVIEW"
    return "NFA"


def _vote_data(predicates: dict[str, Any], rules: dict[str, Any], cites: list[dict[str, Any]]) -> str:
    if _procedural_breaches(predicates) or predicates.get("forced_off_track"):
        return "PENALTY" if rules.get("suggested_verdict") in {"PENALTY", "REVIEW"} else "REVIEW"
    collision = predicates.get("collision")
    if collision is None:
        return "REVIEW"
    if collision is not True:
        return "NFA"
    both = predicates.get("both_braking") is True
    gentle = both and not predicates.get("closing_hard") and not predicates.get("speed_delta_large")
    gap = predicates.get("gap_m")
    if gentle:
        return "NFA"
    if predicates.get("significant_overlap") is True or (gap is not None and float(gap) <= 3.5):
        return "PENALTY"
    if predicates.get("closing_hard") or predicates.get("speed_delta_large"):
        return "PENALTY"
    return "NFA" if gentle else "REVIEW"


def _reason_for(
    persona: str,
    position: str,
    predicates: dict[str, Any],
    rules: dict[str, Any],
    cites: list[dict[str, Any]],
) -> str:
    facts = ", ".join(_fact_lines(predicates)) or "sin metricas suficientes"
    cite = _cite_lines(cites, limit=1)
    tail = f" Fuente: {cite[0]}." if cite else ""
    if persona == "Strict":
        return f"Strict aplica el criterio mas severo permitido por los hechos: {position} ({facts}).{tail}"
    if persona == "LetThemRace":
        return f"LetThemRace evita sancionar contacto ambiguo: {position} ({facts}).{tail}"
    trace = rules.get("suggested_verdict")
    return f"Data se limita a la telemetria: {position} ({facts}; capa simbolica={trace}).{tail}"


def tally_votes(votes: list[dict[str, Any]]) -> dict[str, Any]:
    """Mayoria 2/3; cualquier empate o trio dividido es REVIEW."""
    counts = Counter(v.get("position") for v in votes if v.get("position") in VERDICTS)
    if not counts:
        return {"verdict": "REVIEW", "counts": {}, "tie": True, "consensus": "no_votes"}
    top = counts.most_common()
    winner, count = top[0]
    tie = count < 2 or (len(top) > 1 and top[1][1] == count)
    if tie:
        return {
            "verdict": "REVIEW",
            "counts": dict(counts),
            "tie": True,
            "consensus": "split" if count == 1 else "tie",
        }
    consensus = "unanimous" if count == len(votes) else "majority"
    return {"verdict": winner, "counts": dict(counts), "tie": False, "consensus": consensus}


def run_panel(
    predicates: dict[str, Any],
    rules: dict[str, Any],
    cited_articles: list[dict[str, Any]] | None = None,
    *,
    llm_voter: LLMVoter | None = None,
) -> dict[str, Any]:
    cites = cited_articles or []
    evidence = {
        "predicates": {
            k: v
            for k, v in predicates.items()
            if k not in {"rag_query_seeds", "provenance"}
        },
        "rules": {
            "suggested_verdict": rules.get("suggested_verdict"),
            "fired_rules": rules.get("fired_rules") or [],
        },
        "cited_articles": _cite_lines(cites),
    }
    votes: list[dict[str, Any]] = []
    mode = "llm" if llm_voter is not None else "deterministic"
    deterministic = {
        "Strict": _vote_strict,
        "LetThemRace": _vote_let_them_race,
        "Data": _vote_data,
    }
    for persona in PERSONAS:
        if llm_voter is not None:
            try:
                raw = llm_voter(persona, evidence)
                position = str((raw or {}).get("position") or "REVIEW")
                if position not in VERDICTS:
                    position = "REVIEW"
                rationale = str((raw or {}).get("rationale") or "")[:500]
                votes.append({"agent": persona, "position": position, "rationale": rationale or "Voto sin razon."})
                continue
            except Exception as exc:  # noqa: BLE001 - un fallo del LLM no puede ocultarse
                votes.append(
                    {
                        "agent": persona,
                        "position": "REVIEW",
                        "rationale": f"Fallo del votante LLM: {type(exc).__name__}: {exc}"[:300],
                    }
                )
                continue
        position = deterministic[persona](predicates, rules, cites)
        votes.append(
            {
                "agent": persona,
                "position": position,
                "rationale": _reason_for(persona, position, predicates, rules, cites),
            }
        )
    tally = tally_votes(votes)
    return {
        "mode": mode,
        "votes": votes,
        "counts": tally["counts"],
        "verdict": tally["verdict"],
        "consensus": tally["consensus"],
        "tie": tally["tie"],
        "requires_human_review": tally["verdict"] == "REVIEW" or tally["tie"],
    }
