"""Orquestador del triaje deterministico: cinematica -> predicados -> reglas -> panel."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from typing import Any

from src.incident_triage.kinematics import compute_kinematics
from src.incident_triage.panel import run_panel
from src.incident_triage.predicates import build_predicates, build_query_seeds
from src.incident_triage.rules import RULE_VERSION, evaluate_rules
from src.incident_triage.similar import find_similar

DISCLAIMER = (
    "Triaje determinista de apoyo: no es una decision oficial ni asesoramiento legal. "
    "El veredicto final y la sancion los firma una persona."
)


def pack_hash(pack: dict[str, Any]) -> str:
    """Huella estable del pack de entrada (sin mirar `truth`)."""
    clone = {k: v for k, v in pack.items() if k not in {"truth", "gold", "label"}}
    canonical = json.dumps(clone, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def analyze_pack(
    pack: dict[str, Any],
    *,
    use_title_prior: bool = False,
    category: str | None = None,
    cited_articles: list[dict[str, Any]] | None = None,
    citation_provider: Callable[[list[str], dict[str, Any]], list[dict[str, Any]]] | None = None,
    similar_candidates: Iterable[dict[str, Any]] | None = None,
    top_k_similar: int = 5,
    llm_voter: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    contact_t: float = 0.0,
) -> dict[str, Any]:
    """Devuelve el bundle explicable completo de un pack, sin red ni claves."""
    if not isinstance(pack, dict):
        raise ValueError("pack debe ser un objeto JSON")
    title = str(pack.get("title") or "") if use_title_prior else None
    effective_category = category if category is not None else pack.get("category")
    if use_title_prior is False and category is None and isinstance(pack.get("category"), str):
        effective_category = pack["category"]

    kinematics = compute_kinematics(pack, contact_t=contact_t)
    predicates = build_predicates(
        kinematics,
        title_hints=title or str(pack.get("title") or ""),
        category=effective_category if isinstance(effective_category, str) else None,
        use_title_prior=use_title_prior,
    )
    cites = list(cited_articles or [])
    seeds = build_query_seeds(
        predicates,
        category=predicates.get("category"),
        title=title,
        use_title_prior=use_title_prior,
    )
    if citation_provider is not None and not cites:
        cites = list(citation_provider(seeds, predicates) or [])
    rules = evaluate_rules(predicates, cited_articles=cites)
    panel = run_panel(predicates, rules, cites, llm_voter=llm_voter)

    candidates = list(similar_candidates or [])
    similar = find_similar(kinematics, candidates, k=top_k_similar) if candidates else []

    return {
        "incident_id": str(pack.get("incident_id") or "sin-id"),
        "pack_hash": pack_hash(pack),
        "verdict": panel["verdict"],
        "symbolic_verdict": rules["suggested_verdict"],
        "requires_human_review": panel["requires_human_review"],
        "human_signoff_required": True,
        "title_used": bool(use_title_prior),
        "rules_version": RULE_VERSION,
        "kinematics": kinematics,
        "predicates": predicates,
        "rules": rules,
        "panel": panel,
        "similar": similar,
        "query_seeds": seeds,
        "citations": cites,
        "citations_available": bool(cites),
        "disclaimer": DISCLAIMER,
    }
