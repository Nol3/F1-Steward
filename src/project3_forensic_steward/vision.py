"""Observacion de una secuencia de fotogramas con el modelo de vision (Hito 3.6, Fase 2).

El fallo que justifica este modulo
---------------------------------
Durante el prototipo se descubrio que `deepseek-v4-flash-vision-exp` es un modelo de **razonamiento**
y que puede consumir el presupuesto ENTERO en `reasoning_content` sin llegar a responder: se midio
con 1.500, 4.000 y 8.000 tokens de presupuesto y en los tres casos devolvio **0 caracteres de
respuesta** con `finish_reason=length`. Y es **no determinista**: la misma llamada que antes dio un
JSON correcto devolvio vacio al repetirse.

Lo peligroso no es el fallo, es que es **silencioso**: un HTTP 200 con contenido vacio se parece
muchisimo a "el sistema analizo el video y no encontro nada". Un Steward que dice "no se aprecia
contacto" cuando en realidad nunca miro es peor que uno que falla a la vista.

Por eso aqui un contenido vacio **no es un resultado: es un error** (`FalloVision`), con reintento de
presupuesto y modelo de respaldo. Y el coste de los intentos fallidos se cuenta, porque se paga.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
from dataclasses import dataclass, field

import requests
from pydantic import BaseModel, Field

from src.common.llm import PRICING_PER_MTOK, PROVIDERS, estimate_cost_usd, load_env, resolve

from .frames import Fotograma
from .taxonomy import clasificar, consecuencias

# Presupuesto de salida. Los modelos de razonamiento se gastan tokens pensando, asi que un
# presupuesto corto produce un "no contesta" que parece un "no hay nada".
PRESUPUESTO_INICIAL = 4000
PRESUPUESTO_MAXIMO = 16000

# Estimacion AL ALZA de lo que ocupan los fotogramas en la peticion, para el calculo del peor caso
# del presupuesto. Medido: 900-2000 tokens por analisis. Se declara por encima del maximo observado a
# proposito: quedarse corto aqui es lo que dejaria pasar un exceso de gasto.
TOKENS_ENTRADA_ESTIMADOS = 2500

# Presupuesto inicial por modelo, MEDIDO. `deepseek-v4-flash-vision-exp` es de razonamiento y gasta
# ~14.000 caracteres pensando antes de responder: con 4.000 tokens no llega, falla, y el reintento con
# 8.000 acierta. Empezar en 8.000 ahorra el intento fallido: ~60 s y el coste de una llamada entera
# por analisis. Se deja el valor general para el resto de modelos.
PRESUPUESTO_POR_MODELO = {
    # Medido, y es un problema de FONDO del modelo: gasta entre 5.000 y mas de 12.000 tokens
    # razonando antes de escribir nada, y no es estable. Con 4.000 y 8.000 falla; con 12.000 acierta
    # casi siempre, pero una ejecucion real quemo 46.194 caracteres de razonamiento sin llegar a
    # responder. Se pone el MAXIMO. Si aun asi no contesta, el sistema lo DICE (FalloVision) en vez
    # de dejar responder a un modelo que inventa: un fallo honesto vale mas que una invencion.
    "deepseek-v4-flash-vision-exp": 16000,
}

PROMPT = """Estos son fotogramas de un clip de carrera, en ORDEN CRONOLOGICO.

OJO: no son necesariamente consecutivos. Unos vienen de la zona de mas movimiento (donde suele estar
la accion) y otros estan repartidos por todo el clip para dar contexto. Los instantes reales de cada
uno van indicados al final del mensaje: usalos para saber cuanto tiempo pasa entre dos fotogramas. No
supongas que entre dos imagenes consecutivas hay medio segundo si los instantes dicen otra cosa.

Describe QUE OCURRE en la secuencia, no cada imagen por separado:
- que coches aparecen y como se mueven entre fotogramas,
- si hay CONTACTO entre ellos y en que instante,
- quien parece haber provocado la situacion y por que.

