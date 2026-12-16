"""Tests del triaje deterministico: cinematica, predicados, reglas, panel, vecinos y ablaciones."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.generar_packs_triage import _frames, build_packs  # noqa: E402
from src.incident_triage.kinematics import compute_kinematics, gap_series, summarize_for_prompt  # noqa: E402
from src.incident_triage.panel import run_panel, tally_votes  # noqa: E402
from src.incident_triage.predicates import (  # noqa: E402
    build_predicates,
    build_query_seeds,
    category_from_kinematics,
    infer_category,
    parse_alleged,
    parse_doc_kind,
)
from src.incident_triage.rules import RULE_VERSION, evaluate_rules  # noqa: E402
from src.incident_triage.similar import cosine_similarity, feature_vector, find_similar  # noqa: E402
from src.incident_triage.triage import DISCLAIMER, analyze_pack, pack_hash  # noqa: E402


def _pack(**kwargs) -> dict:
    defaults = dict(gap_start=5.0, gap_min=1.1, brake_a=False, brake_b=False, speed_a=220, speed_b=218)
    defaults.update(kwargs)
    return {
        "incident_id": "test-pack",
        "title": "Offence - car A causing a collision with car B",
        "cars": ["A", "B"],
        "telemetry": _frames(**defaults),
    }


# --------------------------------------------------------------------------- #
# Cinematica
# --------------------------------------------------------------------------- #

def test_cinematica_contacto_estrecho():
    kin = compute_kinematics(_pack())
    assert kin["collision_likely"] is True
    assert kin["significant_overlap"] is True
    assert kin["overlap_proxy"] is not None and kin["overlap_proxy"] > 0.8
    assert kin["both_braking"] is False
    assert kin["samples_a"] == kin["samples_b"] > 100
    assert kin["gap_m"] <= 1.2
    assert kin["warnings"] == []
    assert "gap=" in summarize_for_prompt(kin)


def test_cinematica_frenada_mutua_no_es_cierre_duro():
    kin = compute_kinematics(_pack(gap_start=4.2, gap_min=2.6, brake_a=True, brake_b=True, speed_a=200, speed_b=200))
    assert kin["both_braking"] is True
    assert kin["collision_likely"] is True
    assert kin["closing_hard"] is False
    assert kin["speed_delta_large"] is False
    assert kin["stop_distance_plausible"] in (True, False)


def test_cinematica_acepta_filas_largas():
    frames = _frames(gap_start=5.0, gap_min=1.1, brake_a=False, brake_b=False)
    rows = []
    for frame in frames:
        for car in ("A", "B"):
            row = {"t": frame["t"], "car": car, **frame[car]}
            rows.append(row)
    kin = compute_kinematics({"incident_id": "rows", "cars": ["A", "B"], "rows": rows})
    assert kin["collision_likely"] is True
    assert kin["gap_m"] <= 1.2
    assert kin["warnings"] == []


def test_cinematica_sin_telemetria_no_inventa():
    kin = compute_kinematics({"incident_id": "vacio", "cars": ["A", "B"]})
    assert kin["gap_m"] is None
    assert kin["collision_likely"] is None
    assert kin["both_braking"] is None
    assert any("sin telemetria" in w for w in kin["warnings"])


def test_cinematica_un_solo_coche_avisa():
    frames = _frames(gap_start=5.0, gap_min=1.1, brake_a=False, brake_b=False)
    solo = [{"t": f["t"], "A": f["A"]} for f in frames]
    kin = compute_kinematics({"incident_id": "uno", "cars": ["A"], "telemetry": solo})
    assert kin["collision_likely"] is None
    assert any("un solo coche" in w for w in kin["warnings"])
    assert gap_series({"cars": ["A"], "telemetry": solo}) == []


def test_gap_series_ordenada():
    series = gap_series(_pack(), steps=9)
    assert len(series) == 9
    assert [item["t"] for item in series] == sorted(item["t"] for item in series)


# --------------------------------------------------------------------------- #
# Predicados y seeds
# --------------------------------------------------------------------------- #

def test_predicados_por_defecto_no_usan_titulo():
    limpio = _pack(gap_start=20, gap_min=16, speed_a=150, speed_b=149)
    kin = compute_kinematics(limpio)
    preds = build_predicates(kin, title_hints=limpio["title"], use_title_prior=False)
    assert preds["collision"] is False
    assert preds["category"] is None
    assert preds["doc_kind"] == "unknown"
    assert preds["use_title_prior"] is False
    assert "category_flags" not in preds["provenance"]


def test_predicados_con_titulo_es_una_ablacion_explicita():
    limpio = _pack(gap_start=20, gap_min=16, speed_a=150, speed_b=149)
    kin = compute_kinematics(limpio)
    preds = build_predicates(kin, title_hints="Offence - car A causing a collision with car B", use_title_prior=True)
    assert preds["collision"] is True
    assert preds["category"] == "collision"
    assert preds["doc_kind"] == "offence"
    assert preds["sanction_doc"] is True
    assert preds["causing_collision"] is True
    assert "title" in preds["provenance"].get("collision", [])


def test_predicados_categoria_explicita_y_seeds():
    kin = compute_kinematics(_pack(gap_start=17, gap_min=15, speed_a=100, speed_b=99))
    preds = build_predicates(kin, category="unsafe_release")
    assert preds["unsafe_release"] is True
    assert preds["category"] == "unsafe_release"
    assert preds["provenance"]["category"] == ["explicit_category"]
    seeds = build_query_seeds(preds, category="unsafe_release")
    assert any("unsafe release" in seed.lower() for seed in seeds)
    assert len(seeds) == len({seed.lower() for seed in seeds})


def test_inferencia_de_categoria_y_titulo():
    assert infer_category("Decision - unsafe release from pit lane") == "unsafe_release"
    assert infer_category("Offence - impeding another driver") == "impeding"
    assert infer_category("Decision - track limits") == "track_limits"
    assert infer_category("Offence - car 5 forcing another driver off the track") in {"forced_off", "track_limits"}
    assert parse_doc_kind("Offence - car 5 causing a collision") == "offence"
    assert parse_doc_kind("Infringement - unsafe release") == "infringement"
    assert parse_doc_kind("Decision - incident with car 33") == "decision"
    assert parse_doc_kind("Something else") == "unknown"
    assert parse_alleged("Decision - alleged forcing a driver off the track") is True
    assert category_from_kinematics(compute_kinematics(_pack())) == "collision"


def test_predicados_vlm_solo_si_aporta_contacto():
    kin = compute_kinematics(_pack(gap_start=20, gap_min=16, speed_a=150, speed_b=149))
    preds = build_predicates(kin, vlm={"contact": True})
    assert preds["collision"] is True
    assert preds["provenance"]["collision"] == ["vlm"]
    assert preds["provenance"]["vlm"] == ["vlm"]


# --------------------------------------------------------------------------- #
# Reglas simbolicas
# --------------------------------------------------------------------------- #

def test_reglas_contacto_estrecho_penalty():
    result = analyze_pack(_pack())
    rules = result["rules"]
    assert rules["rules_version"] == RULE_VERSION
    assert rules["suggested_verdict"] == "PENALTY"
    assert any(
        rule["rule_id"] == "AL.IV.collision_tight" and rule["severity"] == "high"
        for rule in rules["fired_rules"]
    )
    assert any("Appendix L" in ref for rule in rules["fired_rules"] for ref in rule["references"])


def test_reglas_frenada_mutua_racing_incident():
    pack = _pack(gap_start=4.2, gap_min=2.6, brake_a=True, brake_b=True, speed_a=200, speed_b=200)
    result = analyze_pack(pack)
    assert result["rules"]["suggested_verdict"] == "NFA"
    assert any(rule["rule_id"] == "AL.IV.collision_mutual_braking" for rule in result["rules"]["fired_rules"])


def test_reglas_procedimiento_y_citas():
    kin = compute_kinematics(_pack(gap_start=17, gap_min=15, speed_a=100, speed_b=99))
    preds = build_predicates(kin, category="track_limits")
    rules = evaluate_rules(preds)
    assert rules["suggested_verdict"] == "PENALTY"
    assert any(rule["rule_id"] == "SR.track_limits" for rule in rules["fired_rules"])
    assert any(rule["rule_id"] == "RAG.missing_cites" for rule in rules["fired_rules"])
    rules_with_cite = evaluate_rules(preds, cited_articles=[{"article": "B1.6.3"}])
    assert not any(rule["rule_id"] == "RAG.missing_cites" for rule in rules_with_cite["fired_rules"])
    assert rules_with_cite["cited_article_ids"] == ["B1.6.3"]


def test_reglas_sin_datos_abstiene_review():
    kin = compute_kinematics({"incident_id": "vacio", "cars": ["A", "B"]})
    preds = build_predicates(kin)
    rules = evaluate_rules(preds)
    assert rules["suggested_verdict"] == "REVIEW"
    assert any(rule["rule_id"] == "DATA.missing_kinematics" for rule in rules["fired_rules"])
    assert rules["abstain"] is True


def test_reglas_decision_con_frenada_mutua_atenua():
    pack = _pack(gap_start=4.2, gap_min=2.6, brake_a=True, brake_b=True, speed_a=200, speed_b=200)
    pack["title"] = "Decision - incident between car A and car B"
    kin = compute_kinematics(pack)
    preds = build_predicates(kin, title_hints=pack["title"], use_title_prior=True)
    rules = evaluate_rules(preds)
    assert rules["suggested_verdict"] == "NFA"


# --------------------------------------------------------------------------- #
# Panel
# --------------------------------------------------------------------------- #

def test_panel_mayoria_y_empates():
    votes = [
        {"agent": "Strict", "position": "PENALTY"},
        {"agent": "LetThemRace", "position": "NFA"},
        {"agent": "Data", "position": "PENALTY"},
    ]
    tally = tally_votes(votes)
    assert tally == {"verdict": "PENALTY", "counts": {"PENALTY": 2, "NFA": 1}, "tie": False, "consensus": "majority"}
    split = tally_votes(
        [
            {"agent": "Strict", "position": "PENALTY"},
            {"agent": "LetThemRace", "position": "NFA"},
            {"agent": "Data", "position": "REVIEW"},
        ]
    )
    assert split["verdict"] == "REVIEW" and split["tie"] is True
    assert tally_votes([{"agent": "x", "position": "REVIEW"}] * 3)["consensus"] == "unanimous"
    assert tally_votes([])["verdict"] == "REVIEW"


def test_panel_determinista_consenso_en_los_packs():
    packs = build_packs()
    expected = {p["incident_id"]: p["truth"] for p in packs}
    for pack in packs:
        result = analyze_pack(pack)
        assert result["panel"]["mode"] == "deterministic"
        assert result["verdict"] == expected[pack["incident_id"]]
        assert len(result["panel"]["votes"]) == 3
        assert all(vote["rationale"] for vote in result["panel"]["votes"])
        assert result["requires_human_review"] is False


def test_panel_llm_voter_valido_invalido_y_fallo():
    result = analyze_pack(_pack())
    preds, rules, cites = result["predicates"], result["rules"], []

    def voter_ok(persona, evidence):
        assert "predicates" in evidence
        return {"position": "NFA", "rationale": f"{persona} dice NFA"}

    panel = run_panel(preds, rules, cites, llm_voter=voter_ok)
    assert panel["mode"] == "llm"
    assert panel["verdict"] == "NFA"

    def voter_malo(persona, evidence):
        return {"position": "NO_EXISTE", "rationale": "texto"}

    panel_malo = run_panel(preds, rules, cites, llm_voter=voter_malo)
    assert panel_malo["verdict"] == "REVIEW"
    assert all(v["position"] == "REVIEW" for v in panel_malo["votes"])

    def voter_rompe(persona, evidence):
        raise RuntimeError("proveedor caido")

    panel_roto = run_panel(preds, rules, cites, llm_voter=voter_rompe)
    assert panel_roto["verdict"] == "REVIEW"
    assert any("Fallo del votante LLM" in v["rationale"] for v in panel_roto["votes"])


# --------------------------------------------------------------------------- #
# Vecinos y orquestador
# --------------------------------------------------------------------------- #

def test_vecinos_por_cinematica():
    packs = build_packs()
    kines = {p["incident_id"]: compute_kinematics(p) for p in packs}
    vector = feature_vector(kines[packs[0]["incident_id"]])
    assert len(vector) == 8
    assert cosine_similarity(vector, vector) == 1.0
    assert cosine_similarity([0.0] * 8, vector) == 0.0
    assert cosine_similarity([1.0], vector) == 0.0

    candidates = [
        {"incident_id": pack["incident_id"], "kinematics": kines[pack["incident_id"]], "truth": pack["truth"]}
        for pack in packs
    ]
    similar = find_similar(kines[packs[0]["incident_id"]], candidates, k=3)
    assert len(similar) == 3
    assert all(item["incident_id"] != packs[0]["incident_id"] for item in similar)
    assert [item["score"] for item in similar] == sorted((item["score"] for item in similar), reverse=True)
    assert find_similar(kines[packs[0]["incident_id"]], [], k=3) == []


def test_analyze_pack_contrato_y_hash_sin_truth():
    pack = _pack()
    pack["truth"] = "PENALTY"
    with_truth = analyze_pack(pack)
    pack.pop("truth")
    without_truth = analyze_pack(pack)
    assert with_truth["pack_hash"] == without_truth["pack_hash"]
    assert pack_hash(pack) == without_truth["pack_hash"]
    assert len(without_truth["pack_hash"]) == 16
    assert without_truth["title_used"] is False
    assert without_truth["human_signoff_required"] is True
    assert without_truth["disclaimer"] == DISCLAIMER
    first_seed = without_truth["query_seeds"][0].lower()
    assert "regulations" in first_seed or "appendix" in first_seed
    assert "provenance" in without_truth["predicates"]


def test_analyze_pack_citation_provider_y_similares():
    calls: list[tuple[list[str], dict]] = []

    def provider(seeds, predicates):
        calls.append((list(seeds), dict(predicates)))
        return [{"article": "B1.6.3", "text": "Cita de prueba", "section": "B", "year": 2026}]

    result = analyze_pack(
        _pack(),
        citation_provider=provider,
        similar_candidates=[{"incident_id": "otro", "kinematics": compute_kinematics(_pack())}],
        top_k_similar=2,
    )
    assert calls and calls[0][0] and calls[0][1]["category"] == "collision"
    assert result["citations_available"] is True
    assert result["citations"][0]["article"] == "B1.6.3"
    assert result["similar"] and result["similar"][0]["incident_id"] == "otro"
    assert not any(rule["rule_id"] == "RAG.missing_cites" for rule in result["rules"]["fired_rules"])


def test_analyze_pack_entrada_invalida():
    import pytest

    with pytest.raises(ValueError):
        analyze_pack(["no", "es", "un", "dict"])  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# Generador y benchmark
# --------------------------------------------------------------------------- #

def test_generador_y_benchmark_sinteticos(tmp_path):
    from scripts.generar_packs_triage import main as generar_main
    from scripts.qa.evaluar_triage import run

    assert generar_main() == 0
    packs = build_packs()
    assert len(packs) == 8
    assert {p["truth"] for p in packs} == {"PENALTY", "NFA"}
    data = run()
    assert data["n"] == 8
    assert data["modes"]["full"]["agreement"] == 1.0
    assert data["modes"]["rules_only"]["agreement"] == 1.0
    assert data["modes"]["telemetry_only"]["ok"] == 5
    assert data["modes"]["title_prior"]["ok"] < data["modes"]["full"]["ok"]
    out = json.loads(json.dumps(data))
    assert out["modes"]["full"]["n"] == 8
