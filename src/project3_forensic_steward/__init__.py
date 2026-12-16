"""Steward forense: analisis de video de incidentes (Proyecto 3, Fase 2).

Modulos:
  - `frames`: video -> fotogramas. Localiza el incidente sin gastar tokens (movimiento por pixeles).
  - `taxonomy`: taxonomia de incidentes y precedentes reales, sacados del corpus de decisiones FIA.
  - `vision`: observacion estructurada de la secuencia, con deteccion del fallo silencioso.
  - `case_file`: el expediente (tira de fotogramas + informe markdown + trazabilidad).

La regla que ordena todo el proyecto: **la imagen describe, el reglamento decide**. El modelo de
vision no dicta sanciones; produce una observacion y la sancion sale de los articulos y de los
precedentes reales.
"""

from .case_file import Expediente, guardar, tira_de_fotogramas
from .frames import Analisis, Fotograma, preparar
from .taxonomy import CATEGORIAS, Precedentes, etiqueta, normalizar, precedentes
from .vision import FalloVision, Observacion, Presupuesto, analizar

__all__ = [
    "Analisis",
    "CATEGORIAS",
    "Expediente",
    "FalloVision",
    "Fotograma",
    "Observacion",
    "Precedentes",
    "Presupuesto",
    "analizar",
    "etiqueta",
    "guardar",
    "normalizar",
    "preparar",
    "precedentes",
    "tira_de_fotogramas",
]