Responde SOLO con un objeto JSON, sin texto alrededor, con estas claves:
{
  "resumen": "que ha pasado, en una o dos frases",
  "contacto": true o false,
  "instante_contacto": segundos desde el inicio del clip, o null,
  "coches_implicados": ["descripcion breve de cada coche"],
  "maniobra": "descripcion corta de la maniobra",
  "posible_responsable": "cual de los coches, o null si no se puede saber",
  "rotulos": ["texto literal que aparezca EN PANTALLA (nombre del piloto, dorsal, equipo, vuelta)"],
  "indicios": ["SENALES de que ha pasado algo, aunque NO veas el golpe: coche cruzado o en
               angulo raro, coche detenido en pista, polvo, restos, coche fuera de trazada"],
  "no_determinable": "que NO puedes determinar con estas imagenes"
}

Sobre `rotulos`: si la retransmision muestra un rotulo con el nombre del piloto, su dorsal o su equipo
(por ejemplo "Pierre GASLY 10 ALPINE"), COPIALO TAL CUAL. Eso no es adivinar una identidad: es leer un
texto que esta escrito en la imagen, y es la unica forma legitima de saber quien es quien. Si no hay
ningun rotulo legible, deja la lista vacia.

El campo "no_determinable" es obligatorio: si no puedes ver algo (la causa, la intencion, lo que pasa
entre dos fotogramas), dilo ahi en vez de suponerlo.

MUY IMPORTANTE — no inventes.

1) NO inventes un incidente. Describe UNICAMENTE lo que ves con claridad. Si los coches circulan con
   normalidad y no hay incidente visible, dilo asi. NO deduzcas que ha pasado algo por el contexto: una
   bandera amarilla en pantalla, un coche lento o una nube de polvo lejana NO son un incidente visible.
   Decir que no se ve nada es un resultado correcto y valioso.

2) NO ADIVINES identidades: ni pilotos, ni equipos, ni dorsales. Distinguir un coche de otro por la
   imagen es poco fiable, y adivinar la identidad es inventar. Describe los coches por su COLOR y su
   POSICION: "el coche rojo de delante", "el que va por el interior".

   La UNICA excepcion es `rotulos`: si la identidad esta ESCRITA en pantalla, se lee y se copia. Leer
   un texto no es adivinar. Ejemplos INVALIDOS: "el Alpine de Colapinto", "el Mercedes #12" (deducidos
   de la imagen). Valido: `"rotulos": ["Pierre GASLY 10 ALPINE"]` porque esta escrito en el fotograma.

3) `indicios` NO es `contacto`. Si ves un coche cruzado, detenido, polvo o restos pero NO ves el
   momento del golpe, eso NO es "no hay incidente": es un incidente con el contacto no visible. Pon
   `contacto` en false y describe lo que SI ves en `indicios`. Un comisario no descarta un incidente
   porque no haya visto el golpe; mira las consecuencias.

