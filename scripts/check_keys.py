"""Verifica que las claves del .env funcionan de verdad (no solo que existan).

Hace una llamada real y minima a cada servicio. Pensado para ejecutarse justo despues de
rellenar .env y no descubrir que una clave esta mal en mitad del Hito 1.3.

Uso:
    uv run python scripts/check_keys.py
    uv run python scripts/check_keys.py --only groq
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT))

from src.common.llm import PROVIDERS, api_flavor, describe_roles, message_text  # noqa: E402

OK = "OK"
FAIL = "FALLA"
SKIP = "sin configurar"

MAX_SECONDS = 30.0


def check_opencode(timeout: float = MAX_SECONDS) -> tuple[str, str]:
    """Valida la clave de OpenCode Go de punta a punta.

    Dos comprobaciones, porque son dos cosas distintas:
      1. `GET /models` - la clave autentica (no gasta tokens).
      2. Una llamada minima con el modelo configurado - que el modelo existe Y que el protocolo
         es el correcto. OpenCode Go sirve cada familia por un endpoint distinto, asi que una
         clave valida con un modelo mal elegido falla igual (`ModelProtocolUnsupported`).
    """
    key = os.getenv("OPENCODE_API_KEY", "").strip()
    if not key:
        return SKIP, ""
    base = PROVIDERS["opencode"].base_url.rstrip("/")
    try:
        resp = requests.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=timeout)
    except requests.RequestException as exc:
        return FAIL, f"{type(exc).__name__}: {exc}"
    if resp.status_code in (401, 403):
        return FAIL, f"clave invalida ({resp.status_code})"
    if resp.status_code != 200:
        return FAIL, f"HTTP {resp.status_code} al listar modelos: {resp.text[:120]}"
    cuantos = len(resp.json().get("data", []))

    # Llamada real con el modelo que usaria el proyecto (el registro pone protocolo y cabeceras).
    try:
        from src.common.llm import chat_model, resolve

        cfg = resolve("rag_answer")
        # max_tokens generoso a proposito: los modelos de razonamiento (gpt-oss) se gastan el
        # presupuesto pensando y devuelven contenido VACIO con la llamada en 200 OK. Con 16 tokens
        # este check daba un falso fallo.
        modelo = chat_model("rag_answer", session_id="check-keys", max_tokens=300, timeout=timeout)
        salida = modelo.invoke("Responde solo: ok")
        # message_text: con la API de Responses el contenido llega como LISTA de bloques, y
        # `.strip()` sobre eso revienta.
        texto = message_text(salida).strip()
        if not texto:
            return FAIL, f"clave OK ({cuantos} modelos) pero {cfg.model} devolvio respuesta vacia"
        return OK, f"clave OK ({cuantos} modelos); {cfg.model} responde ({api_flavor(cfg.model, 'opencode')})"
    except Exception as exc:
        return FAIL, f"clave OK ({cuantos} modelos) pero falla la llamada: {type(exc).__name__}: {str(exc)[:110]}"


def list_models() -> int:
    """Lista los modelos que expone cada proveedor configurado. Util para elegir con criterio."""
    for nombre, prov in PROVIDERS.items():
        key = os.getenv(prov.key_env, "").strip()
        if not key:
            print(f"\n{nombre}: sin clave ({prov.key_env}), no se puede listar")
            continue
        try:
            resp = requests.get(
                f"{prov.base_url.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {key}"},
                timeout=MAX_SECONDS,
            )
        except requests.RequestException as exc:
            print(f"\n{nombre}: {type(exc).__name__}: {exc}")
            continue
        if resp.status_code != 200:
            print(f"\n{nombre}: HTTP {resp.status_code}")
            continue
        try:
            datos = resp.json().get("data", [])
        except ValueError:
            print(f"\n{nombre}: respuesta no JSON")
            continue
        ids = sorted(str(m.get("id", "")) for m in datos if isinstance(m, dict))
        print(f"\n{nombre}: {len(ids)} modelos")
        for identificador in ids:
            print(f"  {identificador}")
    return 0


def print_roles() -> None:
    """Muestra que proveedor y modelo usaria cada ROL del proyecto, y si falta alguna clave."""
    print("\nModelo por rol (se cambia con variables de entorno, ver src/common/llm.py):")
    for fila in describe_roles():
        if "error" in fila:
            print(f"  {fila['role']:12s} CONFIGURACION INVALIDA: {fila['error']}")
            continue
        marca = "clave OK" if fila["key_present"] else f"FALTA {fila['key_env']}"
        print(
            f"  {fila['role']:12s} {fila['provider']:9s} {fila['model']:24s} "
            f"[{marca}] <- {fila['source']}"
        )


def report(label: str, status: str, detail: str = "") -> None:
    dots = "." * max(3, 26 - len(label))
    line = f"{label} {dots} {status}"
    if detail:
        line += f" ({detail})"
    print(line)


def check_groq(timeout: float = MAX_SECONDS) -> tuple[str, str]:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return SKIP, ""
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    started = time.perf_counter()
    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            # OJO: los modelos gpt-oss son de razonamiento y consumen tokens "pensando".
            # Con max_tokens=5 devuelven contenido vacio, asi que hace falta margen.
            json={"model": model, "messages": [{"role": "user", "content": "Responde solo: ok"}],
                  "max_tokens": 64},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return FAIL, f"{type(exc).__name__}: {exc}"
    if resp.status_code == 401:
        return FAIL, "clave invalida (401)"
    if resp.status_code == 429:
        return FAIL, "sin cuota ahora mismo (429) - la clave es valida"
    if resp.status_code != 200:
        return FAIL, f"HTTP {resp.status_code}: {resp.text[:120]}"
    elapsed = time.perf_counter() - started
    text = resp.json()["choices"][0]["message"]["content"].strip()
    return OK, f"respuesta {text!r}, {elapsed:.1f} s"


def check_gemini(timeout: float = MAX_SECONDS) -> tuple[str, str]:
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        return SKIP, ""
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        resp = requests.post(
            url,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": "Responde solo: ok"}]}]},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return FAIL, f"{type(exc).__name__}: {exc}"
    if resp.status_code in (401, 403):
        return FAIL, f"clave invalida ({resp.status_code})"
    if resp.status_code != 200:
        return FAIL, f"HTTP {resp.status_code}: {resp.text[:120]}"
    return OK, f"modelo {model}"


def check_langfuse(timeout: float = MAX_SECONDS) -> tuple[str, str]:
    public = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").rstrip("/")
    if not (public and secret):
        return SKIP, ""
    try:
        resp = requests.get(
            f"{host}/api/public/projects",
            auth=(public, secret),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return FAIL, f"host inalcanzable: {type(exc).__name__}: {exc}"
    if resp.status_code == 401:
        return FAIL, "claves invalidas (401)"
    if resp.status_code != 200:
        return FAIL, f"HTTP {resp.status_code}: {resp.text[:120]}"
    names = [p.get("name") for p in resp.json().get("data", [])]
    return OK, f"conectado a {host}, proyectos: {names}"


LANGSMITH_HOSTS = {
    "US": "https://api.smith.langchain.com",
    "EU": "https://eu.api.smith.langchain.com",
}


def _langsmith_probe(host: str, key: str, timeout: float) -> int:
    """Un endpoint AUTENTICADO de LangSmith. Devuelve el codigo HTTP (-1 si no responde).

    No usar `/api/v1/info`: es un endpoint PUBLICO que devuelve 200 aunque no mandes clave, asi
    que valida lo mismo que no validar nada.
    """
    try:
        resp = requests.get(
            f"{host}/api/v1/sessions",
            headers={"x-api-key": key},
            params={"limit": 1},
            timeout=timeout,
        )
        return resp.status_code
    except requests.RequestException:
        return -1


def check_langsmith(timeout: float = MAX_SECONDS) -> tuple[str, str]:
    """Valida la clave de LangSmith, incluida la REGION, que es la trampa real.

    LangSmith tiene dos nubes independientes (US y EU). Una clave de la EU contra el endpoint de
    US devuelve 403 Forbidden, que parece "clave invalida" y no lo es: solo esta en la otra
    region. El SDK decide la region con LANGCHAIN_ENDPOINT / LANGSMITH_ENDPOINT.
    """
    key = os.getenv("LANGCHAIN_API_KEY", "").strip()
    project = os.getenv("LANGCHAIN_PROJECT", "default")
    if not key:
        return SKIP, ""

    configured = (os.getenv("LANGCHAIN_ENDPOINT") or os.getenv("LANGSMITH_ENDPOINT") or "").rstrip("/")
    host = configured or LANGSMITH_HOSTS["US"]
    status = _langsmith_probe(host, key, timeout)

    if status == 200:
        detail = f"clave valida en {host}, proyecto de trazas {project!r}"
        tracing = os.getenv("LANGCHAIN_TRACING_V2", "").strip().lower() in {"true", "1", "yes"}
        if not tracing:
            detail += " | AVISO: LANGCHAIN_TRACING_V2 esta en false, no se enviaran trazas"
        if not configured:
            detail += f" | AVISO: sin LANGCHAIN_ENDPOINT; se asume US ({LANGSMITH_HOSTS['US']})"
        return OK, detail

    if status in (401, 403):
        # Antes de decir "clave invalida", comprobar si esta en la otra region.
        for region, other in LANGSMITH_HOSTS.items():
            if other.rstrip("/") == host:
                continue
            if _langsmith_probe(other, key, timeout) == 200:
                return FAIL, (
                    f"la clave es valida pero pertenece a la region {region} "
                    f"({other}); anade LANGCHAIN_ENDPOINT={other} al .env"
                )
        return FAIL, f"clave invalida ({status} en {host})"

    if status == -1:
        return FAIL, f"host inalcanzable: {host}"
    return FAIL, f"HTTP {status} en {host}"


CHECKS = {
    "groq": ("GROQ_API_KEY (LLM principal)", check_groq),
    "opencode": ("OPENCODE_API_KEY (agregador multi-modelo)", check_opencode),
    "gemini": ("GOOGLE_API_KEY (LLM alternativo)", check_gemini),
    "langfuse": ("LANGFUSE (observabilidad)", check_langfuse),
    "langsmith": ("LANGSMITH (observabilidad)", check_langsmith),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=sorted(CHECKS), help="comprueba solo un servicio")
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="lista los modelos disponibles en cada proveedor configurado (para elegir con criterio)",
    )
    args = parser.parse_args()

    env_file = ROOT / ".env"
    print(f"Fichero de entorno: {env_file} {'(existe)' if env_file.exists() else '(NO EXISTE)'}")
    if not env_file.exists():
        print("  -> copia .env.example a .env y rellena las claves que tengas.\n")

    if args.list_models:
        list_models()
        print_roles()
        return 0

    selected = [args.only] if args.only else list(CHECKS)
    results = {}
    print()
    for name in selected:
        label, func = CHECKS[name]
        status, detail = func()
        results[name] = status
        report(label, status, detail)

    configured = [k for k, v in results.items() if v != SKIP]
    failures = [k for k, v in results.items() if v == FAIL]

    print()
    if not configured:
        print("Ninguna clave configurada. El proyecto funciona igual hasta el Hito 1.2.")
    elif failures:
        print(f"Hay {len(failures)} clave(s) con problemas: {', '.join(failures)}")
    else:
        print(f"Todo correcto ({len(configured)} servicio(s) comprobado(s)).")

    # Cualquier proveedor de LLM con clave valida sirve para generar: el proyecto ya no esta atado
    # a uno concreto (ver src/common/llm.py).
    llm_ready = any(results.get(k) == OK for k in ("groq", "opencode", "gemini"))
    print(f"Listo para el Hito 1.3 (generacion): {'si' if llm_ready else 'no'}")

    if not args.only:
        print_roles()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
