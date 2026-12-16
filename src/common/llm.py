"""Registro de proveedores y modelos POR ROL.

Por que existe este modulo
--------------------------
Antes, el proveedor estaba fijado en el codigo: `GROQ_BASE_URL` y `GROQ_API_KEY` aparecian escritos
a mano en cinco ficheros. Consecuencias:

- "Probar otro modelo" era un cambio de codigo en cinco sitios, no una decision de configuracion.
- `EVAL_LLM_PROVIDER` del `.env` **no hacia absolutamente nada** (0 usos en el codigo). Prometia
  multi-proveedor donde no lo habia.

Aqui, el modelo de cada ROL se resuelve por variables de entorno, con Groq como valor por defecto
para que nada de lo ya medido cambie si no se toca el `.env`.

Por que por ROL y no un modelo global
-------------------------------------
Cada rol tiene requisitos distintos, y usar el mismo modelo para todo es tirar dinero en unos sitios
y quedarse corto en otros:

| Rol           | Necesita                                      | Criterio |
|---------------|-----------------------------------------------|----------|
| `rag_answer`  | Calidad y fidelidad a las fuentes             | El entregable del Proyecto 1 |
| `judge`       | Criterio estable para evaluar                 | Decide las metricas: debe ser bueno, no caro |
| `router`      | Rapido y barato                               | Clasificar una intencion es facil |
| `translation` | Rapido y barato                               | Traducir ES->EN para BM25/reranker |
| `agent`       | **Function calling fiable**                   | El rol que mas restringe la eleccion |
| `vision`      | Leer imagenes (fotogramas, diagramas)         | De 8 modelos probados, solo 2 ven y responden |

Configuracion
-------------
Por rol (lo mas especifico manda):

    LLM_RAG_ANSWER_PROVIDER=opencode
    LLM_RAG_ANSWER_MODEL=claude-sonnet-5
    LLM_JUDGE_MODEL=gemini-3.5-flash-lite

Global (afecta a todos los roles que no tengan lo suyo):

    LLM_PROVIDER=opencode
    LLM_MODEL=deepseek-v4.1-flash

Variables heredadas, respetadas por compatibilidad (no rompen nada de lo ya medido):

    GROQ_MODEL        -> rag_answer
    EVAL_LLM_MODEL    -> judge y translation
    AGENT_LLM_MODEL   -> agent

Si se define un modelo sin proveedor, se infiere: los nombres de Groq (`openai/gpt-oss-*`) van a
Groq y cualquier otro al agregador (OpenCode), que es el que tiene un catalogo amplio.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

ROOT_ENV_HINT = "el fichero .env del proyecto"


@dataclass(frozen=True)
class Provider:
    """Un proveedor compatible con la API de OpenAI."""

    name: str
    base_url: str
    key_env: str
    default_models: dict[str, str] = field(default_factory=dict)
    note: str = ""
    # Cabeceras obligatorias del proveedor. OpenCode Go NO enruta sin `x-opencode-session`
    # (devuelve 400 MissingSessionID) y ademas pide identificar al cliente con su propio
    # user-agent, no con el de la libreria HTTP. Ver https://opencode.ai/docs/go/
    extra_headers: dict[str, str] = field(default_factory=dict)
    session_header: str | None = None


# Todos exponen la API de OpenAI, asi que basta un `ChatOpenAI` con otro `base_url`: no hace falta
# ni un SDK ni una clase distinta por proveedor.
PROVIDERS: dict[str, Provider] = {
    "groq": Provider(
        name="groq",
        base_url="https://api.groq.com/openai/v1",
        key_env="GROQ_API_KEY",
        default_models={
            "rag_answer": "openai/gpt-oss-120b",
            "judge": "openai/gpt-oss-20b",
            "router": "openai/gpt-oss-20b",
            "translation": "openai/gpt-oss-20b",
            "agent": "openai/gpt-oss-120b",
        },
        note="Rapido, pero el plan gratuito limita 200.000 tokens/dia y 8.000/minuto por modelo.",
    ),
    "opencode": Provider(
        name="opencode",
        base_url="https://opencode.ai/zen/go/v1",
        key_env="OPENCODE_API_KEY",
        default_models={
            # Valores por defecto comprobados con `scripts/probe_model.py` contra el catalogo REAL
            # de este plan (`GET /go/v1/models`, 30 modelos) y con llamadas de verdad.
            #
            # `gpt-6-luna` es el mas barato del plan (0,10 $/0,50 $ por millon) y pasa las cuatro
            # pruebas: chat, **function calling** (lo que necesita el agente) y salida estructurada
            # (lo que necesita el router). Coste de la sonda completa: 0,00002 $.
            # Va por la API de Responses, no por /chat/completions: el registro lo detecta solo.
            #
            # Si la evaluacion mostrara que la calidad de la respuesta se resiente, se cambia SOLO
            # el rol que lo necesite con `LLM_RAG_ANSWER_MODEL=...`, sin tocar codigo.
            "rag_answer": "gpt-6-luna",
            "judge": "gpt-6-luna",
            "router": "gpt-6-luna",
            "translation": "gpt-6-luna",
            "agent": "gpt-6-luna",
            # Vision: `deepseek-v4-flash-vision-exp`. Se eligio midiendo FIABILIDAD con metraje real,
            # no velocidad. Sobre un clip verificado donde los coches circulan con normalidad
            # (benchmark_vision_fiabilidad.py, verdad="no"):
            #   deepseek-v4-flash-vision-exp -> 6/6 aciertos, 0 invenciones, 9-13 s, $0,0006
            #   minimax-m3                   -> inventa "accidente multiple con restos y humo" (1 de 2)
            #   qwen3.8-flash                -> 0/4: se lo inventa TODAS las veces
            #   mimo-v2.5                    -> inventa (1 de 2); glm-5.3-flash -> 1 fallo + 1 sin respuesta
            # El modelo que ANTES se descarto por "no contestar" es el unico que no se inventa
            # incidentes: con el prompt con guardarrail y 4.000 tokens de presupuesto, contesta.
            # Un Steward que se inventa un accidente es peor que uno que no contesta.
            "vision": "deepseek-v4-flash-vision-exp",
        },
        note="Agregador con catalogo amplio y limites mucho mas holgados.",
        # OpenCode Go exige estas dos cosas para enrutar (docs: https://opencode.ai/docs/go/):
        #  - `x-opencode-session`: identificador ESTABLE por conversacion, que usan para enrutado y
        #    cache de prompt. Sin el, 400 MissingSessionID.
        #  - un user-agent propio que identifique al cliente, no el de la libreria HTTP.
        extra_headers={"User-Agent": "f1-llm-lab/0.1 (Hermes; proyecto F1)"},
        session_header="x-opencode-session",
    ),
    "gemini": Provider(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        key_env="GOOGLE_API_KEY",
        default_models={
            "rag_answer": "gemini-3.5-flash",
            "judge": "gemini-3.5-flash-lite",
            "router": "gemini-3.5-flash-lite",
            "translation": "gemini-3.5-flash-lite",
            "agent": "gemini-3.5-flash",
        },
        note="Endpoint compatible con OpenAI de Google.",
    ),
}

ROLES = ("rag_answer", "judge", "router", "translation", "agent", "vision")

# Roles que NO heredan `LLM_MODEL`. El global es un atajo para los roles de TEXTO, y `vision`
# necesita un modelo que lea imagenes: si heredara el global, quedaria apuntando a un modelo de
# texto que (como mucho) ignoraria la imagen y (peor) respondería inventando. Se configura con
# `LLM_VISION_MODEL`.
ROLES_SIN_HERENCIA_GLOBAL = frozenset({"vision"})

# Variables heredadas que se siguen respetando.
LEGACY_MODEL_ENV: dict[str, tuple[str, ...]] = {
    "rag_answer": ("GROQ_MODEL",),
    "judge": ("EVAL_LLM_MODEL",),
    "translation": ("EVAL_LLM_MODEL",),
    "agent": ("AGENT_LLM_MODEL",),
}

# Precios en $ por millon de tokens, para poder comparar coste entre modelos.
# Fuente: tabla del proveedor. Si un modelo no esta aqui, el coste sale `None` en vez de inventarse.
PRICING_PER_MTOK: dict[str, dict[str, float]] = {
    # Groq
    "openai/gpt-oss-120b": {"input": 0.15, "output": 0.75},
    "openai/gpt-oss-20b": {"input": 0.075, "output": 0.30},
    # OpenCode (entrada / salida). Solo modelos que aparecen en `GET /v1/models` de la suscripcion.
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-5.6-luna": {"input": 0.20, "output": 1.20},
    "qwen3.8-flash": {"input": 0.15, "output": 0.47},
    "qwen3.8-max": {"input": 2.00, "output": 6.00},
    "qwen3.6-plus": {"input": 0.50, "output": 3.00},
    "qwen3.5-plus": {"input": 0.20, "output": 1.20},
    "glm-5.3-flash": {"input": 0.15, "output": 0.50},
    "glm-5.3": {"input": 1.40, "output": 4.40},
    "glm-5.2": {"input": 1.40, "output": 4.40},
    "glm-5.1": {"input": 1.40, "output": 4.40},
    "glm-5": {"input": 1.00, "output": 3.20},
    "deepseek-v4.1-flash": {"input": 0.30, "output": 1.20},
    "deepseek-v4-flash": {"input": 0.14, "output": 0.28},
    "deepseek-v4-flash-vision-exp": {"input": 0.14, "output": 0.28},
    "deepseek-v4-pro": {"input": 1.74, "output": 3.84},
    "kimi-k2.5": {"input": 0.60, "output": 3.00},
    "kimi-k2.6": {"input": 0.95, "output": 4.00},
    "kimi-k2.7-code": {"input": 0.95, "output": 4.00},
    "kimi-k3": {"input": 3.00, "output": 15.00},
    "minimax-m2.5": {"input": 0.30, "output": 1.20},
    "minimax-m2.7": {"input": 0.30, "output": 1.20},
    "minimax-m3": {"input": 0.30, "output": 1.20},
    "grok-4.5": {"input": 2.00, "output": 6.00},
    "grok-4.6": {"input": 2.00, "output": 6.00},
    "grok-4.7": {"input": 2.00, "output": 6.00},
    # Gratuitos
    "space-bunny-free": {"input": 0.0, "output": 0.0},
    "longcat-2.5-preview-free": {"input": 0.0, "output": 0.0},
    "mimo-v2.6-flash-free": {"input": 0.0, "output": 0.0},
    "muse-spark-1.3-contributor-free": {"input": 0.0, "output": 0.0},
}


def load_env() -> None:
    """Carga el `.env` del proyecto (idempotente)."""
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[2]
    load_dotenv(raiz / ".env")


def infer_provider(model: str) -> str:
    """Proveedor probable a partir del nombre del modelo.

    Groq usa nombres con prefijo de familia (`openai/gpt-oss-120b`); el agregador sirve modelos con
    nombres 'planos' (`claude-sonnet-5`, `deepseek-v4.1-flash`). Es una inferencia, no una verdad:
    se puede fijar explicitamente con `LLM_PROVIDER`.
    """
    if model.startswith(("openai/", "meta-llama/", "mistralai/", "qwen/", "moonshotai/", "whisper")):
        return "groq"
    return "opencode"


@dataclass
class ResolvedModel:
    role: str
    provider: str
    model: str
    base_url: str
    key_env: str
    source: str  # de donde salio: para poder depurar la configuracion

    @property
    def api_key(self) -> str:
        return os.getenv(self.key_env, "").strip()

    @property
    def key_present(self) -> bool:
        return bool(self.api_key)


def resolve(role: str, model: str | None = None, provider: str | None = None) -> ResolvedModel:
    """Resuelve proveedor + modelo + endpoint para un rol, por orden de especificidad.

    `model` y `provider` permiten forzar un modelo concreto saltandose la configuracion. Se usa para
    el modelo de RESPALDO de vision: si el principal no contesta, hay que poder cambiar de modelo sin
    tocar el `.env` en caliente.
    """
    load_env()
    if role not in ROLES:
        raise ValueError(f"Rol desconocido: {role!r}. Validos: {', '.join(ROLES)}")
    if model:
        # El proveedor se infiere del nombre del modelo salvo que se diga cual; si no se reconoce,
        # se queda el que corresponda al rol, porque un modelo puede existir en varios agregadores.
        elegido = provider or infer_provider(model) or resolve(role).provider
        if elegido not in PROVIDERS:
            raise ValueError(f"Proveedor desconocido {elegido!r} para el modelo {model!r}")
        prov = PROVIDERS[elegido]
        return ResolvedModel(
            role=role, provider=prov.name, model=model, base_url=prov.base_url,
            key_env=prov.key_env, source="forzado por el llamante",
        )

    mayus = role.upper()
    modelo_rol = os.getenv(f"LLM_{mayus}_MODEL", "").strip()
    proveedor_rol = os.getenv(f"LLM_{mayus}_PROVIDER", "").strip()
    modelo_global = os.getenv("LLM_MODEL", "").strip()
    proveedor_global = os.getenv("LLM_PROVIDER", "").strip()
    proveedor_explicito = proveedor_rol or proveedor_global

    modelo, origen = "", ""
    if modelo_rol:
        modelo, origen = modelo_rol, f"LLM_{mayus}_MODEL"
    elif modelo_global and role not in ROLES_SIN_HERENCIA_GLOBAL:
        modelo, origen = modelo_global, "LLM_MODEL"
    elif not proveedor_explicito or proveedor_explicito == "groq":
        # Las variables heredadas se llaman GROQ_MODEL y EVAL_LLM_MODEL: son nombres de modelos
        # de Groq. Arrastrarlos a otro proveedor daria un 404 al llamar (OpenCode no sirve
        # `openai/gpt-oss-120b`), asi que solo cuentan si seguimos en Groq.
        for var in LEGACY_MODEL_ENV.get(role, ()):
            valor = os.getenv(var, "").strip()
            if valor:
                modelo, origen = valor, var
                break

    proveedor = proveedor_explicito
    # `EVAL_LLM_PROVIDER` (heredada) solo manda si el MODELO tambien vino de su variable heredada:
    # si no, definir LLM_JUDGE_MODEL=gemini-3.5-flash-lite quedaria pisado por un
    # EVAL_LLM_PROVIDER=groq que ya no describe nada.
    if not proveedor and origen == "EVAL_LLM_MODEL":
        proveedor = os.getenv("EVAL_LLM_PROVIDER", "").strip()
    if not proveedor and modelo:
        proveedor = infer_provider(modelo)
        origen = f"{origen} (proveedor inferido)"
    if not proveedor:
        proveedor = "groq"
        origen = "por defecto"

    if proveedor not in PROVIDERS:
        raise ValueError(
            f"Proveedor desconocido {proveedor!r} (rol {role}). "
            f"Conocidos: {', '.join(PROVIDERS)}. Añade su base_url en PROVIDERS si es nuevo."
        )
    prov = PROVIDERS[proveedor]
    if not modelo:
        modelo = prov.default_models.get(role, "")
        origen = "por defecto del proveedor"
    if not modelo:
        # Un proveedor sin modelo para ese rol (Groq no sirve vision, por ejemplo) debe decirlo
        # claro en vez de resolver a cadena vacia y fallar despues con un 400 opaco.
        raise ValueError(
            f"El proveedor {proveedor!r} no tiene modelo por defecto para el rol '{role}'. "
            f"Definelo con LLM_{role.upper()}_MODEL (y LLM_{role.upper()}_PROVIDER si quieres otro "
            f"proveedor para ese rol)."
        )

    return ResolvedModel(
        role=role,
        provider=prov.name,
        model=modelo,
        base_url=prov.base_url,
        key_env=prov.key_env,
        source=origen,
    )


def message_text(message) -> str:
    """Texto de un mensaje, sea una cadena o una LISTA de bloques.

    La API de Responses (la que sirve `gpt-6-luna`, `gpt-5.x`, `grok-*`) devuelve el contenido como
    lista de bloques en vez de como cadena. Hacer `.strip()` sobre eso revienta con un
    `AttributeError: 'list' object has no attribute 'strip'` que no dice nada util. Se normaliza
    aqui, en un solo sitio, en vez de repetir el arreglo en cada llamante.
    """
    contenido = getattr(message, "content", message)
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        partes: list[str] = []
        for bloque in contenido:
            if isinstance(bloque, str):
                partes.append(bloque)
            elif isinstance(bloque, dict):
                texto = bloque.get("text") or bloque.get("content") or ""
                if isinstance(texto, str):
                    partes.append(texto)
        return "".join(partes)
    return str(contenido or "")


def api_flavor(model: str, provider: str) -> str:
    """Por que API se sirve un modelo en el agregador: `chat`, `responses`, `anthropic` o `google`.

    Esto importa mas de lo que parece. OpenCode Zen **no expone todos los modelos por el mismo
    endpoint** (documentado en https://opencode.ai/docs/zen/):

        /zen/v1/chat/completions   -> glm-*, kimi-*, minimax-*, qwen3.8-max, deepseek-*, gratuitos
        /zen/v1/responses          -> gpt-6-*, gpt-5*, grok-*, muse-spark   (API de Responses)
        /zen/v1/messages           -> claude-*, qwen3.5/3.6/3.7/3.8-flash   (formato Anthropic)
        /zen/v1/models/<id>        -> gemini-*                              (formato Google)

    Un `ChatOpenAI` habla `/chat/completions`. Para los de `/responses` hay que activar
    `use_responses_api`; para los de formato Anthropic/Google hace falta OTRO cliente, y decirlo
    claro es mejor que dejar que reviente con un error opaco.
    """
    if provider != "opencode":
        return "chat"
    bajo = model.lower()
    if bajo.startswith(("gpt-6-", "gpt-5", "grok-", "muse-spark", "grok-build")):
        return "responses"
    if bajo.startswith(("claude-", "qwen3.7-", "qwen3.6-plus", "qwen3.5-plus", "qwen3.8-flash")):
        return "anthropic"
    if bajo.startswith("gemini-"):
        return "google"
    return "chat"


def chat_model(role: str, model: str | None = None, session_id: str | None = None, **kwargs):
    """Devuelve un `ChatOpenAI` configurado para el rol.

    Todos los proveedores soportados exponen la API de OpenAI, asi que no hace falta una clase
    distinta por proveedor: cambia el `base_url` y la clave.

    `model` permite forzar un modelo concreto. En ese caso el proveedor se decide asi: lo que diga
    `LLM_<ROL>_PROVIDER`/`LLM_PROVIDER` si esta definido, y si no se infiere del propio nombre del
    modelo. Regla predecible: lo explicito manda, lo demas se deduce.

    `session_id` es el identificador de CONVERSACION que algunos proveedores exigen para enrutar
    (OpenCode Go lo pide en la cabecera `x-opencode-session`). Conviene pasar el `thread_id` del
    agente o el id de la evaluacion: cuanto mas estable, mejor les sale la cache de prompt.
    """
    from langchain_openai import ChatOpenAI

    load_env()
    if model:
        mayus = role.upper()
        prov_name = (
            os.getenv(f"LLM_{mayus}_PROVIDER", "").strip()
            or os.getenv("LLM_PROVIDER", "").strip()
            or infer_provider(model)
        )
        if prov_name not in PROVIDERS:
            raise ValueError(f"Proveedor desconocido {prov_name!r} para el modelo {model!r}.")
        prov = PROVIDERS[prov_name]
        cfg = ResolvedModel(
            role=role,
            provider=prov.name,
            model=model,
            base_url=prov.base_url,
            key_env=prov.key_env,
            source="modelo forzado por el llamante",
        )
    else:
        prov = PROVIDERS[resolve(role).provider]
        cfg = resolve(role)

    if not cfg.key_present:
        raise RuntimeError(
            f"Falta {cfg.key_env} en {ROOT_ENV_HINT} para el rol '{role}' "
            f"(proveedor {cfg.provider}, modelo {cfg.model}). "
            f"Añade {cfg.key_env}=... a F1/.env y comprueba con `uv run python scripts/check_keys.py`."
        )

    sabor = api_flavor(cfg.model, cfg.provider)
    if sabor in ("anthropic", "google"):
        raise RuntimeError(
            f"El modelo {cfg.model!r} no se sirve por /chat/completions en {cfg.provider} "
            f"(usa el formato '{sabor}'). Este proyecto habla la API de OpenAI, asi que ese modelo "
            f"necesitaria otro cliente. Usa un modelo de /chat/completions o de /responses "
            f"(`uv run python scripts/check_keys.py --list-models`)."
        )
    if sabor == "responses":
        # La API de Responses se activa con esta bandera de langchain-openai. Verificado contra
        # OpenCode Go: `gpt-6-luna` responde 200 en /responses y 400 ModelProtocolUnsupported en
        # /chat/completions.
        kwargs.setdefault("use_responses_api", True)
        # Los modelos de razonamiento de la familia GPT-5/6 rechazan `temperature` por la API de
        # Responses: "Unsupported parameter: 'temperature' is not supported with this model".
        # Se quita en vez de dejar que la llamada falle.
        if kwargs.pop("temperature", None) is not None:
            pass

    # Cabeceras del proveedor. OpenCode Go no enruta sin la de sesion.
    cabeceras = dict(prov.extra_headers)
    if prov.session_header:
        identificador = (
            session_id
            or os.getenv("OPENCODE_SESSION_ID", "").strip()
            or "f1-llm-lab"
        )
        cabeceras[prov.session_header] = identificador
    if cabeceras:
        existentes = dict(kwargs.pop("default_headers", None) or {})
        existentes.update(cabeceras)
        kwargs["default_headers"] = existentes

    return ChatOpenAI(
        model=cfg.model,
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        **kwargs,
    )


def describe_roles() -> list[dict]:
    """Tabla de que modelo usa cada rol y si su clave esta disponible (para `check_keys`)."""
    filas = []
    for role in ROLES:
        try:
            cfg = resolve(role)
            filas.append(
                {
                    "role": role,
                    "provider": cfg.provider,
                    "model": cfg.model,
                    "key_env": cfg.key_env,
                    "key_present": cfg.key_present,
                    "source": cfg.source,
                }
            )
        except Exception as exc:  # configuracion invalida: se reporta, no se oculta
            filas.append({"role": role, "error": f"{type(exc).__name__}: {exc}"})
    return filas


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Coste estimado en USD, o None si el modelo no esta en la tabla de precios."""
    price = PRICING_PER_MTOK.get(model)
    if not price:
        return None
    return round(input_tokens / 1e6 * price["input"] + output_tokens / 1e6 * price["output"], 8)