Inventar un accidente o una identidad que no consta es el peor error posible en un sistema forense."""


class FalloVision(RuntimeError):
    """El modelo no llego a dar una observacion utilizable.

    Es una excepcion y no un valor de retorno a proposito: confundir "no contesta" con "no hay nada"
    es exactamente el error que este modulo existe para impedir.
    """


class ObservacionEstructurada(BaseModel):
    """Lo que el modelo debe devolver. Los campos opcionales lo son porque el modelo puede no saber."""

    resumen: str = ""
    contacto: bool | None = None
    instante_contacto: float | None = None
    coches_implicados: list[str] = Field(default_factory=list)
    maniobra: str = ""
    posible_responsable: str | None = None
    # Texto LITERAL leido en pantalla (rotulo del piloto, dorsal, equipo, vuelta). Es la unica fuente
    # de identidad legitima para metraje de retransmision: no se adivina, se lee.
    rotulos: list[str] = Field(default_factory=list)
    # Senales de incidente SIN contacto visible. Distinguen "no paso nada" de "paso algo y no veo el
    # golpe", que es una diferencia forense de primer orden: medido con el clip real de Colapinto, el
    # modelo describio "un coche oscuro cruzado/parado" y aun asi concluyo "no hay incidente".
    indicios: list[str] = Field(default_factory=list)
    no_determinable: str = ""


@dataclass
class Presupuesto:
    """Techo de gasto de un analisis. Se comprueba antes de cada llamada, no despues.

    OJO con el peor caso
    --------------------
    Comprobar solo lo YA gastado no acota el gasto: una llamada puede producir hasta
    `max_tokens_salida` tokens de salida, y con un modelo caro eso solo ya supera el techo. Medido
    sobre la tabla de precios real: el techo por defecto ($0,05) lo supera **una sola llamada** con
    **13 de los 31 modelos**, y con el mas caro (`kimi-k3`) la supera **4,8 veces**.

    Un techo que se comprueba antes de la llamada pero no cuenta lo que esa llamada PUEDE costar no
    es un techo: es un registro de lo que ya se gasto. Por eso `agotado()` recibe el peor caso, y por
    eso `tokens_asequibles()` deriva el limite de tokens del dinero que queda.
    """

    max_tokens_salida: int = PRESUPUESTO_MAXIMO
    max_llamadas: int = 4
    max_usd: float = 0.05
    llamadas: int = 0
    gastado_usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0

    def agotado(self, coste_peor_caso: float = 0.0) -> str | None:
        """Motivo por el que ya no se puede llamar, o None si queda margen.

        `coste_peor_caso` es lo que costaria la siguiente llamada si consumiera TODO su presupuesto
        de salida. Sin ese dato, el techo no acota nada (ver el docstring de la clase).
        """
        if self.llamadas >= self.max_llamadas:
            return f"se alcanzaron {self.max_llamadas} llamadas"
        total = self.gastado_usd + coste_peor_caso
        if total > self.max_usd:
            return (
                f"la siguiente llamada podria costar hasta ${coste_peor_caso:.4f} y llevaria el gasto "
                f"a ${total:.4f}, por encima del techo de ${self.max_usd:.4f}"
            )
        return None

    def tokens_asequibles(self, modelo: str) -> int:
        """Cuantos tokens de salida permite el dinero que queda, para este modelo.

        Es lo que ata el presupuesto de tokens al de dinero: sin esto, subir `max_tokens_salida` (o
        cambiar a un modelo mas caro) dispara el coste sin que el techo se entere.
        """
        precio = PRICING_PER_MTOK.get(modelo)
        if not precio or not precio.get("output"):
            # Sin precio no se puede acotar por dinero. Se deja el presupuesto de tokens y el coste
            # queda como DESCONOCIDO, no como cero (mismo criterio que `estimate_cost_usd`).
            return self.max_tokens_salida
        restante = max(0.0, self.max_usd - self.gastado_usd)
        # Se descuenta TAMBIEN la entrada: los fotogramas se envian igual, y contarlos solo en el
        # peor caso pero no aqui dejaria el total un poco por encima del techo. Es exactamente el
        # error que esta funcion existe para corregir, asi que no puede cometerlo ella.
        restante = max(0.0, restante - TOKENS_ENTRADA_ESTIMADOS / 1e6 * precio.get("input", 0.0))
        return int(restante / (precio["output"] / 1e6))


@dataclass
class Observacion:
    """Observacion del modelo mas su trazabilidad completa (modelo, tokens, coste, intentos)."""

    datos: ObservacionEstructurada
    categoria: str | None
    modelo: str
    tokens_in: int
    tokens_out: int
    coste_usd: float | None
    intentos: int
    finish_reason: str | None
    latencia_s: float
    estructurado: bool
    respuesta_cruda: str = ""
    avisos: list[str] = field(default_factory=list)
    # Segunda opinion: si dos modelos no coinciden en si hubo incidente, el sistema lo dice en vez de
    # elegir uno. Medido: los modelos de vision SE INVENTAN incidentes, asi que una sola lectura no
    # es una prueba.
    acuerdo: bool | None = None
    verificacion: dict | None = None

    def como_dict(self) -> dict:
        return {
            "datos": self.datos.model_dump(),
            "categoria": self.categoria,
            "modelo": self.modelo,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "coste_usd": self.coste_usd,
            "intentos": self.intentos,
            "finish_reason": self.finish_reason,
            "latencia_s": round(self.latencia_s, 2),
            "estructurado": self.estructurado,
            "avisos": self.avisos,
            "respuesta_cruda": self.respuesta_cruda[:2000],
            "acuerdo": self.acuerdo,
            "verificacion": self.verificacion,
        }

    @classmethod
    def desde_dict(cls, datos: dict) -> Observacion:
        """Reconstruye la observacion desde su `como_dict()` (lo que guarda la cache).

        Existe porque la cache guarda JSON y el pipeline trabaja con el dataclass: sin esto, leer la
        cache obligaria a cada consumidor a reconstruir el objeto a mano, y el primero que se olvidara
        de un campo introduciria un fallo silencioso justo en el camino que existe para ahorrar.
        """
        return cls(
            datos=ObservacionEstructurada(**datos["datos"]),
            categoria=datos.get("categoria"),
            modelo=datos.get("modelo", ""),
            tokens_in=datos.get("tokens_in", 0),
            tokens_out=datos.get("tokens_out", 0),
            coste_usd=datos.get("coste_usd"),
            intentos=datos.get("intentos", 0),
            finish_reason=datos.get("finish_reason"),
            latencia_s=datos.get("latencia_s", 0.0),
            estructurado=datos.get("estructurado", False),
            respuesta_cruda=datos.get("respuesta_cruda", ""),
            avisos=datos.get("avisos", []),
            acuerdo=datos.get("acuerdo"),
            verificacion=datos.get("verificacion"),
        )


# --------------------------------------------------------------------------------------------
# Llamada
# --------------------------------------------------------------------------------------------

def _cabeceras(resuelto, sesion: str | None) -> dict:
    load_env()
    clave = os.getenv(resuelto.key_env, "").strip()
    if not clave:
        raise FalloVision(f"falta {resuelto.key_env} en el entorno (o en .env)")
    cabeceras = {
        "Authorization": f"Bearer {clave}",
        "Content-Type": "application/json",
        **PROVIDERS[resuelto.provider].extra_headers,
    }
    # OpenCode Go devuelve 400 MissingSessionID sin esta cabecera, y pide identificar al cliente.
    proveedor = PROVIDERS[resuelto.provider]
    if proveedor.session_header and sesion:
        cabeceras[proveedor.session_header] = sesion
    return cabeceras


def _contenido(fotogramas: list[Fotograma], pregunta: str | None) -> list[dict]:
    """Texto primero y despues las imagenes, TODAS en el mismo mensaje.

    Mandarlas de una en una romperia el analisis: sin ver la secuencia no hay movimiento, y sin
    movimiento no hay incidente. La prueba de que el proveedor acepta varias imagenes por peticion
    esta en `tests/test_video_incidente.py`.
    """
    texto = pregunta or PROMPT
    # Los INSTANTES van en el texto: sin ellos el modelo no puede saber en que segundo ocurre nada
    # y se inventa la marca de tiempo. Medido: sin decírselos respondio "contacto en t=0,9 s" cuando
    # el contacto real estaba en t=1,4 s.
    instantes = ", ".join(f"#{i} t={f.t:.2f}s" for i, f in enumerate(fotogramas))
    texto = f"{texto}\n\nLos fotogramas van en este orden, con sus instantes reales: {instantes}."
    contenido: list[dict] = [{"type": "text", "text": texto}]
    for f in fotogramas:
        b64 = base64.b64encode(f.ruta.read_bytes()).decode()
        contenido.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
    return contenido


def _extraer_json(texto: str) -> tuple[ObservacionEstructurada, bool]:
    """JSON tolerante: quita vallas de markdown y busca el primer objeto equilibrado.

    Devuelve (datos, estructurado). Si no se puede parsear, NO se revienta: se conserva el texto
    crudo y se marca como no estructurado, porque una respuesta en prosa sigue siendo informacion.
    """
    limpio = texto.strip()
    limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", limpio, flags=re.MULTILINE).strip()
    candidato = limpio
    if not candidato.startswith("{"):
        inicio = candidato.find("{")
        if inicio >= 0:
            profundidad, fin = 0, -1
            for i, ch in enumerate(candidato[inicio:], start=inicio):
                profundidad += ch == "{"
                profundidad -= ch == "}"
                if profundidad == 0:
                    fin = i
                    break
            if fin > inicio:
                candidato = candidato[inicio : fin + 1]
    try:
        return ObservacionEstructurada(**json.loads(candidato)), True
    except (json.JSONDecodeError, TypeError, ValueError):
        return ObservacionEstructurada(resumen=texto.strip()[:500]), False


def _una_llamada(
    fotogramas: list[Fotograma],
    resuelto,
    pregunta: str | None,
    max_tokens: int,
    sesion: str | None,
    timeout: int,
) -> dict:
    """Una llamada al proveedor. Devuelve texto y uso, o lanza FalloVision si no contesta."""
    r = requests.post(
        f"{resuelto.base_url.rstrip('/')}/chat/completions",
        headers=_cabeceras(resuelto, sesion),
        json={
            "model": resuelto.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": _contenido(fotogramas, pregunta)}],
        },
        timeout=timeout,
    )
    if r.status_code != 200:
        raise FalloVision(f"HTTP {r.status_code} de {resuelto.model}: {r.text[:300]}")
    cuerpo = r.json()
    if not cuerpo.get("choices"):
        raise FalloVision(f"{resuelto.model} devolvio una respuesta sin 'choices': {str(cuerpo)[:200]}")

    eleccion = cuerpo["choices"][0]
    mensaje = eleccion.get("message") or {}
    texto = mensaje.get("content") or ""
    if isinstance(texto, list):  # la API de Responses devuelve bloques
        texto = " ".join(b.get("text", "") for b in texto if isinstance(b, dict))
    razonamiento = mensaje.get("reasoning_content") or ""

    uso = cuerpo.get("usage") or {}
    resultado = {
        "texto": texto,
        "tokens_in": uso.get("prompt_tokens") or 0,
        "tokens_out": uso.get("completion_tokens") or 0,
        "finish_reason": eleccion.get("finish_reason"),
        "razonamiento_chars": len(razonamiento),
    }

    if not texto.strip():
        # EL CASO IMPORTANTE: gasto tokens y no dijo nada. No es "no hay nada que ver".
        raise FalloVision(
            f"{resuelto.model} no devolvio respuesta: {resultado['tokens_out']} tokens consumidos, "
            f"{resultado['razonamiento_chars']} caracteres de razonamiento, "
            f"finish_reason={resultado['finish_reason']}"
        )
    return resultado


def _segunda_opinion(
    fotogramas: list[Fotograma],
    modelo: str,
    pregunta: str | None,
    presupuesto: Presupuesto,
    sesion: str | None,
    timeout: int,
    avisos: list[str],
) -> dict | None:
    """Pregunta lo mismo a un SEGUNDO modelo y devuelve su veredicto.

    No pretende ser una verdad: dos modelos pueden equivocarse igual. Pero cuando NO coinciden, eso es
    informacion: el caso no es concluyente y hay que mirarlo a mano.
    """
    try:
        segundo = resolve("vision", model=modelo)
    except Exception as exc:  # noqa: BLE001
        avisos.append(f"no se pudo resolver el verificador {modelo!r}: {exc}")
        return None
    motivo = presupuesto.agotado()
    if motivo:
        avisos.append(f"sin presupuesto para la segunda opinion: {motivo}")
        return None
    try:
        presupuesto.llamadas += 1
        resultado = _una_llamada(
            fotogramas, segundo, pregunta,
            PRESUPUESTO_POR_MODELO.get(modelo, PRESUPUESTO_INICIAL), sesion, timeout,
        )
    except FalloVision as exc:
        avisos.append(f"el verificador {modelo} no contesto: {exc}")
        return None

    coste = estimate_cost_usd(modelo, resultado["tokens_in"], resultado["tokens_out"])
    presupuesto.tokens_in += resultado["tokens_in"]
    presupuesto.tokens_out += resultado["tokens_out"]
    if coste is not None:
        presupuesto.gastado_usd += coste
    datos, _ = _extraer_json(resultado["texto"])
    return {"modelo": modelo, "contacto": datos.contacto, "resumen": datos.resumen[:200],
            "coste_usd": coste}


def analizar(
    fotogramas: list[Fotograma],
    *,
    pregunta: str | None = None,
    modelo: str | None = None,
    modelo_respaldo: str | None = None,  # si se usa, elegirlo por FIABILIDAD medida, no por disponibilidad
    presupuesto: Presupuesto | None = None,
    sesion: str | None = None,
    timeout: int = 300,
    verificar_con: str | None = None,
) -> Observacion:
    """Observa una secuencia de fotogramas, con reintento de presupuesto y modelo de respaldo.

    Politica ante el fallo silencioso:
      1. Primer intento con el presupuesto inicial.
      2. Si no contesta, se DOBLA el presupuesto (el modelo se quedo razonando sin margen).
      3. Si sigue sin contestar, se cambia al modelo de respaldo.
      4. Si nada funciona, `FalloVision`. Nunca se devuelve una observacion vacia como si fuera un
         resultado.
    """
    if not fotogramas:
        raise FalloVision("no hay fotogramas que analizar")

    presupuesto = presupuesto or Presupuesto()
    sesion = sesion or "f1-steward-forense"

    avisos: list[str] = []
    resuelto = resolve("vision", model=modelo) if modelo else resolve("vision")
    candidatos = [resuelto]
    if modelo_respaldo and modelo_respaldo != resuelto.model:
        try:
            candidatos.append(resolve("vision", model=modelo_respaldo))
        except Exception as exc:  # noqa: BLE001 - un respaldo que no resuelve no debe impedir el analisis
            avisos.append(f"el modelo de respaldo {modelo_respaldo!r} no se pudo resolver: {exc}")

    intentos = 0
    ultimo_error: str | None = None
    t0 = time.time()

    for indice, candidato in enumerate(candidatos):
        limite = PRESUPUESTO_POR_MODELO.get(candidato.model, PRESUPUESTO_INICIAL)
        for _vuelta in range(2):
            # El limite de tokens se recorta a lo que el dinero que queda permite pagar. Sin esto,
            # el techo en USD y el presupuesto en tokens serian dos numeros independientes, y el
            # segundo podria reventar al primero.
            limite = min(limite, presupuesto.tokens_asequibles(candidato.model))
            if limite <= 0:
                avisos.append("presupuesto agotado antes de llamar: no queda dinero para tokens de salida")
                break
            # El peor caso incluye la ENTRADA (los fotogramas, que se envian igual) ademas de la
            # salida. La entrada se estima al alza a proposito: medido, los fotogramas ocupan
            # 900-2000 tokens, y quedarse corto aqui es lo que dejaria pasar un exceso de gasto.
            peor = estimate_cost_usd(candidato.model, TOKENS_ENTRADA_ESTIMADOS, limite) or 0.0
            motivo = presupuesto.agotado(peor)
            if motivo:
                avisos.append(f"presupuesto agotado antes de llamar: {motivo}")
                break
            intentos += 1
            presupuesto.llamadas += 1
            try:
                resultado = _una_llamada(fotogramas, candidato, pregunta, limite, sesion, timeout)
            except FalloVision as exc:
                ultimo_error = str(exc)
                avisos.append(f"intento {intentos} ({candidato.model}, {limite} tok): {exc}")
                limite = min(limite * 2, PRESUPUESTO_MAXIMO)
                continue

            coste = estimate_cost_usd(candidato.model, resultado["tokens_in"], resultado["tokens_out"])
            presupuesto.tokens_in += resultado["tokens_in"]
            presupuesto.tokens_out += resultado["tokens_out"]
            if coste is None:
                avisos.append(
                    f"{candidato.model} no esta en la tabla de precios: el coste NO se puede medir "
                    f"(se anota como desconocido, no como cero)"
                )
            else:
                presupuesto.gastado_usd += coste

            datos, estructurado = _extraer_json(resultado["texto"])
            if not estructurado:
                avisos.append("la respuesta no era JSON valido; se conserva el texto crudo")

            # --- Segunda opinion independiente ---
            acuerdo, verificacion = None, None
            # `verificar_con == "mismo"` repite la pregunta con el MISMO modelo. No es una segunda
            # fuente independiente, pero mide su propia inestabilidad, que en estos modelos es real
            # (medido: el mismo prompt da respuestas distintas en llamadas distintas). Cuando el
            # modelo principal es el unico fiable, esta es la verificacion que informa de algo.
            if verificar_con == "mismo":
                verificar_con = candidato.model
            if verificar_con:
                verificacion = _segunda_opinion(
                    fotogramas, verificar_con, pregunta, presupuesto, sesion, timeout, avisos,
                )
                if verificacion is not None:
                    # Se comparan los dos veredictos de CONTACTO, que es el campo estructurado del que
                    # depende todo lo demas (categoria, articulos, sancion).
                    acuerdo = (datos.contacto is not None
                               and verificacion.get("contacto") is not None
                               and bool(datos.contacto) == bool(verificacion["contacto"]))
                if acuerdo is False:
                    quien = ("las dos lecturas del mismo modelo" if verificar_con == candidato.model
                             else f"{candidato.model} y {verificar_con}")
                    avisos.append(
                        f"DISCREPANCIA: {quien} no coinciden en si hubo incidente. Una sola lectura de "
                        f"un modelo de vision no es una prueba."
                    )

            candidatas = clasificar(f"{datos.resumen} {datos.maniobra} {datos.no_determinable}")
            categoria = candidatas[0][0] if candidatas else None
            if categoria == "causing_a_collision" and datos.contacto is False:
                # El campo estructurado manda sobre las palabras de la prosa. Medido: el modelo
                # escribio "sin que se aprecie un choque" y el clasificador sacaba "Provocar una
                # colision" — el sistema se contradecia a si mismo en el mismo informe.
                candidatas = [(c, n) for c, n in candidatas if c != "causing_a_collision"]
                categoria = candidatas[0][0] if candidatas else None
                avisos.append(
                    "se descarto la categoria 'causing_a_collision': la observacion dice que NO hubo "
                    "contacto y la palabra aparecia en una negacion"
                )
            # Las consecuencias de la PROSA se suman a las que el modelo declaro en `indicios`. Un
            # incidente no puede descartarse porque el modelo haya descrito el trompo en el resumen en
            # vez de en el campo estructurado (medido: paso exactamente eso con el clip de Colapinto).
            del_texto = consecuencias(f"{datos.resumen} {datos.maniobra}")
            if del_texto:
                datos.indicios = list(dict.fromkeys([*datos.indicios, *del_texto]))

            if datos.contacto is False and datos.indicios:
                # Distincion forense de primer orden: "no paso nada" NO es lo mismo que "paso algo y no
                # veo el golpe". Medido con el clip real de Colapinto: el modelo describio "un coche
                # oscuro cruzado/parado" y aun asi el sistema concluyo "sin incidente". Un comisario no
                # descarta un incidente porque no haya visto el golpe; mira las consecuencias.
                avisos.append(
                    "HAY INDICIOS de incidente sin contacto visible ("
                    + "; ".join(datos.indicios[:3])
                    + "). No es lo mismo que 'no paso nada': el informe no puede descartarlo."
                )
            if categoria is None and datos.contacto is True:
                # El campo estructurado es mas fiable que buscar palabras en la prosa: si el modelo
                # afirma que hubo contacto y ninguna otra categoria encaja, es una colision. Medido:
                # describio "golpea lateralmente al coche rojo" y el clasificador por palabras no lo
                # reconocia, asi que la categoria salia NO DETERMINADA teniendo el dato delante.
                categoria = "causing_a_collision"
            return Observacion(
                datos=datos,
                categoria=categoria,
                modelo=candidato.model,
                tokens_in=resultado["tokens_in"],
                tokens_out=resultado["tokens_out"],
                coste_usd=coste,
                intentos=intentos,
                finish_reason=resultado["finish_reason"],
                latencia_s=time.time() - t0,
                estructurado=estructurado,
                respuesta_cruda=resultado["texto"],
                avisos=avisos,
                acuerdo=acuerdo,
                verificacion=verificacion,
            )

        if indice < len(candidatos) - 1:
            avisos.append(f"se cambia al modelo de respaldo tras fallar {candidato.model}")

    raise FalloVision(
        "ningun modelo de vision devolvio una observacion utilizable. "
        f"Ultimo error: {ultimo_error}. Intentos: {intentos}, "
        f"tokens gastados: {presupuesto.tokens_in} in / {presupuesto.tokens_out} out."
    )
