"""Hito 1.5 - Evaluacion automatizada del FIA Virtual Steward.

De donde sale el ground truth
-----------------------------
No esta inventado ni generado por un LLM: sale de las **Stewards' Decisions reales**. Cada
decision trae su campo `Infringement`, que cita el articulo infringido, asi que se sabe cual es el
articulo correcto para cada incidente. De las 45 decisiones descargadas:

  - **15** citan articulos que EXISTEN en el corpus de reglamentos -> sirven de test.
  - 29 citan el Codigo Deportivo Internacional (Appendix L, Art 2(d)...), que NO esta en el
    corpus (son de otro documento de la FIA que no descargamos).

Esas 29 se descartan a proposito: preguntar por ellas mediria la falta de un documento, no la
calidad del sistema. Los tests tienen que poder responderse con lo que hay.

Que se mide, y por que asi
--------------------------
Groq **rechaza `n > 1`** y Ragas pide 3 generaciones para `answer_relevancy` y
`context_precision`, que devuelven `nan`. En vez de forzar la herramienta, se mide cada cosa con
el instrumento mas fiable disponible:

| Metrica | Como | Por que |
|---|---|---|
| `retrieval_hit` | Determinista: ¿esta el articulo correcto entre las fuentes? | Ground truth real, sin juez |
| `citation_precision` | Determinista: ¿las citas existen en las fuentes? | Anti-alucinacion (Hito 1.3) |
| `citation_hit` | Determinista: ¿cito el articulo correcto? | Mide el objetivo final |
| `faithfulness` | **Ragas** | Es el estandar y funciona con Groq |
| `context_recall` | **Ragas** | Idem |
| `answer_relevancy` | Juez propio (1 llamada, n=1) | Ragas no puede con Groq |

Uso:
    uv run python -m src.project1_virtual_steward.evaluate --build
    uv run python -m src.project1_virtual_steward.evaluate --run --limit 15
    uv run python -m src.project1_virtual_steward.evaluate --run --no-ragas --limit 5
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import time
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime

from src.common.llm import chat_model, message_text, resolve
from src.project1_virtual_steward.config import ROOT
from src.project1_virtual_steward.hybrid_retriever import citation_matches
from src.project1_virtual_steward.rag_chain import Answer, VirtualSteward

DECISIONS_PATH = ROOT / "data" / "processed" / "decisions.jsonl"
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
EVAL_SET_PATH = ROOT / "data" / "processed" / "eval_set.jsonl"
REPORT_PATH = ROOT / "data" / "outputs" / "evaluacion.json"

RELEVANCY_PROMPT = """You are grading a Formula 1 regulation assistant.

QUESTION:
{question}

ANSWER:
{answer}

Does the ANSWER actually address the QUESTION that was asked? Judge only relevance, not whether
the regulation is quoted correctly.

