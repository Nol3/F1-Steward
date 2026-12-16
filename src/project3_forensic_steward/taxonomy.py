"""Taxonomia de incidentes y precedentes reales (Hito 3.6, Fase 2).

Por que existe este modulo
--------------------------
Un sistema que analiza un video de incidente tiene que **categorizar** lo que ve, y la tentacion es
pedirle al LLM que invente la lista de categorias. Eso produce etiquetas que no significan nada y
que no se pueden comparar con nada.

Aqui la taxonomia sale de las **45 decisiones reales** del corpus, no de la imaginacion: sus nombres
de fichero traen 28 variantes de texto que normalizan a **10 categorias canonicas**. El mismo
incidente aparece escrito de cuatro maneras (*"alleged"*, *"allegedly"*, con y sin numero de coche,
*"lasting"* vs *"an advantage"*), asi que la normalizacion es una tarea en si misma.

Y ademas, como cada decision trae el articulo infringido y la sancion aplicada, el modulo puede
devolver los **precedentes**: cuando el analisis de video diga "provocar una colision", aqui se
puede consultar que articulos se citaron de verdad en ese tipo de caso y que sanciones se aplicaron
realmente. Es un prior sacado de datos, no de un modelo, y por tanto es reproducible.

Todo lo de este modulo es determinista: sin LLM y sin red.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DECISIONS_PATH = RAIZ / "data" / "processed" / "decisions.jsonl"

# Categorias canonicas. Cada una lleva sus ALIAS como expresiones regulares: se comprueban en orden,
# asi que las especificas van antes que las genericas (`causing a collision in the pit lane` es una
# colision, no un exceso en el pit lane).
# NOTA sobre el vocabulario ESPANOL (medido, ver `scripts/evaluar_clasificacion.py`).
#
# La taxonomia declaraba "vocabulario en los DOS idiomas", pero al medirla sobre 45 decisiones reales
# con la entrada que el sistema recibe de verdad (una descripcion fisica en espanol) acerto **4 de 45
# (9 %)**: solo `causing_a_collision` tenia alias en espanol. El resto solo reconocia el ingles
# oficial, que es la entrada CIRCULAR (el texto que la propia FIA archivo).
#
# Los alias de abajo salen de ahi: el termino espanol del MISMO concepto que ya cubria el ingles.
# No es vocabulario inventado, es completar lo que estaba declarado y no implementado.
#
# Ojo al medir despues de tocarlo: el arreglo se dedujo DE ese conjunto, asi que el numero posterior
# esta optimista. La prueba de verdad es un caso que el arreglo no haya visto.
CATEGORIAS: dict[str, dict] = {
    "causing_a_collision": {
        "etiqueta": "Provocar una colision",
        # Vocabulario en los DOS idiomas: el modelo de vision responde en espanol y escribio
        # "golpea lateralmente", no "colision". Se evita a proposito la palabra "contacto" porque
        # aparece igual en "no hay contacto" y clasificaria lo contrario de lo que dice.
        "alias": [
            r"causing a collision", r"caused a collision", r"colisi[oó]n",
            r"golpe", r"impacto", r"choque",
            # `toc\w*` cubre tocó/tocaron/tocan: la version anterior pedia la forma singular y la
            # observacion real decia "se TOCARON las ruedas", que no casaba.
            r"toc\w*\s+(?:l[ao]s?\s+)?ruedas?", r"se tocan",
            # `contacto` SI se puede usar: `NEGACION` borra antes el tramo negado ("sin que se aprecie
            # contacto"), asi que el motivo por el que se excluia ya no aplica. Medido: la observacion
            # escribio "entran en contacto" y "hicieron contacto" y no casaba ninguna.
            r"\bcontacto\b", r"\bcontact\w*\b",
        ],
        "descripcion": "Contacto entre dos coches atribuido a uno de ellos.",
    },
    "unsafe_release": {
        "etiqueta": "Soltar el coche de forma insegura",
        "alias": [
            r"unsafe release",
            r"salida\s+insegura",
            # "se incorpora al carril", "se incorporo a la trayectoria", "sale de boxes y se
            # incorpora": la version anterior pedia `incorpora` en presente y solo carril/circuito,
            # asi que la descripcion real no casaba.
            r"se\s+incorpor\w*\s+a\s+(?:l[ao]\s+)?(?:carril|circuito|trayectoria|pista)",
            r"oblig\w*\s+a\s+esquivar", r"puesto\s+de\s+boxes",
        ],
        "descripcion": "El coche se reincorpora del pit o del garaje con peligro para otro.",
    },
    "pit_lane_speeding": {
        "etiqueta": "Exceso de velocidad en el pit lane",
        "alias": [
            r"pit\s*lane\s+speeding",
            r"exceso\s+de\s+velocidad",
            # La observacion da la velocidad y el sitio, no la infraccion: "circula por el carril de
            # boxes a 85,9 km/h". Se pide la velocidad Y el sitio, no solo el sitio: "carril de boxes"
            # a secas aparece en cualquier incidente de boxes y clasificaria de mas.
            r"(?:carril|calle|pit\s*lane)\s+de?\s*boxes?[^.]{0,40}?\d+\s*(?:,\d+)?\s*km/h",
            r"\d+\s*(?:,\d+)?\s*km/h[^.]{0,40}?(?:carril|calle|pit\s*lane)\s+de?\s*boxes?",
            # "circula por el pit lane a 63,5 km/h": el modelo mezcla el ingles del reglamento con la
            # descripcion en espanol, asi que la velocidad puede venir junto a cualquiera de los dos.
            r"pit\s*lane[^.]{0,40}?\d+\s*(?:,\d+)?\s*km/h",
        ],
        "descripcion": "Velocidad superior al limite en la calle de boxes.",
    },
    "leaving_track_gaining_advantage": {
        "etiqueta": "Salirse de la pista y ganar ventaja",
        "alias": [
            r"leaving (the )?track.*(advantage)",
            r"off track.*(advantage)",
            r"gaining (an |lasting )?advantage",
            r"leaving the track multiple times",
            r"se\s+sali\w*\s+de\s+(?:la\s+)?pista", r"salida\s+de\s+pista",
            r"sali\w*\s+de\s+(?:la\s+)?pista",
        ],
        "descripcion": "Salida de pista de la que se obtiene una ventaja deportiva.",
    },
    "ignoring_blue_flags": {
        "etiqueta": "Ignorar banderas azules",
        "alias": [
            r"ignoring blue flags", r"blue flag",
            r"banderas?\s+azul\w*", r"se[nñ]ales?\s+de\s+bandera\s+azul",
            # La descripcion FISICA de la infraccion, sin nombrar la bandera: "no se aparto". Es como
            # lo reporta el modelo cuando no ve la senal, solo el efecto.
            r"no\s+se\s+apart\w*", r"no\s+facilit\w*\s+el\s+adelantamiento",
        ],
        "descripcion": "No facilitar el adelantamiento de un coche mas rapido que dobla.",
    },
    "impeding": {
        "etiqueta": "Obstruir a otro piloto",
        "alias": [
            r"(unnecessarily )?impeding", r"impedir", r"obstruir",
            r"impidi\w*", r"obstaculiz\w*", r"entorpec\w*",
            r"se\s+interpuso", r"interpon\w*", r"dificult\w*",
        ],
        "descripcion": "Estorbar innecesariamente a otro coche, normalmente en clasificacion.",
    },
    "red_flag_compliance": {
        "etiqueta": "Incumplir la bandera roja",
        "alias": [r"red flag", r"bandera roja"],
        "descripcion": "No cumplir lo que exige la bandera roja o provocarla.",
    },
    "overtaking_under_yellow": {
        "etiqueta": "Adelantar bajo banderas amarillas",
        "alias": [
            r"overtaking under yellow", r"yellow flag",
            r"banderas?\s+amarill\w*", r"adelant\w*[^.]{0,40}?amarill\w*",
            r"amarill\w*[^.]{0,40}?adelant\w*",
        ],
        "descripcion": "Adelantamiento prohibido por banderas amarillas.",
    },
    "pu_elements": {
        "etiqueta": "Cambio de elementos de la unidad de potencia",
        "alias": [
            r"change to pu elements", r"pu element",
            r"unidad\s+de\s+potencia", r"elementos?\s+de\s+la\s+unidad",
            r"unidad\s+de\s+control",
        ],
        "descripcion": "Uso de componentes por encima del cupo permitido.",
    },
    "deleted_lap_times": {
        "etiqueta": "Tiempos de vuelta anulados",
        "alias": [
            r"deleted lap times",
            r"tiempos?\s+de\s+vuelta\s+anulad\w*", r"vuelta\s+anulada",
            # La forma VERBAL, que es como lo cuenta una descripcion: "le anularon los tiempos de
            # vuelta". Solo estaba la adjetiva ("tiempos anulados"), que es como lo titula la FIA.
            r"anul\w*[^.]{0,30}?tiempos?\s+de\s+vuelta", r"tiempos?\s+de\s+vuelta[^.]{0,30}?anul\w*",
        ],
        "descripcion": "Vueltas invalidadas, normalmente por limites de pista o banderas.",
    },
}

# NEGACION. El modelo escribe "sin que se aprecie un choque claro" y el clasificador contaba la
# palabra "choque" como una colision: la categoria salia "Provocar una colision" en un caso donde el
# propio modelo decia que NO habia contacto. Se borra el tramo negado antes de clasificar.
# Medido en una ejecucion real; sin esto, el sistema se contradice a si mismo.
# Las raices van SIN conjugar: el texto real decia "sin que se aprecie" (subjuntivo) y el patron
# solo contemplaba "aprecia", asi que no limpiaba nada. Se usan raices, no formas concretas.
_VERBO_NEG = r"(?:aprec\w*|observ\w*|detect\w*|ve[a-z]*|hay[a]?|exist\w*|hub\w*|produj\w*)"
_OBJETO = r"(?:choque|colisi[oó]n|contacto|golpe|impacto|toque)s?"
NEGACION = [
    rf"\b(?:sin|no)\s+(?:que\s+)?(?:se\s+)?{_VERBO_NEG}?\s*"
    rf"(?:un|una|el|la|ning[uú]n|ninguna)?\s*{_OBJETO}\b",
    rf"\bno\s+se\s+{_VERBO_NEG}\s+(?:ning[uú]n\s+|ninguna\s+)?{_OBJETO}\b",
    r"\bwithout\s+(?:any\s+)?(?:contact|collision|impact)\w*\b",
    r"\bno\s+(?:contact|collision|impact)\w*\b",
]


# CONSECUENCIAS de un incidente: lo que se ve DESPUES del golpe aunque el golpe no se vea. Se buscan
# en la prosa porque el modelo no siempre las pone en el campo `indicios` (medido: escribio "un coche
# rojo/blanco/azul trompea o se cruza en la pista" en el resumen y dejo `indicios` vacio, asi que el
# sistema descarto un incidente que la FIA sanciono con 10 s).
CONSECUENCIAS = {
    "trompo o giro": r"\btromp\w*|\bgirad\w*|\bspin\w*|\bderrap\w*",
    # `cruz\w*` cubre el verbo y el adjetivo: "se cruza" y "cruzado". La version anterior solo tenia
    # `cruzad\w*`, asi que "trompea O SE CRUZA en la pista" perdia la mitad de la senal.
    "cruzado en pista": r"\bcruz\w*|\batravesad\w*|\bperpendicular\w*",
    "fuera de pista": r"\bfuera de (?:la )?pista\b|\bse (?:sale|salio|fue|salen)\b|\bsalida de pista\b",
    "detenido o parado": r"\bdetenid\w*|\bparado[s]?\b|\binm[oó]vil\w*",
    "restos": r"\brestos?\b|\bfibra de carbono\b|\bescombro\w*",
    "polvo o humo": r"\bpolvo\b|\bnube de humo\b|\bhumo\b",
    "impacto o contacto": r"\bimpact\w*|\bcolisi\w*|\bgolpe\w*|\bcontacto\b|\btoque\b",
    "daño": r"\bda[nñ]ad\w*|\bda[nñ]o\w*|\baler[oó]n (?:roto|da[nñ]ado)\b",
}


# Negacion del vocabulario de CONSECUENCIAS. Hace falta un patron propio: el de NEGACION solo cubre
# las palabras de colision, asi que "no se ve polvo ni restos" seguia contando como indicio. Y el
# modelo enumera con frecuencia lo que NO ve, asi que sin esto su propia lista de ausencias se
# convertiria en prueba de que si lo ve.
_NEG_CONS = (
    r"\b(?:no|sin|ni)\s+(?:\w+\s+){0,3}"
    r"(?:polvo|restos?|da[nñ]o\w*|da[nñ]ad\w*|humo|detenid\w*|cruzad\w*|tromp\w*|girad\w*|"
    r"escombro\w*|impact\w*|colisi\w*)"
)


def consecuencias(texto: str) -> list[str]:
    """Senales de incidente presentes en el texto, aunque el modelo no las haya marcado como tales.

    Se limpian antes las negaciones: "sin restos" o "no hay daño" no son indicios. Sin eso, la propia
    lista de cosas que el modelo NO ve se convertiria en prueba de que si las ve.
    """
    limpio = quitar_negaciones(texto or "")
    limpio = re.sub(_NEG_CONS, " ", limpio, flags=re.I)
    return [nombre for nombre, patron in CONSECUENCIAS.items() if re.search(patron, limpio, re.I)]


def quitar_negaciones(texto: str) -> str:
    """Elimina los tramos donde se NIEGA un incidente, para que no cuenten como afirmacion.

    "sin que se aprecie un choque" no es un choque. Un clasificador por palabras que no lo entienda
    convierte una negacion en una acusacion, que es el error mas caro que puede cometer este sistema.
    """
    limpio = texto or ""
    for patron in NEGACION:
        limpio = re.sub(patron, " ", limpio, flags=re.IGNORECASE)
    return limpio


# Ruido que aparece en los nombres reales y no aporta categoria. Se quita antes de clasificar para
# que "alleged causing a collision with car 31 in turn 5" y "causing a collision" sean lo mismo.
RUIDO = [
    r"^\s*allegedly\s+",
    r"^\s*alleged\s+",
    r"^\s*alleging\s+",
    r"\b(car|of car|with car|to car)\s*\d+\b",
    r"\bin (race|practice|qualifying|fp\d)\s*\d*\b",
    r"\bin turn\s*\d+\b",
    r"\bof the\s+\w+\s+grand prix\b",
    r"\b(f1|f2|f3)\b",
]

# Sanciones: se normalizan a un identificador porque el texto real varia mucho.
SANCIONES: list[tuple[str, str]] = [
    (r"no further action|no penalty", "sin_sancion"),
    (r"drive\s*through", "drive_through"),
    (r"stop and go|stop-and-go", "stop_and_go"),
    (r"(\d+)\s*second.*(time )?penalt", "penalizacion_segundos"),
    (r"grid penalty|grid drop|drop of .*grid", "penalizacion_parrilla"),
    (r"reprimand", "amonestacion"),
    (r"fine|euro|€", "multa"),
    (r"disqualif", "descalificacion"),
    (r"referred to the stewards", "remitido"),
]


def _limpiar(texto: str) -> str:
    """Quita el ruido de un nombre de fichero o de un campo de la decision."""
    limpio = (texto or "").lower().replace("_", " ").replace("-", " ").replace("–", " ")
    for patron in RUIDO:
        limpio = re.sub(patron, " ", limpio)
    return re.sub(r"\s+", " ", limpio).strip()


def normalizar(texto: str) -> str | None:
    """Devuelve el identificador de categoria canonica, o None si no encaja en ninguna.

    Devolver None es importante: un sistema que clasifica TODO, aunque no sepa, es un sistema que
    se equivoca en silencio. Aqui no saber es un resultado legitimo.

    Se limpian las negaciones ANTES de buscar: "sin colision visible" no es una colision. La primera
    version solo lo hacia en `clasificar`, asi que `normalizar` seguia contando la palabra negada.
    """
    limpio = quitar_negaciones(_limpiar(texto))
    for categoria, datos in CATEGORIAS.items():
        for alias in datos["alias"]:
            if re.search(alias, limpio):
                return categoria
    return None


def etiqueta(categoria: str) -> str:
    return CATEGORIAS.get(categoria, {}).get("etiqueta", categoria)


# Las decisiones escriben los numeros en letra ("Five seconds (5) time penalty"), asi que una
# expresion que solo busque digitos pierde la mitad de las sanciones.
NUMEROS_EN_LETRA = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30,
}


def _segundos(texto: str) -> int | None:
    """Segundos de una sancion, escrita con digito o con letra."""
    m = re.search(r"(\d+)\s*second", texto)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(" + "|".join(NUMEROS_EN_LETRA) + r")\s+second", texto)
    if m:
        return NUMEROS_EN_LETRA[m.group(1)]
    return None


def normalizar_sancion(texto: str) -> str:
    """Normaliza la sancion real de una decision a un identificador comparable."""
    limpio = _limpiar(texto)
    if not limpio:
        return "sin_dato"
    # Se exige que aparezca "penalt"/"sancion" junto a "second" para no confundir la sancion con
    # una mencion de tiempo ("the gap was 3.2 seconds").
    if re.search(r"seconds?", limpio) and re.search(r"penalt|sancion|penalis", limpio):
        segundos = _segundos(limpio)
        if segundos:
            return f"{segundos}s"
    for patron, nombre in SANCIONES:
        if re.search(patron, limpio):
            if nombre == "penalizacion_segundos":
                segundos = _segundos(limpio)
                return f"{segundos}s" if segundos else nombre
            return nombre
    return "otra"


def clasificar(texto: str) -> list[tuple[str, int]]:
    """Clasifica un texto libre (por ejemplo, la observacion del modelo de vision) por palabras clave.

    Es determinista a proposito: sirve de primera pasada y de red de seguridad. Si el clasificador
    no encuentra nada, el sistema debe decir "categoria no determinada" en vez de inventarse una.
    Devuelve las categorias ordenadas por numero de coincidencias.
    """
    limpio = quitar_negaciones(_limpiar(texto))
    puntuaciones: Counter[str] = Counter()
    for categoria, datos in CATEGORIAS.items():
        for alias in datos["alias"]:
            puntuaciones[categoria] += len(re.findall(alias, limpio))
    return [(c, n) for c, n in puntuaciones.most_common() if n > 0]


@dataclass
class Precedentes:
    """Lo que el corpus dice sobre una categoria: articulos y sanciones REALES."""

    categoria: str
    n_decisiones: int = 0
    articulos: list[tuple[str, int]] = field(default_factory=list)
    sanciones: list[tuple[str, int]] = field(default_factory=list)
    ejemplos: list[dict] = field(default_factory=list)

    @property
    def sancion_mas_frecuente(self) -> str | None:
        return self.sanciones[0][0] if self.sanciones else None

    def texto(self) -> str:
        """Resumen legible, para meter en un prompt o en el expediente."""
        if not self.n_decisiones:
            return f"Sin precedentes en el corpus para {etiqueta(self.categoria)!r}."
        lineas = [
            f"Precedentes reales de {etiqueta(self.categoria)!r} ({self.n_decisiones} decisiones):",
            "  Articulos citados: " + ", ".join(f"{a} ({n})" for a, n in self.articulos[:5]),
            "  Sanciones aplicadas: " + ", ".join(f"{s} ({n})" for s, n in self.sanciones),
        ]
        return "\n".join(lineas)


# El modelo a veces responde que NO TIENE informacion ("No se proporciona informacion visual del
# incidente..."). Eso no es una clasificacion fallida: es una observacion que no existe, y contarla
# como fallo mezcla dos cosas distintas. Se detecta y se declara aparte.
# Es una heuristica de texto, asi que se dice que lo es.
SIN_OBSERVACION = (
    r"no\s+se\s+(?:proporciona|ha\s+proporcionado|aporta|cuenta\s+con)",
    r"no\s+hay\s+(?:informaci[oó]n|descripci[oó]n|video|imagen)",
    r"sin\s+(?:informaci[oó]n|descripci[oó]n)",
    r"no\s+se\s+puede\s+describir",
)


def sin_observacion(texto: str) -> bool:
    """True si el texto no describe nada: el modelo dijo que no tiene informacion."""
    return any(re.search(patron, texto or "", re.IGNORECASE) for patron in SIN_OBSERVACION)


def cargar_decisiones(ruta: Path = DECISIONS_PATH) -> list[dict]:
    if not ruta.exists():
        return []
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def categoria_de_decision(decision: dict) -> str | None:
    """Categoria de una decision: se busca en el hecho, el doc_id y el texto.

    El campo `infringement` NO sirve para esto: trae la cita legal ("Alleged breach of Appendix L,
    Chapter IV, Art 2 (d)"), no el tipo de incidente. La categoria esta en el nombre del fichero y
    en el relato del hecho.
    """
    for campo in ("fact", "doc_id"):
        categoria = normalizar(decision.get(campo) or "")
        if categoria:
            return categoria
    return normalizar(decision.get("text") or ""[:400])


def precedentes(categoria: str, decisiones: list[dict] | None = None) -> Precedentes:
    """Articulos y sanciones reales para una categoria, sacados del corpus.

    Solo cuentan las DECISIONES (no las citaciones previas, `summons`), porque una citacion no lleva
    sancion: contarla falsearia la estadistica.
    """
    decisiones = decisiones if decisiones is not None else cargar_decisiones()
    resultado = Precedentes(categoria=categoria)
    articulos: Counter[str] = Counter()
    sanciones: Counter[str] = Counter()
    for d in decisiones:
        if (d.get("doc_type") or "decision") != "decision":
            continue
        if categoria_de_decision(d) != categoria:
            continue
        resultado.n_decisiones += 1
        for articulo in _articulos(d):
            articulos[articulo] += 1
        sanciones[normalizar_sancion(d.get("decision") or "")] += 1
        if len(resultado.ejemplos) < 3:
            resultado.ejemplos.append(
                {
                    "doc_id": d.get("doc_id"),
                    "evento": d.get("event"),
                    "hecho": (d.get("fact") or "")[:160],
                    "articulo": d.get("infringement"),
                    "sancion": d.get("decision"),
                }
            )
    resultado.articulos = articulos.most_common()
    resultado.sanciones = sanciones.most_common()
    return resultado


def _articulos(decision: dict) -> list[str]:
    """Articulos citados en una decision, ya normalizados."""
    bruto = decision.get("articles_cited") or "[]"
    try:
        articulos = json.loads(bruto) if isinstance(bruto, str) else list(bruto)
    except (json.JSONDecodeError, TypeError):
        articulos = []
    return [str(a).strip() for a in articulos if str(a).strip()]


def resumen_corpus(ruta: Path = DECISIONS_PATH) -> dict:
    """Cobertura de la taxonomia sobre el corpus real: cuantas decisiones caen en cada categoria."""
    decisiones = cargar_decisiones(ruta)
    conteo: Counter[str] = Counter()
    sin_categoria: list[str] = []
    for d in decisiones:
        if (d.get("doc_type") or "decision") != "decision":
            continue
        categoria = categoria_de_decision(d)
        if categoria:
            conteo[categoria] += 1
        else:
            sin_categoria.append(d.get("doc_id") or "?")
    return {
        "decisiones": sum(1 for d in decisiones if (d.get("doc_type") or "decision") == "decision"),
        "por_categoria": conteo.most_common(),
        "sin_categoria": sin_categoria,
        "categorias_definidas": len(CATEGORIAS),
    }
