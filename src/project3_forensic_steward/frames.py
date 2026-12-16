"""Fotogramas de un video de incidente: extraccion, seleccion y coste cero (Hitos 3.6 y 3.8).

Las dos decisiones que gobiernan este modulo
-------------------------------------------
**1. La seleccion de fotogramas decide lo que el sistema puede ver.** Medido en el prototipo: con 4
fotogramas repartidos uniformemente, el contacto cayo *entre* dos fotogramas y el modelo dijo, con
razon, que no podia confirmarlo. Un incidente se decide en decimas de segundo.

**2. Localizar el incidente no debe costar tokens.** El movimiento se detecta a nivel de pixel con
Pillow (coste $0) y solo despues se llama al modelo, y solo con los fotogramas que contienen algo.
Los fotogramas que no se envian cuestan exactamente cero: es el mayor ahorro disponible.

Por eso el flujo es **grueso -> fino**: una pasada barata y local a baja resolucion para encontrar la
ventana del incidente, y una pasada densa dentro de esa ventana a la resolucion de trabajo.

Sobre la resolucion: se midio que por debajo de ~0,23 MP (640x360) **no se ahorra nada**. Con 7
fotogramas (`scripts/medir_suelo_facturacion.py`): 640x360, 320x180 y 160x90 facturan **los mismos
1.385 tokens de entrada**, y 1280x720 factura **4.087** (3x mas) sin aportar nada que el suelo no de.
Bajar mas solo pierde detalle, asi que `RESOLUCION_TRABAJO` es el suelo practico, no una preferencia
estetica.

La medicion anterior (900 tokens con 4 fotogramas) era correcta para su configuracion, pero el
pipeline hoy envia 7-12: **un numero medido tiene fecha de caducidad y no avisa**. Se rehizo con la
configuracion real antes de dar el suelo por bueno.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
CACHE_DIR = RAIZ / "data" / "outputs" / "video_frames"

# Version del formato de `analisis.json`. Se sube cuando cambia lo que se guarda, y las entradas de
# una version anterior se IGNORAN (se vuelven a generar).
#
# Por que: la v1 guardaba `n_gruesos` (solo la cuenta) y la v2 guarda los fotogramas enteros, porque
# `case_file` los usa para imprimir cuantos hubo. Sin esta comprobacion, una entrada v1 se leeria
# como valida y el informe diria "0 fotogramas de localizacion" — un numero falso con el mismo
# aspecto que uno bueno. Cambiar el formato de una cache sin invalidarla es como no versionarla.
VERSION_CACHE = 2

# Suelo de facturacion medido: por debajo de esto el proveedor cobra lo mismo y se pierde detalle.
RESOLUCION_TRABAJO = (640, 360)
# Resolucion de la pasada de localizacion: solo se usa para medir movimiento, no se envia a nadie.
RESOLUCION_GRUESA = (160, 90)
# Lado de la miniatura con la que se compara movimiento.
LADO_METRICA = 64
# Separacion entre fotogramas finos, en segundos. Es la RESOLUCION TEMPORAL del analisis: un contacto
# dura ~0,2-0,5 s, asi que con 0,7 s se muestrea al menos una vez un incidente corto. NO se deriva del
# tamano de la ventana a proposito: si se deriva, pedir menos fotogramas abre un hueco justo donde
# esta el contacto (medido con 2 fotogramas en una ventana de 12 s: quedaban a 12 s de distancia).
PASO_FINO = 0.7


@dataclass
class Fotograma:
    """Un fotograma con su instante y, si se calculo, su movimiento respecto al anterior."""

    ruta: Path
    t: float
    movimiento: float = 0.0
    es_clave: bool = False

    def como_dict(self) -> dict:
        d = asdict(self)
        d["ruta"] = str(self.ruta)
        return d


@dataclass
class Analisis:
    """Resultado de preparar un video: la ventana del incidente y los fotogramas que se enviaran."""

    video: Path
    duracion: float
    ventana: tuple[float, float] | None
    clave: str  # hash del video, para cachear
    finos: list[Fotograma] = field(default_factory=list)
    gruesos: list[Fotograma] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)

    @property
    def coste_local(self) -> int:
        """Tokens gastados en localizar el incidente: siempre cero, y conviene decirlo."""
        return 0

    def como_dict(self) -> dict:
        return {
            "version": VERSION_CACHE,
            "video": str(self.video),
            "duracion": round(self.duracion, 3),
            "ventana": [round(v, 3) for v in self.ventana] if self.ventana else None,
            "clave": self.clave,
            "finos": [f.como_dict() for f in self.finos],
            # Los `gruesos` van ENTEROS y no solo su cuenta: `case_file` los usa para imprimir
            # "Localizacion del incidente: $0 (N fotogramas)". Restaurarlos vacios haria que el
            # informe dijera "0 fotogramas" — un numero falso con el mismo aspecto que uno bueno.
            "gruesos": [f.como_dict() for f in self.gruesos],
            "notas": self.notas,
        }


# --------------------------------------------------------------------------------------------
# ffmpeg
# --------------------------------------------------------------------------------------------

def duracion(video: Path) -> float:
    """Duracion del video en segundos, leida de la salida de ffmpeg."""
    salida = subprocess.run(["ffmpeg", "-i", str(video)], capture_output=True, text=True).stderr
    for linea in salida.splitlines():
        if "Duration:" in linea:
            reloj = linea.split("Duration:")[1].split(",")[0].strip()
            h, m, s = reloj.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


def extraer_en(
    video: Path,
    marcas: list[float],
    resolucion: tuple[int, int] | None = RESOLUCION_TRABAJO,
    destino: Path | None = None,
) -> list[Fotograma]:
    """Extrae un fotograma por cada marca de tiempo (segundos).

    Se extrae por MARCA DE TIEMPO (`-ss`) y no con un filtro `select`: las comillas de un filtro son
    sintaxis de shell y, al pasar el argumento directamente, ffmpeg falla con un codigo opaco. Ya
    paso durante el prototipo.
    """
    destino = destino or (CACHE_DIR / "frames")
    destino.mkdir(parents=True, exist_ok=True)
    fotogramas: list[Fotograma] = []
    for i, marca in enumerate(marcas):
        salida = destino / f"f{i:03d}.png"
        t_real = _extraer_uno(video, marca, salida)
        if resolucion:
            _reescalar(salida, resolucion)
        fotogramas.append(Fotograma(ruta=salida, t=round(t_real, 3)))
    return fotogramas


def _extraer_uno(video: Path, marca: float, salida: Path, reintentos: int = 4) -> float:
    """Extrae un fotograma, retrocediendo si la marca pedida no existe.

    Pedir un fotograma pegado al final de un video FALLA de verdad: ffmpeg no encuentra cuadro y
    devuelve un error opaco (`frame= 0 ... time=N/A`). Se retrocede en pasos de 60 ms, que es menos
    de lo que dura un fotograma a 15 fps, asi que el instante elegido sigue siendo el mismo.
    """
    marca = max(0.0, marca)
    for intento in range(reintentos):
        t = max(0.0, marca - intento * 0.06)
        proceso = subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(salida)],
            capture_output=True, text=True,
        )
        if proceso.returncode == 0 and salida.exists() and salida.stat().st_size > 0:
            return t
    detalle = proceso.stderr.strip().splitlines()[-1] if proceso.stderr else "sin detalle"
    raise RuntimeError(f"ffmpeg no pudo extraer el fotograma cerca de t={marca:.2f}s: {detalle}")


def _reescalar(ruta: Path, resolucion: tuple[int, int]) -> None:
    """Reescala en el sitio, conservando el encuadre (no recorta)."""
    with Image.open(ruta) as img:
        if img.size != resolucion:
            img.convert("RGB").resize(resolucion, Image.LANCZOS).save(ruta, optimize=True)


# --------------------------------------------------------------------------------------------
# Movimiento (coste cero, sin LLM)
# --------------------------------------------------------------------------------------------

def _miniatura(ruta: Path) -> np.ndarray:
    """Miniatura en escala de grises, para comparar fotogramas sin depender del tamano original."""
    with Image.open(ruta) as img:
        gris = img.convert("L").resize((LADO_METRICA, LADO_METRICA), Image.BILINEAR)
        return np.asarray(gris, dtype=np.float32)


def movimiento_entre(rutas: list[Path]) -> list[float]:
    """Movimiento de cada fotograma respecto al anterior (0.0 en el primero).

    Es una diferencia media de pixeles sobre miniaturas: determinista, local y gratis. No pretende
    entender la escena, solo responder a "¿aqui esta pasando algo?".
    """
    if not rutas:
        return []
    metricas = [0.0]
    anterior = _miniatura(rutas[0])
    for ruta in rutas[1:]:
        actual = _miniatura(ruta)
        metricas.append(float(np.abs(actual - anterior).mean()))
        anterior = actual
    return metricas


# Margen por defecto alrededor del instante esperado. La incertidumbre de la sincronizacion medida es
# de ~3 s, asi que 15 s es cinco veces eso: tolera que el corte no este exactamente centrado, y sigue
# excluyendo un pico a un minuto de distancia (que es lo que ganaba antes).
MARGEN_ESPERADO_S = 15.0


def t_esperado_del_clip(video: Path) -> float | None:
    """Instante del incidente DENTRO del clip, si el clip lo trae escrito al lado.

    Lo escribe `scripts/cortar_incidentes.py` al cortar: quien corta sabe alrededor de que hora lo
    hace, y ese dato es el que evita que la ventana se vaya a un corte de camara. Devolver `None` es
    un resultado legitimo (un clip que no se corto con esa herramienta no lo tiene), no un error.
    """
    lado = video.with_suffix(".json")
    if not lado.exists():
        return None
    try:
        datos = json.loads(lado.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    valor = datos.get("t_esperado")
    return float(valor) if isinstance(valor, (int, float)) else None


def _pico_de_movimiento(
    tiempos: list[float],
    metricas: list[float],
    ventana: tuple[float, float],
    centro: float | None = None,
    margen: float = MARGEN_ESPERADO_S,
) -> float | None:
    """Instante del pico de movimiento DENTRO de la ventana. Es donde esta el incidente.

    `centro`/`margen` aplican el MISMO prior temporal que `ventana_incidente`, y son imprescindibles
    aqui: la ventana puede cubrir el clip entero (cuando el movimiento esta alto en todas partes, el
    episodio se expande hasta los bordes) y entonces elegir el maximo "dentro de la ventana" es elegir
    el maximo global — justo lo que el prior venia a evitar. Medido: con el prior aplicado solo en
    `ventana_incidente`, la ventana y los fotogramas salian **identicos** a los de sin prior.
    """
    ini, fin = ventana
    dentro = [(t, m) for t, m in zip(tiempos, metricas, strict=True) if ini <= t <= fin]
    if centro is not None and margen > 0:
        con_prior = [par for par in dentro if abs(par[0] - centro) <= margen]
        # Si el prior no deja ninguna muestra, se cae al comportamiento sin prior en vez de devolver
        # None: quedarse sin ventana es peor que buscar en todo el clip y decirlo.
        dentro = con_prior or dentro
    if not dentro:
        return None
    return max(dentro, key=lambda par: par[1])[0]


def ventana_incidente(
    tiempos: list[float],
    metricas: list[float],
    duracion: float = 0.0,
    umbral_rel: float = 0.25,
    centro: float | None = None,
    margen: float = MARGEN_ESPERADO_S,
) -> tuple[float, float] | None:
    """Ventana de tiempo donde ocurre el incidente.

    NO basta con centrar la ventana en el pico de movimiento, y esto se descubrio midiendo: el pico
    de diferencia de pixeles esta en la APROXIMACION (los coches se mueven rapido), no en el golpe.
    En el video de prueba el pico caia en t=0,68 s y el contacto real en t=1,4 s, asi que una ventana
    centrada en el pico **dejaba el contacto fuera**. Justo el fallo que este modulo debia evitar.

    Por eso la ventana se define por el EPISODIO de movimiento, no por su maximo:
      - arranca donde el movimiento empieza a superar el umbral (la aproximacion),
      - termina donde el movimiento se desploma (el coche se detiene: esa es la consecuencia),
      - y se alarga un margen hacia delante, porque **lo forense es lo de despues**: donde acabaron
        los coches, si uno se fue fuera de pista.

    Alargar la ventana no cuesta tokens: el numero de fotogramas es fijo, solo se reparten sobre un
    intervalo mayor. Lo que cuesta es la CANTIDAD de fotogramas.
    """
    if not tiempos or not metricas or max(metricas) <= 0:
        return None

    # EL PRIOR TEMPORAL, y por que existe.
    #
    # Cuando se sabe CUANDO ocurrio el incidente (los mensajes de la FIA lo dan, y el clip se corta
    # alrededor de ese instante), buscar el pico de movimiento en TODO el clip tira el dato mas fuerte
    # que se tiene. Y lo que gana entonces no es el incidente: medido en el clip de los McLaren
    # (150 s), el pico global caia en t=127 s — un plano **sin coches** — a **57 s** del incidente,
    # mientras que el pico dentro de +/-20 s caia en t=69 s, a **1 s**. La ventana elegida excluia el
    # incidente que el clip contenia.
    #
    # Se probaron antes dos discriminadores locales para arreglarlo SIN el prior, y los dos se
    # midieron como falsos: la EXTENSION del cambio (un corte cambia toda la imagen) correlaciona 0,90
    # con la diferencia media — son la misma medida — y la FORMA temporal (un corte seria un pico
    # aislado) tampoco separa: de los 8 picos mayores, 3 salen aislados y 5 acompanados, mezclados sin
    # orden. Los dos quedan escritos como resultados negativos en `docs/hallazgos_deteccion_singapur.md`.
    #
    # Si el centro no cae dentro del clip o no hay muestras ahi, se dice y se busca en todo: un prior
    # equivocado no puede dejar el sistema sin ventana.
    elegibles = list(range(len(metricas)))
    if centro is not None and margen > 0:
        dentro = [i for i, t in enumerate(tiempos) if abs(t - centro) <= margen]
        if dentro:
            elegibles = dentro
    pico = max(elegibles, key=lambda i: metricas[i])
    umbral = max(metricas) * umbral_rel

    inicio = pico
    while inicio > 0 and metricas[inicio - 1] >= umbral:
        inicio -= 1
    fin_accion = pico
    while fin_accion < len(metricas) - 1 and metricas[fin_accion + 1] >= umbral:
        fin_accion += 1

    # Margenes proporcionales al video, con minimos absolutos: en un clip corto 0,2 s ya es contexto.
    antes = max(0.20, 0.10 * duracion)
    despues = max(0.50, 0.25 * duracion)
    return (max(0.0, tiempos[inicio] - antes), tiempos[fin_accion] + despues)


def deduplicar(fotogramas: list[Fotograma], umbral: float = 0.02) -> list[Fotograma]:
    """Quita fotogramas identicos al anterior.

    Medido en la prueba: muestrear a un intervalo parecido al de los fotogramas del video produce
    pares identicos (movimiento 0,000). Enviar dos veces la misma imagen cuesta tokens y no aporta
    informacion. El primero siempre se conserva.
    """
    if not fotogramas:
        return []
    unicos = [fotogramas[0]]
    for f in fotogramas[1:]:
        if f.movimiento >= umbral:
            unicos.append(f)
    return unicos


# --------------------------------------------------------------------------------------------
# Flujo completo
# --------------------------------------------------------------------------------------------

def clave_de_cache(video: Path, sufijo: str = "") -> str:
    """Hash del video. Reanalizar el mismo video debe costar $0, y en una demo se repite mucho.

    `sufijo` distingue analisis del MISMO video que no dan el mismo resultado. Hoy se usa para el
    prior temporal: analizar un clip sabiendo cuando ocurrio el incidente y sin saberlo produce
    ventanas distintas, asi que **tienen que ser dos entradas de cache**. Sin esto, la segunda
    ejecucion devolveria el resultado de la primera y una de las dos seria falsa — con el mismo
    aspecto de dato verificado que las demas.
    """
    h = hashlib.sha256()
    with video.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    base = h.hexdigest()[:16]
    if sufijo:
        base += "_" + hashlib.sha256(sufijo.encode()).hexdigest()[:8]
    return base


# Valor por defecto de `t_esperado`: usar el que el clip trae escrito, si lo trae.
#
# Por que es el defecto y no algo que hay que pedir: medido, el evaluador (`evaluar_steward.py`)
# llamaba a `preparar(clip)` sin el dato, asi que **medía el comportamiento viejo** mientras el
# producto ya usaba el nuevo. Una herramienta de medida que no recorre el mismo camino que el
# producto mide otra cosa. Poniendolo por defecto, TODOS los llamantes lo usan.
# `None` sigue significando "sin dato, busca a ciegas" y se usa para medir la diferencia.
AUTO = "auto"


def preparar(
    video: Path,
    n_gruesos: int = 24,
    n_finos: int = 8,
    resolucion: tuple[int, int] = RESOLUCION_TRABAJO,
    destino: Path | None = None,
    forzar: bool = False,
    t_esperado: float | None | str = AUTO,
    margen_esperado: float = MARGEN_ESPERADO_S,
) -> Analisis:
    """Localiza el incidente con una pasada gruesa y extrae fotogramas densos en su ventana.

    Devuelve los fotogramas "finos", que son los que se envian al modelo, y las metricas de la
    pasada gruesa, que sirven para dibujar la linea temporal del expediente.

    Si el video ya se preparo antes, devuelve el resultado guardado: repetir cuesta **$0 y 0 s**.
    Sin esto, la extraccion de fotogramas con ffmpeg se repite entera en cada ejecucion (medido:
    ~1m17s para tres clips) aunque la llamada al modelo si estuviera cacheada.
    """
    if not video.exists():
        raise FileNotFoundError(f"no existe el video: {video}")

    # `auto` se resuelve AQUI, antes de la clave: asi el mismo clip analizado por `auto` y por el
    # valor explicito comparte entrada de cache, en vez de duplicarla.
    if isinstance(t_esperado, str):
        t_esperado = t_esperado_del_clip(video) if t_esperado == AUTO else None

    # El sufijo lleva TODO lo que cambia la ventana: sin el, la cache devolveria el analisis hecho
    # con otros parametros (es la regla de siempre: la clave lleva lo que cambia la respuesta).
    sufijo = f"prior:{t_esperado}:{margen_esperado}" if t_esperado is not None else ""
    clave = clave_de_cache(video, sufijo)
    base = destino or (CACHE_DIR / clave)

    if not forzar:
        cacheado = leer_cache(video, destino, sufijo)
        if cacheado is not None:
            cacheado.notas.append("preparacion reutilizada de cache (0 s, sin ffmpeg)")
            return cacheado
    dur = duracion(video)
    analisis = Analisis(video=video, duracion=dur, ventana=None, clave=clave)

    if dur <= 0:
        analisis.notas.append("no se pudo leer la duracion; se usa un reparto uniforme")
        dur = 2.0

    # --- Pasada gruesa: reparto amplio, resolucion minima, solo para medir movimiento ---
    n_gruesos = max(3, n_gruesos)
    # Se deja un margen al final: el ultimo fotograma de un video no siempre es extraible.
    fin_util = max(0.05, dur - 0.08)
    marcas_gruesas = [0.02 + (fin_util - 0.02) * i / (n_gruesos - 1) for i in range(n_gruesos)]
    gruesos = extraer_en(video, marcas_gruesas, RESOLUCION_GRUESA, base / "gruesos")
    metricas = movimiento_entre([f.ruta for f in gruesos])
    for f, m in zip(gruesos, metricas, strict=True):
        f.movimiento = round(m, 4)
    analisis.gruesos = gruesos

    ventana = ventana_incidente([f.t for f in gruesos], metricas, duracion=dur,
                                centro=t_esperado, margen=margen_esperado)
    if t_esperado is not None:
        # Se declara, para que quien lea el informe sepa que la busqueda NO fue a ciegas.
        analisis.notas.append(
            f"busqueda restringida a t={t_esperado - margen_esperado:.1f}-"
            f"{t_esperado + margen_esperado:.1f}s, alrededor del instante que da la FIA "
            f"(t={t_esperado:.1f}s): sin esto, el pico de movimiento cae en un corte de camara "
            f"(medido: 57s de error frente a 1s)"
        )
    if ventana is None:
        analisis.notas.append("sin movimiento detectable: reparto uniforme y aviso de que no se localizo nada")
        marcas_finas = [0.05 + (fin_util - 0.05) * (0.10 + 0.75 * i / max(1, n_finos - 1)) for i in range(n_finos)]
    else:
        analisis.ventana = ventana
        ini, fin = ventana
        # Los fotogramas se CONCENTRAN en el pico de movimiento, no se reparten por la ventana.
        #
        # Por que: repartirlos uniformemente ata la separacion al TAMANO DE LA VENTANA, y entonces
        # pedir menos fotogramas abre huecos. Medido con 2 fotogramas en una ventana de 12 s: los dos
        # caian a 12 s de distancia y un contacto de 0,2 s se queda justo en medio, invisible. Y el
        # contacto esta en el PICO: el resto de la ventana es contexto.
        #
        # Con paso fijo, la separacion es la resolucion temporal que se necesita para no perder el
        # contacto, y el numero de fotogramas solo decide CUANTO contexto se coge alrededor. Asi bajar
        # de 7 a 3 fotogramas abarata sin abrir un agujero en el sitio que importa.
        pico = _pico_de_movimiento([f_.t for f_ in gruesos], metricas, ventana,
                                   centro=t_esperado, margen=margen_esperado)
        if t_esperado is not None:
            # CON el dato, el ancla es el dato.
            #
            # Los fotogramas se colocan "desde el pico hacia delante" porque sin dato el pico es la
            # APROXIMACION y el contacto va despues. Pero si se sabe cuando ocurrio, esa suposicion
            # solo puede estropearlo: medido en un clip de 30 s de la sprint, el pico cayo en t=19 s y
            # el incidente estaba en t=15 s — **4 s DETRAS del pico** — asi que los fotogramas salieron
            # de 19 hacia delante y el incidente quedo fuera. La ventana elegida (16-34) tampoco lo
            # contenia.
            #
            # Y la ventana se estira si hace falta para CONTENER el instante conocido: una ventana que
            # no incluye el incidente que sabemos que esta ahi no es una ventana.
            centro = t_esperado
            ini = min(ini, t_esperado - 1.0)
            fin = max(fin, t_esperado + 1.0)
            analisis.ventana = (ini, fin)
            analisis.notas.append(
                f"los fotogramas se anclan al instante conocido (t={t_esperado:.2f}s) y la ventana se "
                f"estira para contenerlo: sin el dato se anclaban al pico de movimiento, que puede "
                f"caer DETRAS del incidente (medido: pico en t=19s, incidente en t=15s)"
            )
        else:
            centro = pico if pico is not None else (ini + fin) / 2
        # Los fotogramas van del pico HACIA DELANTE, no centrados en el.
        #
        # Por que: el pico de movimiento es la APROXIMACION (los coches se mueven rapido), no el golpe.
        # Medido en el video de prueba: pico en t=0,68 s y contacto real en t=1,40 s, o sea +0,72 s
        # DESPUES del pico. Centrar los fotogramas en el pico deja el contacto fuera por delante, y
        # recortar el numero de fotogramas lo empeora: con 2 fotogramas centrados (+-0,35 s) el
        # contacto medido quedaria fuera del todo.
        marcas_finas = [centro - PASO_FINO / 2 + i * PASO_FINO for i in range(n_finos)]
        marcas_finas = [min(max(m, ini), fin) for m in marcas_finas]
        analisis.notas.append(
            f"fotogramas desde el pico (t={centro:.2f}s) hacia delante, paso {PASO_FINO}s: "
            f"cubren t={min(marcas_finas):.2f}-{max(marcas_finas):.2f}s "
            f"(el contacto suele ir DESPUES del pico: medido +0,72 s)"
        )
        # La ventana anade un margen hacia delante que PUEDE pasarse del final del video (medido con
        # un clip de 9,59 s: se pedia el fotograma 10,21 s y ffmpeg fallaba). Se recorta al rango util.
        fuera = [m for m in marcas_finas if m > fin_util]
        if fuera:
            marcas_finas = [min(m, fin_util) for m in marcas_finas]
            analisis.notas.append(
                f"{len(fuera)} fotograma(s) ajustado(s): la ventana llegaba a t={max(fuera):.2f}s "
                f"y el video acaba en t={dur:.2f}s"
            )
        analisis.notas.append(
            # Se informa de `analisis.ventana`, no de la local: con el prior la ventana se estira
            # despues, y el informe diria una cosa mientras se guarda otra.
            f"incidente localizado en t={analisis.ventana[0]:.2f}-{analisis.ventana[1]:.2f}s "
            f"(pico de movimiento {max(metricas):.2f}); localizarlo no gasto tokens"
        )

    # --- Fotogramas de CONTEXTO: repartidos por TODO el clip ---
    #
    # Por que existen (medido con clips reales): la ventana da detalle, pero en un clip de 18 s cubre
    # solo ~2 s. Con dos incidentes reales de la FIA (Colapinto->Gasly+Norris y Lindblad->Lawson) el
    # sistema dijo "no hay contacto" porque el momento del golpe no caia dentro de la ventana. El
    # triaje, que mira el clip entero, SI los encontro. La ventana y el reparto no compiten: la
    # ventana da detalle, el reparto da cobertura. Mandar solo una de las dos cosas falla.
    # La cobertura real de los fotogramas finos es ~(n_finos-1) * PASO_FINO segundos, NO el tamano de
    # la ventana. La primera version comparaba contra la ventana y no se activaba: en un clip de 18 s
    # con una ventana de 11 s daba por buena una cobertura de 2 s. Se compara contra la COBERTURA.
    cobertura = (n_finos - 1) * PASO_FINO
    marcas_contexto: list[float] = []
    if dur > 2 * cobertura:
        # Un fotograma de contexto cada ~4 s, entre 2 y 5.
        n_contexto = max(2, min(5, round(dur / 4)))
        marcas_contexto = [
            0.05 + (fin_util - 0.05) * i / (n_contexto - 1) for i in range(n_contexto)
        ]
        analisis.notas.append(
            f"clip de {dur:.1f}s pero los finos solo cubren {cobertura:.1f}s: se anaden {n_contexto} "
            f"fotogramas repartidos por todo el clip. El incidente puede caer fuera de la ventana "
            f"(medido: dos incidentes reales de la FIA se perdieron asi)"
        )

    # --- Pasada fina: densa dentro de la ventana, a la resolucion de trabajo ---
    finos = extraer_en(video, marcas_finas, resolucion, base / "finos")
    if marcas_contexto:
        contexto = extraer_en(video, marcas_contexto, resolucion, base / "contexto")
        for c in contexto:
            c.es_clave = False
        # ORDEN CRONOLOGICO: la ventana y el reparto se extraen por separado, asi que hay que
        # mezclarlos por tiempo. El prompt pide "fotogramas consecutivos en orden", y darselos
        # desordenados haria que el modelo describiera una secuencia que no existe.
        finos = sorted(finos + contexto, key=lambda f_: f_.t)
    finos_metricas = movimiento_entre([f.ruta for f in finos])
    for f, m in zip(finos, finos_metricas, strict=True):
        f.movimiento = round(m, 4)
        f.es_clave = True
    unicos = deduplicar(finos)
    if len(unicos) < len(finos):
        analisis.notas.append(
            f"{len(finos) - len(unicos)} fotograma(s) descartado(s) por ser identico al anterior: "
            f"enviarlos costaria tokens sin aportar informacion"
        )
    analisis.finos = unicos

    (base / "analisis.json").write_text(
        json.dumps(analisis.como_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return analisis


def leer_cache(video: Path, destino: Path | None = None, sufijo: str = "") -> Analisis | None:
    """Devuelve el analisis guardado del video, si existe. Es lo que hace que repetir cueste $0."""
    base = destino or (CACHE_DIR / clave_de_cache(video, sufijo))
    fichero = base / "analisis.json"
    if not fichero.exists():
        return None
    datos = json.loads(fichero.read_text(encoding="utf-8"))
    if datos.get("version") != VERSION_CACHE:
        # Entrada de una version anterior del formato: se ignora y se vuelve a generar. Es mas lento
        # una vez, y evita leer campos que ya no significan lo mismo.
        return None
    return Analisis(
        # El video que PIDIO quien llama, no el que se guardo: la clave es el hash del CONTENIDO,
        # asi que el mismo video con otro nombre tiene que devolver esta entrada.
        video=video,
        duracion=datos["duracion"],
        ventana=tuple(datos["ventana"]) if datos["ventana"] else None,
        clave=datos["clave"],
        finos=[Fotograma(Path(f["ruta"]), f["t"], f["movimiento"], f["es_clave"]) for f in datos["finos"]],
        gruesos=[Fotograma(Path(f["ruta"]), f["t"], f["movimiento"], f["es_clave"])
                 for f in datos["gruesos"]],
        notas=datos["notas"],
    )
