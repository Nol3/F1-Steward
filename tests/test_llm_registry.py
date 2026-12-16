"""Tests del registro de proveedores y modelos por rol (`src/common/llm.py`).

Todo offline. La parte delicada de este modulo es la RESOLUCION de variables de entorno (que
variable manda sobre cual), asi que eso es lo que se fija aqui: son reglas que, si se rompen,
mandan llamadas al proveedor equivocado con el modelo equivocado.

Para que los tests sean deterministas se neutraliza `load_env`: si no, `resolve()` recargaria el
`.env` real del proyecto y volveria a meter las variables que el test acaba de borrar.
"""

from __future__ import annotations

import pytest

from src.common import llm as llm_mod

VARIABLES = (
    "GROQ_MODEL",
    "EVAL_LLM_MODEL",
    "EVAL_LLM_PROVIDER",
    "AGENT_LLM_MODEL",
    "LLM_MODEL",
    "LLM_PROVIDER",
    "LLM_RAG_ANSWER_MODEL",
    "LLM_RAG_ANSWER_PROVIDER",
    "LLM_JUDGE_MODEL",
    "LLM_JUDGE_PROVIDER",
    "LLM_AGENT_MODEL",
    "GROQ_API_KEY",
    "OPENCODE_API_KEY",
    "GOOGLE_API_KEY",
)


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch):
    monkeypatch.setattr(llm_mod, "load_env", lambda: None)
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


# --------------------------------------------------------------------------- #
# Por defecto: Groq, sin cambios respecto a lo ya medido
# --------------------------------------------------------------------------- #

def test_por_defecto_sigue_siendo_groq():
    cfg = llm_mod.resolve("rag_answer")
    assert cfg.provider == "groq"
    assert cfg.model == "openai/gpt-oss-120b"
    assert cfg.base_url == llm_mod.PROVIDERS["groq"].base_url


