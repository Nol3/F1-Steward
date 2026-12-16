"""Hito 1.3 - Cadena RAG del FIA Virtual Steward, con citas verificables.

Que hace distinto a un RAG generico
-----------------------------------
En un dominio normativo la respuesta no vale si no se puede comprobar. Por eso:
  1. El contexto se ensambla con una cabecera numerada por fuente ([FUENTE 1], [FUENTE 2]...),
     y el prompt obliga a citar el numero de fuente Y el articulo literal.
  2. `verify_citations()` comprueba DESPUES de generar que cada articulo mencionado en la
     respuesta existe de verdad en las fuentes recuperadas. Un LLM se inventa numeros de
     articulo con total naturalidad; esta comprobacion es la que separa "suena bien" de
     "es correcto", y es la metrica que luego mide Ragas (Hito 1.5).
  3. Si el contexto no cubre la pregunta, el prompt pide decirlo explicitamente en vez de
     rellenar con conocimiento parametrico (faithfulness).

Se usa LCEL (`RunnableParallel` + `RunnablePassthrough`) para que el contexto y la pregunta
lleguen en paralelo al prompt y la cadena sea inspeccionable/trazable.

Uso:
    uv run python -m src.project1_virtual_steward.rag_chain --ask "What is the penalty for speeding in the pit lane?"
    uv run python -m src.project1_virtual_steward.rag_chain --ask "..." --k 6 --section B
    uv run python -m src.project1_virtual_steward.rag_chain --interactive
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from src.common.llm import chat_model
from src.project1_virtual_steward.config import (
    DEFAULT_LLM_MODEL,
    DEFAULT_MAX_TOKENS,
    ROOT,
)
from src.project1_virtual_steward.hybrid_retriever import (
    CLASSIC_SCHEME_RE,
    NEW_SCHEME_RE,
    HybridRetriever,
    RetrievedChunk,
    citation_matches,
)
from src.project1_virtual_steward.observability import Observability, TraceInfo, estimate_cost_usd
from src.project1_virtual_steward.query_expansion import QueryExpander
from src.project1_virtual_steward.query_translation import QueryTranslator

load_dotenv(ROOT / ".env")
SYSTEM_PROMPT = """Eres el asistente normativo de un comisario deportivo de Formula 1.

REGLAS ESTRICTAS:
1. Responde UNICAMENTE con lo que digan las FUENTES aportadas. No uses conocimiento externo.
2. Cita SIEMPRE el articulo literal tal como aparece en la fuente, con su seccion y ano.
   Formato: "Segun el Art. <id> del Reglamento (Seccion <X>, <ano>), ..." y anade [FUENTE n].
3. Si la pregunta menciona un articulo concreto, responde sobre ESE articulo y comprueba que
   las fuentes lo respaldan.
4. Si las fuentes NO contienen la respuesta, responde exactamente: "No encuentro base
   normativa para responder a eso en los documentos recuperados." y explica que falta.
   No inventes ni completes con conocimiento general.
5. No inventes numeros de articulo. Si dudas de un identificador, no lo cites.
6. Responde en el MISMO idioma en que esta escrita la PREGUNTA. Si la pregunta esta en
   ingles, respondes en ingles; si esta en espanol, en espanol. No mezcles idiomas.
7. Se preciso y breve: cita la norma y aplica al caso. Nada de relleno.

