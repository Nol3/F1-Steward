# Aprobación humana del expediente (Hito 3.14)

## 1. El problema: "apoyo humano" era texto, no mecanismo

El expediente del Steward visual (Hito 3.7) cerraba con una sección "Firma humana" que
decía *"Pendiente de revisión... no tiene validez sin la aprobación de un comisario"*. Esa
frase era **el argumento más fuerte del proyecto** — *"no sustituye a los comisarios"* —
pero sin mecanismo detrás era un adjetivo: no había nada que aprobara.

Este hito convierte esa afirmación en un mecanismo real, **reutilizando el HITL del
Proyecto 2** que ya estaba construido y verificado (`interrupt()` + `Command(resume=...)`
+ checkpointer SQLite por `thread_id`). No se reinventó: se importó el patrón que se sabía
que funciona.

## 2. Qué se construyó

- `src/project3_forensic_steward/aprobacion.py` — un grafo de estado con un único nodo de
  `revision` que hace `interrupt()` con la propuesta (categoría, sanción, artículos,
  opciones `approve`/`edit`/`reject`) y, al reanudar con `Command(resume=...)`, firma el
  expediente. El "qué cambió" se computa **después** del interrupt, así que solo se ejecuta
  una vez por firma (regla de idempotencia del HITL: el código previo al interrupt se
  re-ejecuta en cada resume).
- `scripts/aprobar_expediente.py` — CLI: `--revisar` muestra la propuesta pendiente sin
  firmar; `--decision approve|edit|reject --firmado-por X [--sancion ...]` firma y **regenera
  la sección de firma del markdown** ya generado.
- `case_file.render_firma(dict)` — extraída la renderización de la sección de firma para que
  opere sobre el dict del expediente (no sobre la dataclass), de modo que el script firme un
  expediente **ya guardado** sin reconstruir Analisis/Observacion/Precedentes.

**El expediente firmado registra quién, cuándo y qué cambió** respecto a la propuesta
automática:

```json
"decision_humana": "edit",
"aprobado_por": "J. Ruiz",
"sancion_corregida": "No procede sancion (incidente de carrera)",
"comentario_comisario": "sin otra camara no se puede afirmar contacto",
"que_cambio": ["sancion corregida por el humano"],
"firmado_en": "2026-10-10T19:00:00+00:00"
```

## 3. Por qué vale la pena (y por qué es honesto)

Un humano que **corrige** al sistema es la mejor prueba de que el sistema es una
herramienta y no un oráculo. No se registra solo el "voto" (approve/reject): se registra el
**delta** — qué cambió la propuesta automática. Eso es lo que distingue este proyecto de
"un LLM que opina sobre F1" y es lo que un post técnico puede enseñar sin prometer de más.

## 4. Coste y límites

- **$0 de tokens.** Decidir si se aprueba un expediente es criterio de una persona, no una
  tarea de lenguaje: el grafo no llama a ningún LLM. `interrupt()` solo pausa y
  `Command(resume)` entrega la decisión. Por eso este hito **no está sujeto a los límites de
  crédito** que afectan a las partes que sí usan LLM (visión, RAG).
- El mecanismo queda probado sobre un **expediente real pendiente** (Colapinto, clave
  `5757472dfbe9448a`): `--revisar` mostró la propuesta y un `--decision edit` la firmó y
  cambió la sección del markdown.
- **Límite honesto**: la firma es un mecanismo; la *decisión* de fondo (¿de verdad no
  procede sanción?) sigue siendo del comisario, como debe ser. El sistema propone, el humano
  dispone y queda trazado qué dispuso.