def test_las_variables_heredadas_se_respetan_en_groq(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("EVAL_LLM_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("EVAL_LLM_PROVIDER", "groq")
    assert llm_mod.resolve("rag_answer").model == "openai/gpt-oss-20b"
    assert llm_mod.resolve("judge").model == "openai/gpt-oss-20b"


# --------------------------------------------------------------------------- #
# Precedencia
# --------------------------------------------------------------------------- #

def test_la_variable_del_rol_manda_sobre_la_global(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("LLM_JUDGE_MODEL", "claude-sonnet-5")
    assert llm_mod.resolve("judge").model == "claude-sonnet-5"
    assert llm_mod.resolve("agent").model == "gemini-3.5-flash-lite"


def test_la_variable_del_rol_manda_sobre_la_heredada(monkeypatch):
    monkeypatch.setenv("EVAL_LLM_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("LLM_JUDGE_MODEL", "claude-sonnet-5")
    assert llm_mod.resolve("judge").model == "claude-sonnet-5"


# --------------------------------------------------------------------------- #
# El cambio de proveedor NO debe arrastrar modelos de otro proveedor
# --------------------------------------------------------------------------- #

def test_cambiar_de_proveedor_no_arrastra_modelos_de_groq(monkeypatch):
    """Regresion: con GROQ_MODEL en el .env y LLM_PROVIDER=opencode, el registro usaba
    `openai/gpt-oss-120b` contra OpenCode, que no sirve ese modelo -> 404 al llamar."""
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("EVAL_LLM_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("EVAL_LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_PROVIDER", "opencode")

    for rol in ("rag_answer", "judge", "translation", "agent"):
        cfg = llm_mod.resolve(rol)
        assert cfg.provider == "opencode", rol
        assert not cfg.model.startswith("openai/gpt-oss"), f"{rol} arrastro un modelo de Groq"


def test_proveedor_por_rol_con_su_propia_clave(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "opencode")
    monkeypatch.setenv("LLM_JUDGE_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_JUDGE_MODEL", "gemini-3.5-flash")

    juez = llm_mod.resolve("judge")
    assert (juez.provider, juez.model, juez.key_env) == ("gemini", "gemini-3.5-flash", "GOOGLE_API_KEY")
    assert llm_mod.resolve("agent").key_env == "OPENCODE_API_KEY"


def test_modelo_sin_proveedor_se_infiere(monkeypatch):
    monkeypatch.setenv("LLM_JUDGE_MODEL", "claude-sonnet-5")
    assert llm_mod.resolve("judge").provider == "opencode"
    monkeypatch.setenv("LLM_JUDGE_MODEL", "openai/gpt-oss-20b")
    assert llm_mod.resolve("judge").provider == "groq"


# --------------------------------------------------------------------------- #
# Errores claros
# --------------------------------------------------------------------------- #

def test_proveedor_desconocido_falla_con_mensaje_util():
    import os

    os.environ["LLM_PROVIDER"] = "proveedor-que-no-existe"
    try:
        with pytest.raises(ValueError) as exc:
            llm_mod.resolve("agent")
        assert "proveedor-que-no-existe" in str(exc.value)
        assert "groq" in str(exc.value)  # lista los validos para poder corregir
    finally:
        del os.environ["LLM_PROVIDER"]


def test_rol_desconocido_falla():
    with pytest.raises(ValueError):
        llm_mod.resolve("rol-inventado")


def test_sin_clave_el_error_dice_que_variable_falta(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "opencode")
    with pytest.raises(RuntimeError) as exc:
        llm_mod.chat_model("agent")
    mensaje = str(exc.value)
    assert "OPENCODE_API_KEY" in mensaje
    assert "agent" in mensaje


def test_modelo_forzado_usa_el_proveedor_inferido(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    modelo = llm_mod.chat_model("agent", model="gpt-6-luna")
    assert modelo.model_name == "gpt-6-luna"
    assert "opencode" in str(modelo.openai_api_base)


def test_modelo_forzado_respeta_el_proveedor_explicito(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    monkeypatch.setenv("LLM_AGENT_PROVIDER", "opencode")
    modelo = llm_mod.chat_model("agent", model="deepseek-v4.1-flash")
    assert modelo.model_name == "deepseek-v4.1-flash"


# --------------------------------------------------------------------------- #
# Tabla de roles y precios
# --------------------------------------------------------------------------- #

def test_describe_roles_cubre_todos_los_roles(monkeypatch):
    # Se usa OpenCode a proposito: es el proveedor que SIRVE los seis roles, incluido `vision`.
    # Con Groq, el rol `vision` no tiene modelo y debe reportarse como configuracion invalida
    # (se prueba aparte, mas abajo).
    monkeypatch.setenv("LLM_PROVIDER", "opencode")
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    filas = llm_mod.describe_roles()
    assert {f["role"] for f in filas} == set(llm_mod.ROLES)
    for fila in filas:
        assert "error" not in fila, fila
        assert fila["model"]


def test_vision_no_hereda_el_modelo_global_de_texto(monkeypatch):
    """`LLM_MODEL` es un atajo para roles de TEXTO: si `vision` lo heredara, apuntaria a un modelo
    que no lee imagenes y respondería inventando."""
    monkeypatch.setenv("LLM_PROVIDER", "opencode")
    monkeypatch.setenv("LLM_MODEL", "gpt-6-luna")
    assert llm_mod.resolve("agent").model == "gpt-6-luna"
    vision = llm_mod.resolve("vision")
    # No se fija el nombre del modelo a proposito: lo que importa es que NO herede el global, no
    # cual es el modelo por defecto (que cambia cuando un sondeo demuestra que otro es mejor).
    assert vision.model != "gpt-6-luna"
    assert vision.source == "por defecto del proveedor"
    # Y si se pide uno concreto, se respeta.
    monkeypatch.setenv("LLM_VISION_MODEL", "mimo-v2.5")
    assert llm_mod.resolve("vision").model == "mimo-v2.5"


def test_proveedor_sin_modelo_para_un_rol_lo_dice_claro(monkeypatch):
    """Groq no sirve modelos de vision: mejor un error explicativo que una cadena vacia."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    with pytest.raises(ValueError) as exc:
        llm_mod.resolve("vision")
    assert "vision" in str(exc.value)
    assert "LLM_VISION_MODEL" in str(exc.value)


def test_describe_roles_marca_claves_ausentes():
    filas = {f["role"]: f for f in llm_mod.describe_roles()}
    assert filas["agent"]["key_present"] is False  # sin claves en el entorno del test


def test_coste_conocido_y_desconocido():
    # 1M tokens de entrada + 1M de salida de un modelo con precios en la tabla.
    coste = llm_mod.estimate_cost_usd("gpt-6-luna", 1_000_000, 1_000_000)
    assert coste == pytest.approx(0.10 + 0.50)
    # Un modelo que no esta en la tabla devuelve None: no se inventa un precio.
    assert llm_mod.estimate_cost_usd("modelo-inexistente", 1000, 1000) is None


def test_los_modelos_gratuitos_cuestan_cero():
    assert llm_mod.estimate_cost_usd("space-bunny-free", 500_000, 500_000) == 0.0


def test_los_precios_de_groq_siguen_estando():
    """La tabla se movio a este modulo: el coste medido en el Hito 1.4 debe seguir calculandose."""
    assert llm_mod.estimate_cost_usd("openai/gpt-oss-120b", 1_400_000, 350_000) == pytest.approx(
        1.4 * 0.15 + 0.35 * 0.75, abs=1e-6
    )


# --------------------------------------------------------------------------- #
# Endpoint por familia: Zen no sirve todo por /chat/completions
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "modelo,esperado",
    [
        ("glm-5.3-flash", "chat"),
        ("kimi-k2.5", "chat"),
        ("minimax-m3", "chat"),
        ("deepseek-v4-pro", "chat"),
        ("space-bunny-free", "chat"),
        ("gpt-6-luna", "responses"),
        ("gpt-5.6-luna", "responses"),
        ("grok-4.6", "responses"),
        ("claude-sonnet-5", "anthropic"),
        ("qwen3.8-flash", "anthropic"),
        ("gemini-3.5-flash", "google"),
    ],
)
def test_endpoint_por_familia_de_modelo(modelo, esperado):
    assert llm_mod.api_flavor(modelo, "opencode") == esperado


def test_en_groq_todo_va_por_chat_completions():
    assert llm_mod.api_flavor("openai/gpt-oss-120b", "groq") == "chat"


def test_modelo_de_responses_activa_la_api_correspondiente(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    modelo = llm_mod.chat_model("agent", model="gpt-6-luna")
    # langchain-openai expone la API de Responses con esta bandera.
    assert getattr(modelo, "use_responses_api", False) is True


def test_modelo_en_formato_anthropic_da_error_claro(monkeypatch):
    """Un `ChatOpenAI` no puede hablar el formato de Anthropic: mejor decirlo que fallar opaco."""
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    with pytest.raises(RuntimeError) as exc:
        llm_mod.chat_model("rag_answer", model="claude-sonnet-5")
    mensaje = str(exc.value)
    assert "claude-sonnet-5" in mensaje
    assert "anthropic" in mensaje