FUENTES:
{context}"""

USER_PROMPT = "{question}"


@dataclass
class Answer:
    """Respuesta del agente con su trazabilidad."""

    question: str
    text: str
    sources: list[RetrievedChunk] = field(default_factory=list)
    cited_articles: list[str] = field(default_factory=list)
    invalid_citations: list[str] = field(default_factory=list)
    model: str | None = None
    # Texto realmente usado para recuperar. Si la pregunta venia en espanol, aqui aparece su
    # traduccion al ingles: sin esto, el resultado es imposible de depurar.
    retrieval_text: str | None = None
    translated: bool = False
    # Observabilidad (Hito 1.4)
    trace: TraceInfo | None = None
    tokens: dict = field(default_factory=dict)
    cost_usd: float | None = None

    @property
    def citations_ok(self) -> bool:
        """True si todos los articulos citados existen en las fuentes recuperadas."""
        return not self.invalid_citations


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Ensambla el contexto numerado que vera el LLM.

    Se incluye la etiqueta de cita completa (ano, seccion, articulo, pagina) porque el modelo
    no debe deducirla: si no esta en el contexto, la inventara.
    """
    blocks = []
    for idx, chunk in enumerate(chunks, 1):
        blocks.append(
            f"[FUENTE {idx}] {chunk.citation}\n"
            f"{'Titulo: ' + chunk.article_title if chunk.article_title else ''}\n"
            f"{chunk.text}"
        )
    return "\n\n".join(blocks) if blocks else "(sin fuentes recuperadas)"


def verify_citations(text: str, sources: list[RetrievedChunk]) -> tuple[list[str], list[str]]:
    """Separa los articulos citados en la respuesta en validos e inventados.

    Devuelve (validos, invalidos). Es la comprobacion anti-alucinacion del proyecto.
    """
    mentioned: set[str] = set()
    for candidate in NEW_SCHEME_RE.findall(text):
        mentioned.add(candidate.lower())
    for match in CLASSIC_SCHEME_RE.finditer(text):
        prefix = text[: match.start()]
        if re.search(r"(?:art(?:iculo)?\.?|art\.)\s*$", prefix, re.IGNORECASE):
            mentioned.add(match.group(1).lower())

    source_keys = [s.sub_article or s.article or "" for s in sources]
    valid, invalid = [], []
    for wanted in sorted(mentioned):
        if any(citation_matches(key, wanted) for key in source_keys if key):
            valid.append(wanted)
        else:
            invalid.append(wanted)
    return valid, invalid


