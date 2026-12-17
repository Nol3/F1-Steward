# Prueba de carga de `POST /incidents/triage`

Fecha: **2026-12-17**. Script: `scripts/qa/carga_api.py`. Resultado crudo:
`RAG_F1/logs/2026-12-17_carga_triage.json`.

## Qué mide

Línea base reproducible del endpoint determinista de triaje (sin LLM, sin claves, sin Qdrant).
El script arranca un uvicorn local en un puerto libre (o usa `--url`), hace calentamiento, lanza
N peticiones con `ThreadPoolExecutor` sobre un pack real fijo y mide la latencia por petición
(cliente + servidor) más throughput y errores.

```bash
uv run python scripts/qa/carga_api.py --requests 100 --concurrency 8 --warmup 5 \
  --json-out data/outputs/carga_triage.json
# contra un servidor ya arrancado, con umbral de p95:
uv run python scripts/qa/carga_api.py --url http://127.0.0.1:8077 \
  --requests 50 --concurrency 4 --max-p95-ms 100
```

Por defecto envía `include_citations: false` para aislar la parte determinista; `--include-citations`
añade la búsqueda FTS5. El script configura `F1_RATE_LIMIT_PER_MINUTE=0`, `F1_API_KEY=""` y
`F1_RAG_WARMUP=0` en el servidor de prueba. Sale con código 1 si hay errores o si se supera
`--max-p95-ms`.

## Condiciones de la medida

| Parámetro | Valor |
|---|---|
| Pack | `docs/demo/triage_packs_reales/fia-2026-singapore-sprint-s1.json` |
| Peticiones medidas | 100 (más 5 de calentamiento) |
| Concurrencia | 8 |
| Servidor | uvicorn de un solo proceso, `127.0.0.1` |
| Cliente | mismo host, `urllib` con una conexión por petición |
| Citas | desactivadas (`include_citations=false`) |
| Fecha | 2026-12-17 |

## Resultados

| Métrica | Valor |
|---|---|
| Correctas / errores | **100 / 0** |
| Throughput | **~407,6 req/s** |
| Latencia mínima | 9,64 ms |
| Media | 19,10 ms |
| p50 | 17,86 ms |
| p90 | 25,49 ms |
| p95 | 26,71 ms |
| p99 | 27,90 ms |
| Máxima | 28,17 ms |
| Veredictos | `PENALTY` × 100 |

Los números son de un portátil de desarrollo con un único worker y varían entre ejecuciones (la pasada anterior dio ~465 req/s y p95 24,5 ms);
lo que importa es que el endpoint no tiene errores bajo 8 peticiones concurrentes y que el coste por
petición es de milisegundos, no de segundos.

## Límites honestos

- **No es un benchmark de capacidad de producción**: un solo proceso uvicorn, sin TLS, sin proxy,
  sin base de datos remota y con un pack que ya está en caché de CPU. No extrapolar a usuarios
  simultáneos reales ni publicar el throughput como SLA.
- El cliente abre una conexión TCP por petición; un cliente keep-alive podría dar latencias menores.
- Con citas activadas (`--include-citations`) se añade la búsqueda FTS5; medirlo aparte si se quiere
  comparar.
- La carga no se ejecuta en CI: es una herramienta manual de QA. Para CI se podría añadir una versión
  mínima contra `TestClient`, pero no aporta señal de red y haría la suite más lenta.
- No se probaron auth, rate limit ni errores 402/504 bajo carga; están cubiertos por tests
  funcionales, no por esta prueba.

## Cómo reintentar

1. Cerrar procesos que ocupen CPU/red para no contaminar la medida.
2. Ejecutar el comando de arriba y guardar el JSON en `RAG_F1/logs/` con fecha.
3. Comparar p50/p95/p99 y errores; si empeora, revisar cambios en `incident_triage` o en el gateway.
4. Si se quiere comparar con citas, ejecutar con `--include-citations` y anotar la diferencia.
