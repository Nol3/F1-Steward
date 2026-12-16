# Guion vídeo demo — caso sintético (2–3 min)

> Clip propio, 100 % sintético (Pillow + ffmpeg), sin metraje de TV ni logos.
> Archivos: `docs/demo/caso_sintetico/` (`incidente_sintetico.mp4`, `expediente_firmado.pdf`,
> `tira.png`, `expediente_firmado.md/json`).
> Caso reproducible: `uv run python scripts/generar_caso_sintetico.py` →
> `uv run python scripts/analizar_incidente.py data/incidentes/demo_sintetico_incidente.mp4 --model deepseek-v4.1-flash --finos 4`
> → firma con `scripts/aprobar_expediente.py --clave <clave> --decision edit ...`.

## 0:00–0:20 · Gancho y problema

**Voz:** «Un comisario de Fórmula 1 tiene tres preguntas delante: ¿qué dice el reglamento?,
¿qué me dicen los datos? y ¿qué pasó exactamente en este incidente? F1 Steward responde las tres,
pero no decide por él: le deja la evidencia y le pide la firma.»

**Pantalla:** título **F1 Steward — un steward de IA que cita, calcula y firma** · tres tarjetas:
RAG de reglamentos, Race Engineer con telemetría, Steward forense.

## 0:20–0:55 · Reglamento con citas verificables

**Voz:** «Preguntamos por la sanción por exceso de velocidad en el pit lane. La respuesta cita el
artículo B1.6.3, con su documento, sección y página. Cada cita se contrasta contra las fuentes
recuperadas: si el modelo se inventa un artículo, se marca en rojo y no pasa como válido. Además,
en la rama de reglamentos el sintetizador no reescribe la respuesta ya verificada.»

**Pantalla:** pestaña Reglamento en la demo (o captura del workbench), chip verde `Art. B1.6.3`,
fuente desplegada. Señalar que existe ≠ respalda: el `support` léxico es una señal, no una NLI.

## 0:55–1:30 · Race Engineer con datos reales y HITL

**Voz:** «En telemetría el LLM nunca ve los datos crudos. Pide herramientas; pandas agrega;
el agente recibe unos pocos números y la ruta de una gráfica. Comparamos la vuelta rápida de
Verstappen y Norris en Monza 2024: Norris marca 1:21,432 frente a 1:21,745. El grafo tiene memoria
por hilo: podemos preguntar "¿y en el segundo sector?" sin repetir circuito ni pilotos. Y antes de
una orden de parada, si la confianza es baja, el grafo se detiene con `interrupt()` y espera una
decisión humana.»

**Pantalla:** pestaña Race Engineer; pregunta y respuesta; gráfica de telemetría; resaltar
`intent: telemetry`, la traza y el salto al HITL.

## 1:30–2:10 · Steward forense: el clip sintético, la propuesta y la corrección humana

**Voz:** «El steward forense recibe un clip. En este caso es un clip sintético propio, sin
metraje de televisión: dos coches que convergen y contactan en t=2,4 s. El pipeline extrae
fotogramas, pide al modelo de visión una observación por afirmación, clasifica con la taxonomía
de decisiones reales y construye un expediente con tira de fotogramas, PDF y avisos. Aquí el
modelo no ve el contacto en los fotogramas enviados y responde "No concluyente: hay indicios,
requiere revisión humana". Y ese es el comportamiento correcto: **no se lo inventa y se abstiene**.
El comisario revisa el clip completo, corrige la sanción a "Penalización de 10 segundos" y firma.
El expediente registra quién firmó, cuándo y qué cambió respecto a la propuesta automática.»

**Pantalla:** clip sintético (loop/cámara lenta), tira de fotogramas, expediente PDF con la
sección **Firma humana** visible: «Decisión: edit», «Aprobado por: Comisario Demo», «Qué cambió
respecto a la propuesta automática: sanción corregida por el humano».

## 2:10–2:35 · Arquitectura y límites (honestidad)

**Voz:** «Todo está orquestado con LangGraph y FastAPI: citas verificadas antes de responder,
datos crudos fuera del contexto del LLM, HITL real con checkpointer SQLite y presupuesto de coste
y tiempo por petición. Los límites están publicados: el set forense es pequeño, la cobertura de
coches es baja, la detección estricta es 1 de 9 y el control negativo falla. Es un triaje que se
abstiene y pide firma humana, no un oráculo.»

**Pantalla:** diagrama router → 3 ramas → synthesizer / grafo P3; tabla breve de métricas con su
`n`; URL del repo y de la demo: https://github.com/Nol3/F1-Steward ·
https://nol3.vercel.app/demos/f1-steward/

## 2:35–2:50 · Cierre

**Voz:** «Un comisario que puede corregir al sistema es la mejor prueba de que el sistema es una
herramienta y no un oráculo. Todo el código, los tests y este caso reproducible están en el repo.»

## Nota de producción

- Duración objetivo: 2:30–2:50. Formato 16:9, 1080p; sin música con copyright; subtítulos en
  castellano o inglés.
- La demo pública `https://nol3.vercel.app/demos/f1-steward/` es estática con fixtures precargados
  y lo dice en pantalla; el caso sintético es la prueba local reproducible.
- El clip `incidente_sintetico.mp4` y todos los archivos de `docs/demo/caso_sintetico/` son
  propios y redistribuibles (MIT, igual que el repo).