class VirtualSteward:
    """Cadena RAG sobre los reglamentos de la FIA."""

    def __init__(
        self,
        retriever: HybridRetriever | None = None,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        max_retries: int = 2,
        llm=None,
        translator: QueryTranslator | None = None,
        expander: QueryExpander | None = None,
        observability: Observability | None = None,
    ) -> None:
        self.retriever = retriever or HybridRetriever()
        self.translator = translator or QueryTranslator()
        self.expander = expander or QueryExpander()
        self.obs = observability or Observability()
        if llm is not None:
            # Inyectable para tests: permite validar el montaje de la cadena y la
            # verificacion de citas sin red ni clave.
            self.llm = llm
            self.model = model or getattr(llm, "model_name", None) or DEFAULT_LLM_MODEL
        else:
            # El proveedor y el modelo salen del registro por rol (`src/common/llm.py`): cambiarlos
            # es una variable de entorno, no un cambio de codigo. `model` solo se usa si el
            # llamante quiere forzar uno concreto.
            self.llm = chat_model(
                "rag_answer",
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=120,
                # En uso normal interesa reintentar; en un BENCHMARK no, porque los reintentos
                # silenciosos esconden el 429 y meten el backoff dentro de la latencia medida.
                max_retries=max_retries,
            )
            # El nombre REAL del modelo usado: antes era lo que se habia pedido, que puede no ser
            # lo que se uso (por ejemplo si el modelo viene del .env y no del argumento).
            self.model = getattr(self.llm, "model_name", None) or model or DEFAULT_LLM_MODEL
        self.prompt = ChatPromptTemplate.from_messages(
            [("system", SYSTEM_PROMPT), ("human", USER_PROMPT)]
        )

    def retrieve(self, question: str, k: int = 5, expand: bool = True, **filters) -> list[RetrievedChunk]:
        """Recupera los k mejores chunks para `question`, expandida si procede.

        La expansion generadora de synonymos es un prerrequisito de la RECUPERACION (Mejora
        nº 1): si `question` es inglés, `translator` no hace nada y la expansión es la unica
        via para atacar la desalineacion lexica medida en el Hito 1.5. Fusionar los
        candidatos de cada variante y pedir el top-k DESPUES (no antes) mantiene 'k'
        significativo: lo que llega al prompt es siempre k fuentes, solo que elegidas entre
        mas candidatos provenientes de mas redacciones.
        """
        candidates_final = []
        if expand:
            queries = self.expander.expand(question).queries
        else:
            queries = [question]
        for variante in queries:
            candidates_final = self._merge_candidates(
                candidates_final, self.retriever.query(variante, k=k, **filters)
            )
        # Fusion por mejor score; luego top-k.
        candidates_final.sort(key=lambda c: c.score, reverse=True)
        return candidates_final[:k]

    @staticmethod
    def _merge_candidates(acumulado: list[RetrievedChunk], nuevos: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """Une candidatos de varias variantes conservando el de MAYOR score por chunk_id."""
        por_id = {c.chunk_id: c for c in acumulado}
        for chunk in nuevos:
            previo = por_id.get(chunk.chunk_id)
            if previo is None or chunk.score > previo.score:
                por_id[chunk.chunk_id] = chunk
        return list(por_id.values())

    def ask(
        self,
        question: str,
        k: int = 5,
        show_context: bool = False,
        user_id: str | None = None,
        session_id: str | None = None,
        trace_tags: list[str] | None = None,
        extra_callbacks: list | None = None,
        **filters,
    ) -> Answer:
        """Responde a `question` citando los articulos recuperados.

        La pregunta puede venir en espanol: se recupera con su traduccion al ingles (el corpus
        esta en ingles y BM25/reranker son monolingues) pero se RESPONDE en el idioma original,
        asi que al LLM se le pasa la pregunta tal cual la escribio el usuario.

        La ejecucion queda trazada a la vez en LangSmith y Langfuse (Hito 1.4).
        """
        translated = self.translator.translate(question)
        sources = self.retrieve(translated.retrieval_text, k=k, **filters)
        if not sources:
            return Answer(
                question=question,
                text="No hay documentos recuperados para esa consulta con los filtros aplicados.",
                sources=[],
                model=self.model,
                retrieval_text=translated.retrieval_text,
                translated=translated.translated,
            )

        # LCEL: contexto y pregunta en paralelo, luego prompt -> LLM -> texto.
        lcel = (
            {
                "context": lambda payload: format_context(payload["sources"]),
                "question": lambda payload: payload["question"],
            }
            | self.prompt
            | self.llm
            | StrOutputParser()
        )

        self.obs.usage.reset()
        with self.obs.trace(
            name="virtual-steward.ask",
            user_id=user_id,
            session_id=session_id,
            tags=trace_tags,
            input_data={"question": question, "retrieval_text": translated.retrieval_text},
            metadata={
                "k": k,
                "retrieved_sources": len(sources),
                "top_article": sources[0].sub_article or sources[0].article,
                "translated": translated.translated,
                "filters": {key: str(value) for key, value in filters.items()},
                "model": self.model,
            },
        ) as trace_info:
            # `run_name` y `metadata` van tambien al config para que LangSmith etiquete la
            # ejecucion igual que Langfuse. Sin esto, los runs de LangSmith son anonimos
            # ("RunnableSequence") y no hay forma de cruzarlos con las trazas de Langfuse.
            langsmith_metadata = {
                "user_id": user_id or "",
                "session_id": session_id or "",
                "top_article": sources[0].sub_article or sources[0].article,
                "k": k,
                "langfuse_trace_id": trace_info.langfuse_trace_id or "",
            }
            text = lcel.invoke(
                {"question": question, "sources": sources},
                config={
                    "callbacks": self.obs.callbacks() + list(extra_callbacks or []),
                    "run_name": "virtual-steward.ask",
                    "tags": trace_tags or self.obs.tags,
                    "metadata": langsmith_metadata,
                },
            )
            valid, invalid = verify_citations(text, sources)
            usage = self.obs.usage.as_dict()
            answer_text = text.strip()
            self.obs.set_current_output(answer_text)
            self.obs.set_current_metadata(
                cited_articles=valid,
                invalid_citations=invalid,
                citations_ok=not invalid,
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
            )

        return Answer(
            question=question,
            text=text.strip(),
            sources=sources,
            cited_articles=valid,
            invalid_citations=invalid,
            model=self.model,
            retrieval_text=translated.retrieval_text,
            translated=translated.translated,
            trace=trace_info,
            tokens=usage,
            cost_usd=estimate_cost_usd(
                self.model, usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            ),
        )


def render(result: Answer, show_context: bool = False) -> str:
    lines = [result.text, ""]
    if result.translated and result.retrieval_text and result.retrieval_text != result.question:
        lines.append(f"(recuperado con la traduccion: {result.retrieval_text})")
        lines.append("")
    if result.cited_articles:
        lines.append(f"Articulos citados y verificados: {', '.join(result.cited_articles)}")
    if result.invalid_citations:
        lines.append(
            f"AVISO - citas que NO estan en las fuentes recuperadas: {', '.join(result.invalid_citations)}"
        )
    if result.tokens:
        tokens = ", ".join(f"{key}={value}" for key, value in result.tokens.items() if value)
        cost = f", coste estimado ${result.cost_usd:.6f}" if result.cost_usd is not None else ""
        lines.append(f"Consumo: {tokens}{cost}")
    if result.trace:
        where = []
        if result.trace.langsmith_enabled:
            where.append("LangSmith")
        if result.trace.langfuse_trace_id:
            where.append(f"Langfuse ({result.trace.langfuse_trace_id})")
        if where:
            lines.append(f"Trazado en: {' y '.join(where)} | {result.trace.latency_ms:.0f} ms")
        if result.trace.langfuse_url:
            lines.append(f"Traza: {result.trace.langfuse_url}")
    lines.append("")
    lines.append("Fuentes:")
    for idx, source in enumerate(result.sources, 1):
        lines.append(f"  [FUENTE {idx}] {source.citation}")
        if show_context:
            lines.append(f"      {source.text[:300].replace(chr(10), ' ')}...")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ask", help="pregunta a resolver")
    parser.add_argument("--interactive", action="store_true", help="modo conversacional")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--section", help="filtra por seccion (A/B/C/F)")
    parser.add_argument("--year", type=int)
    parser.add_argument("--show-context", action="store_true", help="muestra el texto de las fuentes")
    parser.add_argument("--no-trace", action="store_true", help="desactiva el trazado en LangSmith/Langfuse")
    parser.add_argument("--user-id", help="identificador de usuario para las trazas")
    parser.add_argument("--session-id", help="identificador de sesion para las trazas")
    args = parser.parse_args()

    if not args.ask and not args.interactive:
        parser.print_help()
        return 0

    observability = None
    if args.no_trace:
        from src.project1_virtual_steward.observability import Observability as _Obs

        observability = _Obs(langsmith=False, langfuse=False)
    steward = VirtualSteward(observability=observability)
    filters = {key: value for key, value in (("section", args.section), ("year", args.year)) if value}

    if args.ask:
        result = steward.ask(
            args.ask, k=args.k, user_id=args.user_id, session_id=args.session_id, **filters
        )
        print(f"\nPregunta: {args.ask}\n")
        print(render(result, show_context=args.show_context))
        steward.obs.flush()
        return 1 if result.invalid_citations else 0

    print("Modo interactivo. Escribe 'salir' para terminar.")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"salir", "exit", "quit", ""}:
            break
        result = steward.ask(
            question, k=args.k, user_id=args.user_id, session_id=args.session_id, **filters
        )
        print()
        print(render(result, show_context=args.show_context))
    steward.obs.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
