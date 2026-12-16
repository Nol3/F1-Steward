# Comparativa LangSmith vs Langfuse (Hito 1.4)

Medido sobre el mismo proyecto, la misma cadena RAG y las mismas ejecuciones. No es una
comparativa de folleto: todo lo que sigue salió de montar los dos y pelearse con ellos.

## 1. Cómo se activa cada uno: la diferencia arquitectónica

Esta es **la** diferencia que determina todo lo demás.

| | LangSmith | Langfuse |
|---|---|---|
| Mecanismo | Variables de entorno | Callback explícito |
| Código a tocar | Ninguno | `config={"callbacks": [CallbackHandler()]}` |
| Granularidad | Todo lo que sea un `Runnable` | Solo lo que decidas instrumentar |
| Dónde se decide | Al arrancar el proceso | Por invocación |
| Trazar solo una parte | Hay que cambiar el entorno | Se pasa el callback o no se pasa |

```python
# LangSmith: basta con el entorno, la cadena no se entera.
os.environ["LANGCHAIN_TRACING_V2"] = "true"
os.environ["LANGCHAIN_API_KEY"] = "lsv2_pt_..."

# Langfuse: hay que pasarlo en la ejecución.
from langfuse.langchain import CallbackHandler
chain.invoke(inputs, config={"callbacks": [CallbackHandler()]})
```

**Consecuencia práctica:** LangSmith es cómodo para "trazar todo sin pensar"; Langfuse es más
molesto de arrancar pero mucho más fino después. Para este proyecto usamos los dos a la vez y la
instrumentación vive en un único sitio (`observability.py`), así que el coste de tener ambos es
una línea.

## 2. Metadatos de usuario y sesión

LangSmith **no** propaga por sí solo quién pregunta ni a qué conversación pertenece: hay que
inyectarlo a mano en el `config` de cada invocación.

```python
chain.invoke(inputs, config={
    "run_name": "virtual-steward.ask",
    "tags": ["f1-llm-lab"],
    "metadata": {"user_id": "demo", "session_id": "demo-1"},
})
```

Langfuse tiene una noción de primera clase de traza con usuario, sesión y etiquetas
(`propagate_attributes(user_id=..., session_id=..., tags=[...])`), y eso hace que la interfaz
agrupe por sesión sin configurar nada.

Detalle que costó un rato: en Langfuse v4 **hacen falta dos contextos anidados**:

```python
with client.start_as_current_observation(name="ask", as_type="chain"):   # crea span ACTIVO
    with propagate_attributes(user_id=..., session_id=...):              # cuelga atributos
        chain.invoke(...)
```

Si solo se pone `propagate_attributes`, Langfuse avisa *"No active span in current context"* y la
traza se queda **sin id y sin metadatos**. `user_id`/`session_id` no los acepta
`start_as_current_observation` porque son atributos de *traza*, no de *span*.

## 3. Qué te da cada uno

| Necesidad | LangSmith | Langfuse |
|---|---|---|
| Árbol de ejecución (cadena → prompt → LLM → parser) | Sí | Sí |
| Coste por ejecución | Sí, con su tabla de precios | Sí, con la suya |
| Agrupar por usuario / sesión | Manual (metadatos) | Nativo |
| Feedback del usuario (👍/👎) | API de feedback | `create_score` (numérico, categórico, texto) |
| Prompts versionados | Sí | Sí |
| Evaluaciones (LLM as judge) | Sí | Sí, integra Ragas |
| Datasets y experimentos | Sí | Sí |
| Self-hosting | Solo planes de pago | **Gratis (MIT), vía Docker** |
| Límite del plan gratuito | 5.000 trazas/mes | 50.000 observaciones/mes o self-host sin límite |

Para este proyecto el desempate fue el **self-hosting**: Langfuse corre en Docker en esta máquina,
sin límite de trazas y sin que los datos salgan de aquí.

## 4. Trampas reales encontradas (no están en los tutoriales)

1. **LangSmith tiene dos nubes independientes.** Una clave creada en la región **EU** contra el
   endpoint de **EE. UU.** devuelve `403 Forbidden`, que parece "clave inválida" y no lo es. Se
   arregla con `LANGCHAIN_ENDPOINT=https://eu.api.smith.langchain.com`.

2. **`GET /api/v1/info` de LangSmith no valida nada.** Es un endpoint **público**: devuelve `200`
   incluso sin clave y con una clave inventada (comprobado). Un endpoint que sí autentica es
   `GET /api/v1/sessions`. Validar con el primero da falsos positivos.

3. **Langfuse v4 cambió el modelo de datos.** Las tablas `traces` y `observations` de ClickHouse
   siguen existiendo pero están **vacías**; los datos van a `events_full`/`events_core`. Y
   `GET /api/public/traces` devuelve `404 - not available on deployments running in Langfuse v4
   events_only mode`. No está roto: es el modelo nuevo. Verificar ingesta = mirar `events_full`.

