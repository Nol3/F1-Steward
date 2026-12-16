# AGENTS.md — F1 LLM Lab

IA aplicada a la Fórmula 1, en tres componentes: `src/project1_virtual_steward` (RAG sobre reglamentos
FIA), `src/project2_race_engineer` (agente de telemetría con LangGraph) y
`src/project3_forensic_steward` (steward forense: clip → expediente firmado).

**La fuente de verdad de lo que queda es [`docs/roadmap.md`](docs/roadmap.md), sección
«🎯 TRABAJO PENDIENTE».** Leerla antes de proponer trabajo: tiene el estado medido, las tareas abiertas
ordenadas por retorno y lo que está bloqueado en una persona. Si algo de este fichero contradice el
roadmap, manda el roadmap.

## Cómo se trabaja aquí (contrato)

1. **Un objetivo por tanda.** El objetivo vigente lo fija el usuario con `/goal`. Si no hay ninguno, el
   objetivo por defecto es: *cerrar tareas abiertas del roadmap que no estén bloqueadas, en el orden
   que lista*, sin tocar lo que esté marcado 🔒.
2. **Nada se declara «hecho» sin evidencia ejecutada**: el comando, su salida real y el número medido.
   «Debería funcionar» no es un resultado.
3. **Los números de la documentación se comprueban, no se escriben a mano.** Si cambia la suite o la
   cobertura, se re-ejecuta el verificador y se actualizan todos los ficheros que citan esa cifra.
4. **Un fallo se mide antes de arreglarse.** Si el sistema puntúa mal, primero se lee la salida en bruto
   del modelo y se decide si el fallo es del producto o del instrumento. El BUG-035 nació justo de
   confundir los dos.
5. **No se finge nada**: ni tiempo real, ni acierto, ni datos que no existan. Los huecos se declaran
   («Los huecos declarados», en el roadmap), no se tapan.

## Puertas de calidad (tiempos medidos en esta máquina)

| Qué | Comando | Tiempo |
|---|---|---|
| Lint — el proyecto se mantiene en 0 avisos | `uv run ruff check src scripts tests` | ~0,5 s |
| Smoke — la puerta antes de una release | `uv run pytest tests/test_smoke.py -q` | ~8 s |
| Suite completa | `uv run pytest --cov=src --cov-report=json:data/outputs/coverage.json` | ~2 min |
| Los números de la doc cuadran con lo medido | `uv run python scripts/qa/verificar_numeros.py` | ~14 s |

Las dos primeras son baratas y pueden correr en cada turno. Las dos últimas son la prueba de cierre:
la cobertura escribe `data/outputs/coverage.json` **antes** de lanzar el verificador, o este se queda
sin medida con la que comparar.

## Cuándo parar y preguntar (no decidir por cuenta propia)

- **Material publicable** (P-1): qué metraje se puede publicar. Hay tres vías con costes distintos y la
  elección es del usuario.
- **El vídeo de demo** (P-2): lo graba una persona.
- **Remoto y badge de CI** (P-3): sin remoto no hay badge que enseñar.
- **Ground truth de un clip nuevo**: hacen falta año, Gran Premio y vuelta aproximada. Sin esos datos el
  caso solo sirve para enseñar, no para medir.
- **Credenciales, coste y forma del material de entrevista**: claves de API, cambiar de proveedor de
  modelo, o reestructurar `docs/qa/` (su forma está acordada y es lo que se enseña en la entrevista).

Fuera de esa lista no hay que pedir permiso: descargar, instalar, medir, escribir tests, arreglar lo que
falle y documentarlo es trabajo de la sesión.
