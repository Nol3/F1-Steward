# Cómo configurar las claves del proyecto

Aclaración de partida: **el proyecto no necesita ninguna clave para arrancar**. Los Hitos 0.1,
1.1 y 1.2 funcionan sin clave (los embeddings se generan en local). Las claves solo hacen falta
para **generar respuestas con un LLM** (Hito 1.3) y para **trazar** (Hito 1.4).

Ninguna clave debe pegarse en un chat ni subirse a git. Van en el fichero `F1/.env`, que ya
está en `.gitignore`.

---

## Resumen: qué hace falta y cuándo

| Hito | ¿Clave? | Qué |
|---|---|---|
| 0.1 Spike de datos | ❌ No | — |
| 1.1 Ingesta del corpus | ❌ No | — |
| 1.2 Búsqueda híbrida | ❌ No | Embeddings locales (BGE vía `fastembed`) |
| 1.3 Cadena RAG | ✅ **Sí** | 1 clave de LLM |
| 1.4 Observabilidad dual | ✅ Sí | Langfuse + LangSmith |
| 1.5 Evaluación Ragas | ✅ Sí (la misma del 1.3) | — |
| Proyecto 2 | ✅ Sí (la misma del 1.3) | — |

**Total: 1 clave obligatoria.** Las otras dos son opcionales y gratuitas.

---

## 1. Clave de LLM (obligatoria para el Hito 1.3)

### Opción recomendada: Groq

Elegida porque su free tier **no pide tarjeta** y da ~30 req/min y cientos/miles de peticiones
al día. Para un proyecto de desarrollo sobra.

1. Entra en **https://console.groq.com**
2. Regístrate con Google o GitHub (no pide tarjeta).
3. Menú lateral → **API Keys** → **Create API Key**.
4. Ponle nombre (`f1-llm-lab`) y copia la clave (empieza por `gsk_`). **Solo se muestra una vez.**
5. Pégala en `F1/.env`:
   ```
   GROQ_API_KEY=gsk_tu_clave_aqui
   GROQ_MODEL=openai/gpt-oss-120b
   ```

> ⚠️ **El catálogo de modelos de Groq cambia sin avisar.** El proyecto arrancó apuntando a
> `llama-3.3-70b-versatile`, que ya no existe en las cuentas nuevas; el modelo de generación
> pasó a `openai/gpt-oss-120b` y el de evaluación a `openai/gpt-oss-20b`. Si ves un error
> `404 - model does not exist`, no es la clave: es que el modelo se retiró. Consulta los
> disponibles con:
> ```bash
> uv run python -c "
> import os, requests; from dotenv import load_dotenv; load_dotenv()
> print([m['id'] for m in requests.get('https://api.groq.com/openai/v1/models',
>   headers={'Authorization': f\"Bearer {os.environ['GROQ_API_KEY']}\"}).json()['data']])"
> ```

> ⚠️ **`gpt-oss` son modelos de razonamiento**: gastan tokens "pensando" antes de responder.
> Con `max_tokens` bajo devuelven contenido **vacío** aunque la llamada sea correcta. Si
> integras uno, deja margen (>= 64 tokens) o el resultado parecerá roto sin serlo.

### Alternativa: Google Gemini

Mejor calidad de modelo, pero el free tier tiene topes diarios mucho más agresivos (del orden de
decenas de peticiones/día en los modelos grandes), lo que se queda corto cuando Ragas lanza
cientos de llamadas de evaluación.

1. Entra en **https://aistudio.google.com/apikey**
2. Inicia sesión con tu cuenta de Google → **Create API key**.
3. Pégala en `F1/.env`:
   ```
   GOOGLE_API_KEY=tu_clave_aqui
   ```

> Nota: no hace falta tener las dos. El código leerá la que esté presente.

---

## 2. Observabilidad (opcional, para el Hito 1.4)

### Langfuse — plan Hobby gratuito

1. Entra en **https://cloud.langfuse.com** y crea la cuenta (sin tarjeta).
2. Crea un proyecto nuevo (por ejemplo `f1-virtual-steward`).
3. En **Settings → API Keys**, crea las claves y copia ambas:
   ```
   LANGFUSE_PUBLIC_KEY=pk-lf-...
   LANGFUSE_SECRET_KEY=sk-lf-...
   LANGFUSE_HOST=https://cloud.langfuse.com
   ```
El plan gratuito incluye 50.000 observaciones/mes, de sobra para este proyecto.

**Alternativa self-hosted:** tienes Docker instalado (28.3.3 + Compose v2.39.2), así que también
puedes levantarlo en local. Ahora mismo el daemon está **parado**: habría que arrancar Docker
Desktop antes de nada. Cuando lo quieras, el comando sería `docker compose up` con el
`docker-compose.yml` oficial de Langfuse, y el host pasaría a ser `http://localhost:3000`.

### LangSmith — plan Developer gratuito

1. Entra en **https://smith.langchain.com** y crea la cuenta (login con Google o GitHub).
2. En **Settings → API Keys**, crea una clave y cópiala:
   ```
   LANGCHAIN_API_KEY=lsv2_pt_...
   LANGCHAIN_TRACING_V2=true
   LANGCHAIN_PROJECT=f1-virtual-steward
   ```

Para el tipo de clave, elige **Personal Access Token** (no Service Key: esas son para servicios
desplegados y CI, requieren ser admin y apuntan a la organización). Caducidad: **1 año** — ni
"never" (credencial eterna) ni 90d (se te puede caducar a mitad de proyecto y verás un 401
confuso). Incluye 5.000 trazas/mes gratis, suficiente para el proyecto.

> ⚠️ **LangSmith tiene DOS nubes independientes y esto cuesta un rato de depuración.** Una clave
> creada en la región **EU** contra el endpoint de **EE. UU.** devuelve `403 Forbidden`, que
> parece "clave inválida" y no lo es. Si te pasa, añade la región al `.env`:
> ```
> LANGCHAIN_ENDPOINT=https://eu.api.smith.langchain.com
> ```
> Endpoints: **EU** `https://eu.api.smith.langchain.com` · **EE. UU.** `https://api.smith.langchain.com`.
> Si no defines la variable, el SDK asume EE. UU. y verás 403 en cada traza sin más explicación.
>
> Y un aviso sobre cómo comprobarlo: **no uses `GET /api/v1/info` para validar la clave**. Es un
> endpoint público que responde `200` aunque no mandes ninguna clave, así que "valida" exactamente
> lo mismo que no validar nada. Un endpoint autenticado de verdad es `GET /api/v1/sessions`.
> `scripts/check_keys.py` ya hace esta comprobación e incluso detecta la región equivocada.

---

## 3. Cómo comprobar que están bien puestas

Hay un script que valida las claves **haciendo una llamada real** (no solo comprobando que el
texto existe):

```bash
cd F1
cp .env.example .env        # solo la primera vez
# ... edita .env con tus claves ...
uv run python scripts/check_keys.py
```

Salida esperada (ejemplo con todo configurado):

```
GROQ_API_KEY ......... OK (respuesta del modelo: 'ok', 0.4 s)
LANGFUSE ............. OK (conectado a https://cloud.langfuse.com)
LANGSMITH ............ OK (proyecto 'f1-virtual-steward' accesible)
```

Si algo falla, el script dice exactamente qué: clave ausente, clave inválida (401), sin cuota
(429) o host inalcanzable.

---

## 4. Recordatorio de seguridad

- `.env` está en `.gitignore`: no se sube al repo.
- Para compartir la configuración, se comparte `.env.example` (sin valores), no `.env`.
- Si una clave se filtra, se revoca en el panel del proveedor y se crea otra.
