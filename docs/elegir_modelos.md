# Elegir modelo y proveedor (y por qué no basta con mirar el precio)

Este documento existe porque el camino "cambio el modelo y ya está" tiene cuatro trampas que
costaron tiempo real. Están todas medidas.

## 1. El proyecto no está atado a un proveedor

Todos los proveedores soportados exponen la **API de OpenAI**, así que no hay dependencia nueva:
solo cambia `base_url` + clave + nombre del modelo. El registro vive en **`src/common/llm.py`** y
resuelve **modelo por ROL**, porque cada rol tiene requisitos distintos:

| Rol | Para qué | Lo que exige |
|---|---|---|
| `rag_answer` | Responder citando el reglamento | Calidad y fidelidad a las fuentes |
| `judge` | Evaluar (Ragas y el juez de relevancia) | Criterio estable; es donde más tokens se gastan |
| `router` | Clasificar la intención | Rápido y barato; **salida estructurada** |
| `translation` | Traducir ES→EN antes de recuperar | Rápido y barato |
| `agent` | Agente de telemetría | **Function calling** fiable |

```bash
# Ver qué modelo usa cada rol y si falta alguna clave
uv run python scripts/check_keys.py

# Listar los modelos que expone tu suscripción
uv run python scripts/check_keys.py --list-models
```

Variables (lo más específico manda):

```bash
LLM_PROVIDER=opencode          # global
LLM_MODEL=gpt-6-luna           # global
LLM_JUDGE_MODEL=deepseek-v4-pro  # solo el juez
LLM_RAG_ANSWER_PROVIDER=groq     # solo la generación, en otro proveedor
```

Variables heredadas que se siguen respetando: `GROQ_MODEL` (→ `rag_answer`), `EVAL_LLM_MODEL`
(→ `judge` y `translation`), `AGENT_LLM_MODEL` (→ `agent`). **Ojo:** solo se aplican si el proveedor
sigue siendo Groq, porque son nombres de modelos de Groq. Arrastrarlos a otro proveedor daría 404;
hay un test de regresión para eso.

## 2. Que el modelo exista no significa que sirva

`gpt-6-luna` estaba en el catálogo y es el más barato del plan. Eso no dice nada sobre lo que de
verdad importa aquí. **`scripts/probe_model.py`** comprueba cuatro cosas con llamadas reales:

```bash
uv run python scripts/probe_model.py gpt-6-luna glm-5.3-flash deepseek-v4-pro
```

| Prueba | Qué comprueba | Por qué importa |
|---|---|---|
| `catalogo` | Que está en tu plan (no gasta tokens) | La tabla de precios de la plataforma incluye modelos que tu plan no sirve |
| `chat` | Que responde | Lo mínimo |
| `tools` | Que devuelve una llamada a herramienta bien formada | **Sin esto, el agente de telemetría no funciona** |
| `structured` | Que respeta un esquema Pydantic | Lo necesita el router |

Resultado medido (30 modelos en el plan Go):

| Modelo | endpoint | chat | tools | structured | coste de la sonda |
|---|---|---|---|---|---|
| **`gpt-6-luna`** | `/responses` | ✅ 2,8 s | ✅ | ✅ | **$0,00002** |
| `glm-5.3-flash` | `/chat/completions` | ✅ 3,3 s | ✅ | ❌ | $0,0001 |
| `deepseek-v4-pro` | `/chat/completions` | ✅ 1,5 s | ✅ | ❌ | $0,0013 |

`gpt-6-luna` es el único que pasa las cuatro y además es el más barato: **APTO para todos los roles**.

## 3. Trampa: cada familia de modelos usa un endpoint distinto

OpenCode Zen **no expone todo por `/chat/completions`**:

| Endpoint | Familias |
|---|---|
| `/chat/completions` (OpenAI) | `glm-*`, `kimi-*`, `minimax-*`, `deepseek-*`, `qwen3.8-max`, gratuitos |
| `/responses` (**API de Responses**) | `gpt-6-luna`, `gpt-5.*`, `grok-*`, `muse-spark` |
| `/messages` (formato **Anthropic**) | `claude-*`, `qwen3.5/3.6/3.7/3.8-flash` |
| `/models/<id>` (formato **Google**) | `gemini-*` |

Un `ChatOpenAI` habla `/chat/completions`. Con un modelo de otra familia, la respuesta es
`400 ModelProtocolUnsupported` — un error que no dice qué hacer. El registro lo resuelve solo:
detecta la familia, activa `use_responses_api` cuando toca, y para los formatos Anthropic/Google
da un **error explícito** diciendo que ese modelo necesita otro cliente.

## 4. Trampa: dos requisitos del plan Go que no se ven en el mensaje de error

OpenCode Go exige (documentado en <https://opencode.ai/docs/go/>):

1. **`x-opencode-session`**: un identificador **estable por conversación**. Sin él:
   `400 MissingSessionID` ("cannot be routed efficiently"). Se usa para enrutado y caché de prompt,
   así que conviene pasar el `thread_id` del agente o el id de la evaluación.
2. **Un `user-agent` propio** que identifique al cliente, no el de la librería HTTP.

Ambas van ya en el registro (`extra_headers` + `session_header`).

## 5. Trampa: la API de Responses devuelve el contenido como LISTA

Con `/chat/completions`, `respuesta.content` es una cadena. Con `/responses` es una **lista de
bloques**, y `str(respuesta.content)` devuelve la *representación de Python*, no el texto. Eso
rompía cuatro sitios en silencio, dos de ellos críticos:

- la **traducción** de la consulta (habría recuperado con basura en vez de con la traducción),
- la **extracción de la respuesta final** de la API del agente.

Arreglado con un único normalizador, **`message_text()`** en `src/common/llm.py`, para no repetir
el arreglo en cada llamante.

## 6. Trampa: los modelos de razonamiento y el presupuesto de tokens

`gpt-oss` (Groq) y varios modelos del plan Go se gastan los tokens **pensando** y devuelven
contenido vacío con la llamada en `200 OK` si el presupuesto es corto. Esto dio tres falsos
diagnósticos antes de identificarlo:

- la traducción "fallaba en silencio",
- `check_keys` marcaba la clave como rota,
- el sondeo daba `structured: FALLA` en modelos que sí lo soportan.

Regla: con modelos de razonamiento, `max_tokens` corto (16-300) no mide capacidad, mide suerte.
El sondeo usa ya presupuestos generosos para comparar en igualdad.

## 7. Cómo se elige, entonces

1. `check_keys.py --list-models` → qué tienes.
2. `probe_model.py <modelos>` → quién sirve para cada rol.
3. Fijar `LLM_*` en `.env`.
4. **Medir con la evaluación** (`evaluate.py`): el sondeo dice si *puede*, no si *acierta*.
   Para la respuesta final, la decisión la toma `retrieval_hit` / `citation_hit` / `relevancy`,
   no el precio ni la latencia.

El paso 4 es el que evita elegir por intuición: la suite de evaluación ya existe y compara modelos
en igualdad sobre los mismos 15 casos.