4. **El callback de LangChain tiene que heredar de `BaseCallbackHandler`.** Un objeto propio con
   `on_llm_end` no basta: LangChain consulta `raise_error` al registrarlo y revienta con un
   `AttributeError` que no dice nada útil. Nos pasó con el medidor de tokens.

5. **`propagate_attributes` necesita un span activo** (ver §2).

## 5. Qué cuesta trazar

Misma cadena, mismas preguntas, cuatro modos. Detalle completo y reproducible en
`scripts/benchmark_observabilidad.py`; resultados en `data/outputs/benchmark_observabilidad.json`.

### 5.1 Medición aislada: la sobrecarga real es ~3 ms

Con un LLM de latencia fija y 30 iteraciones por modo (sin red, sin ruido del proveedor):

| Modo | Mediana | Desv. típica | Sobrecarga |
|---|---|---|---|
| sin trazado | 254,9 ms | 0,7 ms | — |
| LangSmith | 254,7 ms | 0,7 ms | **−0,2 ms (−0,1 %)** |
| Langfuse | 257,5 ms | 11,4 ms | **+2,6 ms (+1,0 %)** |
| ambos | 257,6 ms | 0,7 ms | **+2,7 ms (+1,1 %)** |

**Conclusión: trazar cuesta ~2,7 ms sobre una operación de 255 ms (1,1 %).** LangSmith no añade
nada medible porque envía las trazas desde un hilo en segundo plano con batching; Langfuse añade
~2,6 ms por el callback y la creación de spans.

Reproducir: `uv run python scripts/benchmark_observability.py --stub --iterations 30`

### 5.2 Medición de extremo a extremo: la señal se pierde en el ruido

Misma cadena contra el modelo real:

| Modo | n | Fallos | Mediana | Sobrecarga | Tokens in/out | Coste/consulta | Citas válidas |
|---|---|---|---|---|---|---|---|
| sin trazado | 4 | 0 | 3.297 ms | — | 1656 / 412 | $0,000557 | 50 % |
| LangSmith | 4 | 0 | 2.706 ms | −591 ms (−17,9 %) | 1720 / 336 | $0,000510 | 50 % |
| Langfuse | 4 | 0 | 3.170 ms | −127 ms (−3,8 %) | 1400 / 344 | $0,000468 | 75 % |
| ambos | 4 | 0 | 4.011 ms | +714 ms (+21,6 %) | 1400 / 414 | $0,000520 | 75 % |

**Estos números no permiten concluir nada sobre la sobrecarga, y es importante decirlo.** Con
cuatro muestras por modo, la varianza del propio proveedor (2,7–4 s de un tirón) es dos órdenes de
magnitud mayor que los 3 ms que cuesta instrumentar. La prueba está en el propio resultado:
LangSmith aparece un **18 % más rápido que no trazar**, que es físicamente imposible.

Lo que sí dicen con solidez:

- **Coste por consulta: ~$0,0005** (medio milésimo de dólar) con `gpt-oss-120b`, unos 1.400–1.700
  tokens de contexto entrando y ~340–410 saliendo. En el plan gratuito de Groq el coste real es 0;
  esta cifra es lo que costaría en pago.
- 1.400 tokens de entrada para responder sobre 4 chunks: el contexto es pequeño porque el
  reranker recorta bien. Es la ventaja de no meter telemetría ni documentos enteros en el prompt.

### 5.3 Lección metodológica (la que costó dos intentos)

El **primer** benchmark daba una sobrecarga de **+220 %** para todos los modos. No era trazar: era
el **rate limit** de Groq. Sin espaciar las llamadas, la tanda agotaba la cuota, cada petición se
reintentaba con backoff exponencial (hasta 15 s de espera) y lo que se medía era el backoff, no la
instrumentación.

Arreglos aplicados, y que conviene tener presentes en cualquier benchmark con APIs gratuitas:

1. **Espaciar las llamadas** (`--pace`, por defecto 10 s).
2. **`max_retries=0`** al medir: un 429 debe ser un fallo visible, no un reintento silencioso que
   infle la latencia.
3. **Registrar los fallos** en lugar de descartarlos, y avisar en el informe si los hay.

Y la conclusión de fondo: para medir algo de 3 ms, no se puede usar un instrumento con 2 s de
ruido. De ahí la medición aislada de §5.1.

## 6. Recomendación

- **Langfuse como sistema principal**: self-hosted, sin límite, con usuario/sesión nativos y
  `create_score` para el feedback del Hito 2.5.
- **LangSmith en paralelo**, porque su interfaz para inspeccionar el árbol de ejecución y montar
  evaluaciones es más cómoda, y su plan gratuito sobra para el desarrollo.
- El coste de tener los dos es **una línea de código**, porque la instrumentación está
  centralizada en `observability.py`. Si hubiera que elegir uno solo, Langfuse por el
  self-hosting; si el proyecto fuera a producción con presupuesto, LangSmith por ergonomía.
