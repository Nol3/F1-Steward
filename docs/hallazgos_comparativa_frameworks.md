# D-6 · Comparativa LangChain vs LlamaIndex (recuperación híbrida)

La comparativa de frameworks que el roadmap se propuso en el Hito 1.3 y quedó aparcada en
la auditoría ("construir una vez con LangChain; el port queda como trabajo futuro", decisión 8).

## Qué se comparó y cómo (y por qué así)

Para que la comparación sea justa, se aisló **el framework de recuperación** y nada más:

- **Mismos 1672 chunks** (`data/processed/chunks.jsonl`), producidos por la ingesta de
  LangChain. No se re-parten los PDFs con `SentenceSplitter`: re-partirlos cambiaría los
  fragmentos y la comparación dejaría de ser "mismo corpus, distinto framework".
- **Mismo modelo de embeddings** multilingual (`sentence-transformers/paraphrase-multilingual-mpnet-base-v2`)
  vía FastEmbed, en ambos. Mismo espacio vectorial.
- **Misma métrica** `retrieval_hit` (determinista: ¿está el artículo esperado entre las
  fuentes?) sobre los **mismos 15 casos** de `eval_set.jsonl`, k=4.

Tuberías equivalentes:
- LangChain: Qdrant (dense) + BM25 + `EnsembleRetriever` (RRF) + reranking FlashRank +
  citation boost.
- LlamaIndex (`src/project1_llamaindex/retriever.py`): `VectorStoreIndex` (dense) +
  `BM25Retriever` + `QueryFusionRetriever` con `mode="reciprocal_rerank"` (RRF) +
  citation boost (portado como `BaseNodePostprocessor`). FastEmbed idéntico.

## Resultado medido (15 casos, k=4)

| Framework | Modo | Aciertos | Tasa |
|---|---|---|---|
| LangChain | Híbrido puro (referencia §4.1) | 9/15 | **0,60** |
| **LlamaIndex** | Híbrido puro | **11/15** | **0,73** |

Medido por `scripts/benchmark_llamaindex.py` (recuperación pura, determinista, sin LLM),
volcado en `data/outputs/benchmark_llamaindex.json`.

**Los 4 que LlamaIndex puro pierde:** `B8.2.2`, `B4.1.1`, `B1.8.6`, `B1.6.3`.
**Los que LangChain puro perdía y LlamaIndex recupera:** `B1.6.2` (unsafe release).

## La conclusión honesta: no gana nadie (y eso es el hallazgo)

Los números son tan parecidos — y el patrón de fallos tan idéntico — que la lección NO es
"un framework es mejor", sino:

1. **El rendimiento lo decide el dominio, no el framework.** LlamaIndex puro sube de 9 a
   11 recuperando `B1.6.2`, pero pierde `B1.6.3` y `B1.8.6` que LangChain puro acertaba.
   El neto +2 no es una victoria: es que cada uno acierta un caso distinto del mismo grupo.
   Los casos que AMBOS fallan (`B4.1.1` impeding, `B8.2.2` unidad de potencia) son de
   **nivel de abstracción** — la decisión describe un incidente concreto y el artículo una
   regla general — y ningún framework los resuelve (ya se sabía del §4.1: la palanca ahí no
   es lexicalizar más).

2. **La ergonomía sí es distinta y ahí LlamaIndex muestra su vara más fina.** Portar el
   citation boost fue ~15 líneas de un `BaseNodePostprocessor`; el RRF viene en
   `QueryFusionRetriever` con un modo nativo (`reciprocal_rerank`) en vez de montarlo a mano
   (LangChain usa `EnsembleRetriever`, que ya trae la fusión). La contrapartida: LlamaIndex
   obliga a fijar un `Settings.llm` aunque `num_queries=1` no lo use, y su implementación de
   los LLM valida el nombre del modelo contra una lista blanca de OpenAI — **por eso no se
   pudo medir su expansión nativa** (`num_queries>1`) con el proveedor del proyecto
   (`glm-5.3-flash` no está en la lista y revienta `Unknown model`). El lenguaje de
   extensión nativa (embeddings, postprocesadores) es igual de directo en ambos.

## Qué sirve al post de la Fase 3

- Un dato comprobable: **dos frameworks distintos, con los mismos datos y embeddings,
  rinden igual en recuperación** (0,60 vs 0,73, casos cruzados). Eso es un argumento de
  madurez: "el nivel no está en la herramienta, está en la ingesta, el dominio y la
  medición".
- Documenta un límite honesto con evidencia: la expansión nativa de LlamaIndex no se
  midió porque su capa LLM no acepta el proveedor del plan; se dice, no se oculta.

## Coste

Recuperación pura → $0 de tokens (métricas deterministas). Las herramientas de LlamaIndex
no gastaron LLM en la comparativa medible.

## Limpieza

Los paquetes `llama-index*` quedaron en el grupo `rag` de `pyproject.toml` (versiones
fijadas por el lock de `uv`). Como son parte del resultado de D-6 (el port), se mantienen
como dependencia del proyecto, no como accidental.