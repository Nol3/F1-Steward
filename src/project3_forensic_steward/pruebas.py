"""Una prueba por afirmacion: cada hecho del informe cita el fotograma que lo sustenta (Hito 3.12).

Por que existe
--------------
La cadena de texto ya hace esto con los articulos: `verify_citations` separa las citas reales de las
inventadas. **Esto es lo mismo para las imagenes.** Si el informe afirma "en t=14.90 el coche negro
aparece muy cerca", tiene que haber un fotograma en ese instante — y si no lo hay, la afirmacion se
marca como **no sustentada** en vez de darse por buena.

Por que NO se dibujan recuadros sobre cada coche
------------------------------------------------
Sería el otro camino, y se descarto a proposito. Los `coches_implicados` que devuelve el modelo son
**descripciones de texto** ("Alpine azul/rosa con dorsal 43"), no coordenadas. Pedirle coordenadas a
un modelo que **se inventa incidentes** (medido: `qwen3.8-flash` 4 de 4) produciria recuadros
fabricados: una imagen que *parece* una prueba y no lo es. Es exactamente el fallo que este proyecto
persigue — una respuesta incorrecta con la misma apariencia que una correcta.

Lo honesto es lo que se hace aqui: comprobar que cada afirmacion tiene detras un fotograma real de los
que se enviaron, y decir cuales no lo tienen. Un limite declarado vale mas que un recuadro inventado.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import pairwise

from src.project3_forensic_steward.taxonomy import consecuencias

# Instantes citados en el texto: "t=14.90", "t = 14.9", "en t=14.90-15.60", "entre 14,9 y 15,6".
# Se admiten coma y punto decimal porque el modelo escribe en espanol y alterna los dos.
_INSTANTE = re.compile(r"(?:t\s*=\s*)?(\d{1,2}[.,]\d{1,2})\s*(?:s\b)?", re.IGNORECASE)


@dataclass
class Afirmacion:
    """Un hecho del informe y el fotograma que lo sustenta (o la falta de el)."""

    texto: str
    origen: str
    instantes: list[float] = field(default_factory=list)
    fotograma: float | None = None
    sustentada: bool = False

    @property
    def veredicto(self) -> str:
        if self.sustentada:
            return "sustentada"
        if not self.instantes:
            return "sin instante citado"
        return "NO SUSTENTADA"


def instantes_citados(texto: str) -> list[float]:
    """Saca los instantes del texto. Devuelve lista vacia si no cita ninguno."""
    instantes = []
    for bruto in _INSTANTE.findall(texto or ""):
        try:
            instantes.append(float(bruto.replace(",", ".")))
        except ValueError:  # pragma: no cover - la regex ya garantiza el formato
            continue
    return instantes


# Tolerancia maxima por defecto, en segundos. Ver el porque en `verify_frame_claims`.
TOLERANCIA_MAXIMA = 0.75


def verify_frame_claims(observacion, fotogramas, tolerancia: float | None = None) -> list[Afirmacion]:
    """Comprueba cada afirmacion contra los fotogramas que se enviaron DE VERDAD al modelo.

    `tolerancia` es la distancia maxima entre el instante citado y un fotograma para considerarlo
    sustentado.

    Por defecto se usa **medio paso entre fotogramas, con un tope absoluto** (`TOLERANCIA_MAXIMA`), y
    el tope no es un detalle. Sin el, con fotogramas separados 5 s la tolerancia salia 2,5 s y una
    afirmacion sobre un instante a 2,3 s de cualquier fotograma pasaba por sustentada: el informe
    decia "respaldado por una imagen" cuando **ninguna imagen mostraba ese momento**.

    Es el mismo fallo que ya aparecio con el instante del contacto (el modelo lo situaba 0,5 s antes
    de donde estaba). La pregunta correcta no es "¿hay un fotograma cerca?", sino **"¿hay un
    fotograma que muestre ESE momento?"** — y con fotogramas dispersos, la respuesta es que no.
    """
    if not fotogramas:
        return []

    tiempos = sorted(f.t for f in fotogramas)
    if tolerancia is None:
        if len(tiempos) > 1:
            # `pairwise` y no `zip(t, t[1:], strict=True)`: las dos listas tienen longitudes
            # distintas a proposito, y `strict=True` exige que coincidan (falla siempre).
            pasos = sorted(b - a for a, b in pairwise(tiempos))
            paso = pasos[len(pasos) // 2]  # mediana, no media: un hueco grande no la desplaza
        else:
            paso = TOLERANCIA_MAXIMA
        tolerancia = min(max(0.15, paso / 2), TOLERANCIA_MAXIMA)

    afirmaciones: list[Afirmacion] = []

    # El contacto declarado, primero: es la afirmacion mas fuerte del informe.
    instante_contacto = observacion.datos.instante_contacto
    if instante_contacto is not None:
        cerca = min(tiempos, key=lambda t: abs(t - instante_contacto))
        afirmaciones.append(
            Afirmacion(
                texto=f"Contacto en t={instante_contacto:.2f}s",
                origen="contacto",
                instantes=[instante_contacto],
                fotograma=cerca,
                sustentada=abs(cerca - instante_contacto) <= tolerancia,
            )
        )

    # Solo se comprueban las afirmaciones del MODELO. `vision.py` suma a `indicios` las
    # consecuencias que `taxonomy.consecuencias` deduce de su prosa ("trompo o giro", "polvo o
    # humo"), y esas NO son afirmaciones sobre un instante: son senales detectadas en un texto.
    # Contarlas como "no sustentadas" llenaba el informe de reproches a afirmaciones que nadie hizo
    # (medido: 6 de 9 filas de la tabla eran etiquetas derivadas, no afirmaciones del modelo).
    derivadas = set(consecuencias(
        " ".join([observacion.datos.resumen, observacion.datos.maniobra,
                  *observacion.datos.indicios])
    ))
    propios = [i for i in observacion.datos.indicios if i not in derivadas]

    for origen, textos in (
        ("indicio", propios),
        ("maniobra", [observacion.datos.maniobra] if observacion.datos.maniobra else []),
    ):
        for texto in textos:
            instantes = instantes_citados(texto)
            if not instantes:
                afirmaciones.append(Afirmacion(texto=texto, origen=origen))
                continue
            # Basta con que UNO de los instantes citados tenga fotograma: el modelo suele dar un
            # rango ("entre t=14.90 y 15.60") y no hace falta exigir los dos extremos.
            sustentada = any(
                abs(min(tiempos, key=lambda t: abs(t - i)) - i) <= tolerancia for i in instantes
            )
            cerca = min(tiempos, key=lambda t: abs(t - instantes[0]))
            afirmaciones.append(
                Afirmacion(texto=texto, origen=origen, instantes=instantes,
                           fotograma=cerca, sustentada=sustentada)
            )

    return afirmaciones


def resumen_pruebas(afirmaciones: list[Afirmacion]) -> dict:
    """Cuenta cuantas afirmaciones tienen detras un fotograma. Es el numero que va al informe."""
    sustentadas = sum(1 for a in afirmaciones if a.sustentada)
    sin_instante = sum(1 for a in afirmaciones if not a.instantes)
    return {
        "total": len(afirmaciones),
        "sustentadas": sustentadas,
        "no_sustentadas": len(afirmaciones) - sustentadas,
        "sin_instante_citado": sin_instante,
    }