Reply with EXACTLY one line: "SCORE: <number from 0 to 1>" (1 = fully answers the question,
0 = does not address it at all). Nothing else."""


@dataclass
class EvalSample:
    """Un caso de prueba con su ground truth extraido de una decision real."""

    sample_id: str
    question: str
    reference: str
    expected_article: str
    source_decision: str
    event: str = ""
    year: int | None = None
    car: str = ""
    driver: str = ""
    fact: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class SampleResult:
    """Lo medido para una muestra, con el detalle necesario para auditar cada numero."""

    sample_id: str
    question: str
    expected_article: str
    answer: str = ""
    citations: list[str] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    retrieved_articles: list[str] = field(default_factory=list)
    # Texto de las fuentes recuperadas: lo necesita Ragas para medir fidelidad.
    retrieved_contexts: list[str] = field(default_factory=list)
    retrieval_hit: bool = False
    citation_hit: bool = False
    citation_precision: float | None = None
    answer_relevancy: float | None = None
    faithfulness: float | None = None
    context_recall: float | None = None
    latency_ms: float = 0.0
    error: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> SampleResult:
        """Reconstruye desde el informe, para reevaluar sin repetir las llamadas a la cadena."""
        campos = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in campos})


# --------------------------------------------------------------------------- #
# Construccion del conjunto de evaluacion
# --------------------------------------------------------------------------- #

def _resolved_or_none(role: str) -> str | None:
    """Modelo resuelto para un rol, o None si la configuracion es invalida. Para informes."""
    try:
        return resolve(role).model
    except Exception:
        return None


def corpus_articles() -> set[str]:
    """Todos los identificadores de articulo presentes en el corpus indexado."""
    articulos: set[str] = set()
    for chunk in _load_chunks():
        if chunk.get("sub_article"):
            articulos.add(chunk["sub_article"])
        if chunk.get("article"):
            articulos.add(chunk["article"])
    return articulos


_CHUNKS_CACHE: list[dict] | None = None


def _load_chunks() -> list[dict]:
    """Chunks en memoria (se cachea: se recorre el fichero varias veces por evaluacion)."""
    global _CHUNKS_CACHE
    if _CHUNKS_CACHE is None:
        _CHUNKS_CACHE = [
            json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
        ]
    return _CHUNKS_CACHE


def reference_from_corpus(article: str, max_chars: int = 1400) -> str:
    """Texto del articulo EN EL CORPUS, como respuesta de referencia.

    Esto importa mas de lo que parece. La primera version de la referencia incluia la sancion
    concreta de la decision real ("fined 100 EUR", "No further action"), que vive en el documento
    de la decision y NO en el corpus de reglamentos. `context_recall` pregunta si el contexto
    recuperado contiene lo necesario para la referencia: con esos datos dentro, era imposible de
    satisfacer y la metrica marcaba 0,024 sin que el sistema tuviera nada roto.

    La referencia tiene que ser algo que el corpus pueda aportar: lo que dice el articulo.
    """
    partes = [
        chunk["text"]
        for chunk in _load_chunks()
        if (chunk.get("sub_article") or chunk.get("article") or "") == article
    ]
    texto = "\n".join(partes).strip()
    return texto[:max_chars] if texto else f"Article {article} of the 2026 FIA F1 Regulations."


def find_in_corpus(citation: str, articulos: set[str]) -> str | None:
    """Devuelve el articulo del corpus que cubre la cita, o None si es de otro documento.

    Devuelve **el mas especifico**, no el primero que encaje. Importa: `citation_matches`
    acepta la coincidencia en ambos sentidos, asi que ante la cita `B1.6.3a` encajan tanto
    `B1` como `B1.6.3`. Recorrer un `set` da un orden arbitrario, de modo que sin ordenar
    explicitamente el ground truth podia quedar como `B1` y entonces CUALQUIER chunk de
    cualquier sub-articulo de B1 lo daria por acertado: la metrica se volvia regalada.
    """
    limpio = re.sub(r"\s*\(([a-z])\)$", r"\1", citation.strip().replace(" ", ""))
    if not limpio:
        return None
    coincidencias = [a for a in articulos if citation_matches(a, limpio.lower())]
    if not coincidencias:
        return None
    # Mas niveles primero (mas especifico); desempate estable por longitud y texto.
    return sorted(coincidencias, key=lambda a: (-len(a.split(".")), len(a), a))[0]


def build_eval_set(limit: int | None = None) -> list[EvalSample]:
    """Extrae los casos de prueba de las decisiones cuyo articulo existe en el corpus."""
    articulos = corpus_articles()
    samples: list[EvalSample] = []

    for line in DECISIONS_PATH.read_text(encoding="utf-8").splitlines():
        decision = json.loads(line)
        if not decision.get("articles_cited"):
            continue
        encontrados = [find_in_corpus(c, articulos) for c in decision["articles_cited"]]
        esperados = [e for e in encontrados if e]
        if not esperados:
            continue  # cita el Codigo Deportivo Internacional: no esta en el corpus

        hecho = (decision.get("fact") or decision.get("infringement") or "").strip()
        if len(hecho) < 15:
            continue

        evento = (decision.get("event") or "").strip()
        sesion = decision.get("session") or "the session"
        pregunta = (
            f"At the {evento}, during {sesion}, car {decision.get('car')} "
            f"({decision.get('driver')}): {hecho} "
            "Which provision of the FIA Formula 1 Regulations applies to this situation, "
            "and what does it establish?"
        )
        referencia = (
            f"Under Article {esperados[0]} of the 2026 FIA Formula 1 Regulations: "
            f"{reference_from_corpus(esperados[0])}"
        )
        samples.append(
            EvalSample(
                sample_id=decision["doc_id"],
                question=pregunta,
                reference=referencia,
                expected_article=esperados[0],
                source_decision=decision["doc_id"],
                event=evento,
                year=decision.get("year"),
                car=str(decision.get("car") or ""),
                driver=str(decision.get("driver") or ""),
                fact=hecho,
            )
        )
        if limit and len(samples) >= limit:
            break
    return samples


# --------------------------------------------------------------------------- #
# Metricas deterministas
# --------------------------------------------------------------------------- #

def deterministic_metrics(answer: Answer, sample: EvalSample) -> dict:
    """Metricas que no necesitan juez: se comparan identificadores contra el ground truth."""
    recuperados = [s.sub_article or s.article or "" for s in answer.sources]
    citados = list(answer.cited_articles)

    retrieval_hit = any(citation_matches(art, sample.expected_article.lower()) for art in recuperados)
    citation_hit = any(citation_matches(art, sample.expected_article.lower()) for art in citados)

    precision = None
    if answer.cited_articles:
        validos = len(answer.cited_articles)
        total = validos + len(answer.invalid_citations)
        precision = round(validos / total, 4) if total else None

    return {
        "retrieved_articles": recuperados,
        "citations": citados,
        "invalid_citations": list(answer.invalid_citations),
        "retrieval_hit": retrieval_hit,
        "citation_hit": citation_hit,
        "citation_precision": precision,
    }


# --------------------------------------------------------------------------- #
# Juez de relevancia (Ragas no puede usar n>1 con Groq)
# --------------------------------------------------------------------------- #

def judge_answer_relevancy(question: str, answer: str, llm) -> float | None:
    prompt = RELEVANCY_PROMPT.format(question=question, answer=answer[:3000])
    try:
        content = message_text(llm.invoke(prompt))
    except Exception:
        return None
    match = re.search(r"SCORE:\s*([01](?:\.\d+)?)", content)
    if not match:
        return None
    try:
        return max(0.0, min(1.0, float(match.group(1))))
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Metricas de Ragas
# --------------------------------------------------------------------------- #

def ragas_metrics(
    captured: list[SampleResult], samples: dict[str, EvalSample]
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """Ejecuta Ragas sobre lo ya capturado. Devuelve (medias, notas por caso).

    Las notas por caso importan: un promedio de 0,34 no dice nada util si no se puede ver QUE
    casos fallan. La primera version devolvia solo las medias, asi que el informe salia con la
    columna `faithfulness` a `None` en todos los casos: un caso mal medido era indistinguible de
    uno sin medir, que es justo lo que hay que poder distinguir.

    Se usa `RunConfig(max_workers=1)`: el plan gratuito de Groq limita peticiones por minuto y
    Ragas, por defecto, dispara 16 en paralelo -> 429 garantizado.
    """
    import warnings

    warnings.filterwarnings("ignore")
    from ragas import EvaluationDataset, RunConfig, SingleTurnSample, evaluate
    from ragas.llms import LangchainLLMWrapper

    from src.project1_virtual_steward import ragas_compat  # noqa: F401  (aplica el parche)

    valido = [r for r in captured if r.answer and not r.error]
    if not valido:
        return {}, {}

    llm = LangchainLLMWrapper(
        chat_model(
            "judge",
            temperature=0,
            # Los modelos de razonamiento se gastan los tokens PENSANDO antes de responder, y Ragas
            # pide salidas estructuradas largas (descompone la respuesta en afirmaciones y las
            # verifica una a una). Con un presupuesto corto devuelve LLMDidNotFinishException, que
            # parece un fallo del sistema evaluado y es del presupuesto del juez.
            # Configurable porque el valor suficiente depende del modelo.
            max_tokens=int(os.getenv("RAGAS_JUDGE_MAX_TOKENS", "4000")),
            max_retries=1,
        )
    )

    # El plan gratuito de Groq limita 8.000 tokens POR MINUTO. Los contextos completos hacian
    # que cada peticion de Ragas se acercara a ese techo y salpicaban 429. Se recortan.
    ragas_samples = []
    for result in valido:
        sample = samples[result.sample_id]
        contexts = [c[:1000] for c in result.retrieved_contexts[:4]]
        ragas_samples.append(
            SingleTurnSample(
                user_input=result.question,
                response=result.answer,
                retrieved_contexts=contexts or ["(sin fuentes recuperadas)"],
                reference=sample.reference,
            )
        )

    from ragas import metrics as R

    resultados: dict[str, float] = {}
    ids = [r.sample_id for r in valido]
    por_caso: dict[str, dict[str, float]] = {sid: {} for sid in ids}
    for nombre in ("faithfulness", "context_recall"):
        try:
            salida = evaluate(
                EvaluationDataset(samples=ragas_samples),
                metrics=[getattr(R, nombre)],
                llm=llm,
                run_config=RunConfig(max_workers=1, max_retries=2, timeout=180),
                raise_exceptions=False,
            )
            scores = (salida._scores_dict if hasattr(salida, "_scores_dict") else salida.scores)[nombre]
            limpios = [s for s in scores if s is not None and s == s]  # descarta nan
            if limpios:
                resultados[nombre] = round(statistics.mean(limpios), 4)
                resultados[f"{nombre}_n"] = len(limpios)
                resultados[f"{nombre}_nan"] = len(scores) - len(limpios)
            # Las notas van en el orden de `ragas_samples`, que sigue el orden de `valido`.
            for sid, score in zip(ids, scores, strict=True):
                if score is not None and score == score:
                    por_caso[sid][nombre] = round(float(score), 4)
        except Exception as exc:
            resultados[f"{nombre}_error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
    return resultados, por_caso


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="construye el conjunto de evaluacion")
    parser.add_argument("--run", action="store_true", help="ejecuta la evaluacion")
    parser.add_argument("--limit", type=int, default=15, help="numero de casos a evaluar")
    parser.add_argument("--pace", type=float, default=9.0, help="segundos entre llamadas al LLM")
    parser.add_argument("--no-ragas", action="store_true", help="solo metricas deterministas")
    parser.add_argument(
        "--only-ragas",
        action="store_true",
        help="reevalua con Ragas reutilizando las respuestas del informe (sin llamar a la cadena)",
    )
    args = parser.parse_args()

    if args.only_ragas:
        # Ragas es la parte lenta y fragil (limites de Groq). Poder repetirla sin volver a generar
        # las 15 respuestas ahorra minutos y llamadas cada vez que se ajusta una metrica.
        if not REPORT_PATH.exists():
            print("ERROR: no hay informe previo del que reutilizar las respuestas.")
            return 1
        previo = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        todos = [SampleResult.from_dict(d) for d in previo["results"]]
        anteriores = {r.sample_id: r.as_dict() for r in todos}
        # Se construye el conjunto COMPLETO: el informe guardado puede tener 15 casos y `--limit`
        # solo debe decidir cuantos se reevaluan, no cuales existen. Antes se construia con el
        # limite y los casos que faltaban reventaban con KeyError.
        muestras = build_eval_set(limit=None)
        indice = {s.sample_id: s for s in muestras}
        reevaluar = [r for r in todos if r.sample_id in indice]
        if args.limit:
            reevaluar = reevaluar[: args.limit]
        print(f"Reevaluando {len(reevaluar)} de {len(todos)} casos con Ragas...")
        medias, por_caso = ragas_metrics(reevaluar, indice)
        previo["summary"].update(medias)
        for result in todos:
            nuevos = por_caso.get(result.sample_id, {})
            anterior = anteriores.get(result.sample_id, {})
            for nombre in ("faithfulness", "context_recall"):
                # Se conserva el valor anterior si el rerun no trae uno nuevo. Un rerun que falla
                # (limite de tokens agotado, 429) no debe BORRAR lo que ya se habia medido: eso
                # convierte un fallo de red en una perdida de datos.
                if nuevos.get(nombre) is not None:
                    setattr(result, nombre, nuevos[nombre])
                elif anterior.get(nombre) is not None:
                    setattr(result, nombre, anterior[nombre])
        previo["results"] = [r.as_dict() for r in todos]
        previo["ragas_rerun_at"] = datetime.now(UTC).isoformat()
        REPORT_PATH.write_text(json.dumps(previo, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n=== RAGAS ===")
        for clave, valor in medias.items():
            print(f"  {clave:26s} {valor}")
        return 0

    if args.build:
        samples = build_eval_set(limit=None)
        EVAL_SET_PATH.parent.mkdir(parents=True, exist_ok=True)
        with EVAL_SET_PATH.open("w", encoding="utf-8") as handle:
            for sample in samples:
                handle.write(json.dumps(sample.as_dict(), ensure_ascii=False) + "\n")
        print(f"Conjunto de evaluacion: {len(samples)} casos -> {EVAL_SET_PATH.relative_to(ROOT)}")
        from collections import Counter

        for articulo, veces in Counter(s.expected_article for s in samples).most_common():
            print(f"  {articulo:12s} {veces}")
        return 0

    if not args.run:
        parser.print_help()
        return 0

    samples = build_eval_set(limit=args.limit)
    print(f"Casos de evaluacion: {len(samples)}")
    if not samples:
        print("ERROR: no hay casos. Ejecuta antes la ingesta (Hito 1.1).")
        return 1

    steward = VirtualSteward()
    llm_juez = None
    if not args.no_ragas:
        # El juez es su propio ROL: puede ser un modelo distinto del que genera, y de hecho
        # conviene que lo sea (juzgar y generar con el mismo modelo sesga la evaluacion).
        llm_juez = chat_model("judge", temperature=0, max_tokens=600, max_retries=0)

    resultados: list[SampleResult] = []
    indice = {s.sample_id: s for s in samples}

    print("\nEjecutando la cadena RAG sobre cada caso...")
    for posicion, sample in enumerate(samples, 1):
        if posicion > 1:
            time.sleep(args.pace)
        started = time.perf_counter()
        try:
            answer = steward.ask(sample.question, k=4, user_id="eval", session_id="hito-1-5")
        except Exception as exc:
            resultados.append(
                SampleResult(
                    sample_id=sample.sample_id,
                    question=sample.question,
                    expected_article=sample.expected_article,
                    error=f"{type(exc).__name__}: {str(exc)[:140]}",
                )
            )
            print(f"  [{posicion}/{len(samples)}] FALLO en {sample.sample_id}")
            continue

        metricas = deterministic_metrics(answer, sample)
        result = SampleResult(
            sample_id=sample.sample_id,
            question=sample.question,
            expected_article=sample.expected_article,
            answer=answer.text,
            retrieved_contexts=[s.text for s in answer.sources],
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            **metricas,
        )

        if llm_juez is not None:
            time.sleep(args.pace)
            result.answer_relevancy = judge_answer_relevancy(sample.question, answer.text, llm_juez)

        resultados.append(result)
        marca = "OK " if result.retrieval_hit else "no "
        print(
            f"  [{posicion}/{len(samples)}] {marca} esperado={sample.expected_article:10s} "
            f"recuperados={result.retrieved_articles[:3]}"
        )

    ok = [r for r in resultados if not r.error]
    resumen: dict = {
        "casos": len(resultados),
        "fallos": len(resultados) - len(ok),
        "retrieval_hit_rate": round(sum(r.retrieval_hit for r in ok) / len(ok), 4) if ok else None,
        "citation_hit_rate": round(sum(r.citation_hit for r in ok) / len(ok), 4) if ok else None,
    }
    precisiones = [r.citation_precision for r in ok if r.citation_precision is not None]
    if precisiones:
        resumen["citation_precision_mean"] = round(statistics.mean(precisiones), 4)
    relevancias = [r.answer_relevancy for r in ok if r.answer_relevancy is not None]
    if relevancias:
        resumen["answer_relevancy_mean"] = round(statistics.mean(relevancias), 4)

    if not args.no_ragas:
        print("\nEjecutando Ragas (faithfulness, context_recall)...")
        medias, por_caso = ragas_metrics(resultados, indice)
        resumen.update(medias)
        for result in resultados:
            for nombre, valor in por_caso.get(result.sample_id, {}).items():
                setattr(result, nombre, valor)

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "model": steward.model,
        # Se reporta el modelo REAL del juez, no la variable de entorno: si el juez se configura
        # con LLM_JUDGE_MODEL, leer EVAL_LLM_MODEL daria un informe que miente.
        "judge_model": _resolved_or_none("judge"),
        "summary": resumen,
        "results": [r.as_dict() for r in resultados],
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== RESUMEN ===")
    for clave, valor in resumen.items():
        print(f"  {clave:26s} {valor}")
    print(f"\nInforme: {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
