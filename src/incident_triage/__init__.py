"""Triaje determinista de incidentes de F1.

El objetivo es separar lo que se puede medir de lo que se opina:

* `kinematics`: mide la geometria y la velocidad alrededor del contacto.
* `predicates`: convierte esas medidas en hechos auditables, con procedencia.
* `rules`: reglas simbolicas inspiradas en el Apendice L / Reglamento Deportivo.
* `panel`: tres dictamenes (Strict, LetThemRace, Data) y consenso por mayoria.
* `similar`: vecinos por cinematica (8 dimensiones) sin embeddings.
* `triage`: orquesta todo y devuelve el bundle explicable.

Nada de esto llama a un LLM: es reproducible, barato y testeable. La capa LLM del
proyecto (Race Engineer / Virtual Steward) sigue siendo la que conversa y cita fuentes;
este paquete es el "perito" deterministico que la acompania.
"""

from __future__ import annotations

__all__ = ["__version__"]
__version__ = "1.0.0"
