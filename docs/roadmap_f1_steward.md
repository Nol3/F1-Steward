# Roadmap F1-Steward

Fecha de corte: **2026-12-17**. Fuentes: auditoría de `kolyakr/f1-steward` (`a74db43`), roadmap de
portfolio, `docs/triage_eval.md`, `docs/seo_landing.md`, QA y la auditoría delegada (ver
`Desktop\RAG_F1\docs\2026-12-16_mejora_competitiva.md`).

Estado de referencia: **545 tests**, **76,97 %** de cobertura en clon limpio (5948 sentencias, 1370
sin cubrir; 45 módulos ≥15 sentencias, media 83,9 %); `ruff` limpio; CI con jobs `test` y
`frontend`. Último run verde del repo público: **`49928164758` (2m30s)** para `3a89bb1`.

## P0 — producto y evidencia (hecho)

- [x] **Triaje determinista** (`src/incident_triage/`): cinemática en ventana de contacto,
      predicados con procedencia, reglas simbólicas con `rule_id`/referencias, panel de 3
      (Strict / LetThemRace / Data) con consenso 2/3, vecinos por coseno 8-d y `pack_hash`.
- [x] **Contrato de unidades y desconocidos**: `schema_version` y `units` explícitas en
      `kinematics`; los campos ausentes siguen siendo `null` (nunca `false`); si falta cinemática
      el veredicto es `REVIEW`.
- [x] **Adaptador FastF1 → pack** (`fastf1_pack.py` + `scripts/extraer_pack_fastf1.py`):
      X/Y de decímetros a metros, tiempo relativo al contacto, ventana y trazabilidad; probado con
      Monza 2024 VER/NOR vuelta 1 (54–64 filas, 0 warnings).
- [x] **FTS5/BM25 propio** (`fts_store.py`): filtros año/sección/tipo, cobertura mínima de tokens,
      seeds desde el triaje; `GET /regulations/search`; si no hay corpus, no se inventan citas.
- [x] **API de producto**: `POST /incidents/triage`, `GET /regulations/search`, auth/rate limit/
      request-id/errores sanitizados heredados del gateway; documentado en `docs/api_triage.md`.
- [x] **Workbench y demo**: 4 pestañas; Triage con 3 packs sintéticos + **1 pack FastF1 real**
      (Monza 2024 VER/NOR, NFA, gap 40,66 m), 4 ejemplos, descarga del resultado en JSON y
      contrato de unidades visible; demo estática desplegada y verificada en navegador.
- [x] **Benchmark sintético honesto**: `full` 8/8, `rules_only` 8/8, `telemetry_only` 5/8,
      `title_prior` 6/8 + 2 REVIEW (fuga de etiqueta); declarado sintético en todos los sitios.
- [x] **Panel como crítica, HITL obligatorio**: `human_signoff_required: true`; no se delega la
      decisión final a una mayoría de LLM.

## P1 — reproducibilidad, calidad y CI

- [x] **CI backend + frontend**: `ruff`, suite con cobertura JSON, cobertura de ramas de `graph.py`
      (`--cov-fail-under=70`), verificador de números y job `frontend` (`npm ci && npm run build`).
- [x] **CI robusta con ffmpeg**: usa el binario preinstalado del runner y pone timeout a `apt` si
      debe instalarlo (evita bloqueos de 9 min por un mirror lento).
- [x] **Cifras medidas y sincronizadas**: `docs/qa/coverage_report.md`, `docs/qa/numeros.json`,
      README, landing y Portfolio a 545 tests / 76,97 %; `verificar_numeros.py` OK.
- [x] **Tests propios del adaptador** (`tests/test_fastf1_pack.py`, 4 tests): escala decímetros→
      metros, timedelta, ventana, filas incompletas y contrato de unidades.
- [x] **QA docs al día**: `docs/qa/README.md` ya no dice «no CI» ni «28 smoke»; refleja 30 casos de
      humo, 43 defectos cerrados y el job `frontend`.
- [~] **Benchmark real etiquetado** (`P1`): añadido set real **n=4** de la sprint de Singapur 2026
      (`docs/demo/triage_packs_reales/`, `docs/qa/triage_benchmark_reales.json`) con etiquetas FIA
      y extracción FastF1; resultado **1/4** en todos los modos, documentado con sus causas
      (resolución ~11,8 m, instante del mensaje ≠ contacto, etiqueta de categoría ≠ sanción final).
      Criterio de cierre: ≥30 packs reales con etiqueta revisada por personas y agreement por categoría.
- [ ] **Corpus Apéndice L / DSG** (`P1`): no se redistribuye por derechos; si se añade en local,
      `fts_store` ya filtra por sección y `citations_note` distingue «sin coincidencias» de «sin corpus».
- [ ] **Pruebas de carga y accesibilidad a nivel de documento** (`P2`): fuera de CI; el smoke de 30
      casos y el build del frontend son la puerta actual.

## P2 — SEO, distribución y portfolio

- [x] README canónico `F1-Steward`, badges, tabla comparativa sin nombrar competidores, 4 pestañas.
- [x] Landing `/f1-steward/` con H1, canonical, JSON-LD `SoftwareApplication`, OG/Twitter 1200×630,
      sitemap, `llms.txt`, `robots.txt`; demo `/demos/f1-steward/` con meta y JSON-LD.
- [x] **Caso de estudio** en Portfolio: `/f1-steward/caso-estudio/` con `Article` + `FAQPage` +
      `BreadcrumbList`, cifras y límites, enlazado desde la landing, `sitemap.xml` (4 URLs) y
      `llms.txt`; E2E y axe en verde; Lighthouse 98/100/100/100.
- [x] Backlinks propios: README del perfil `github.com/Nol3`, README y landing de `Portfolio_Nol3`,
      proyecto destacado; descripción y 20 topics en GitHub; release `v1.1.0` con caso sintético.
- [x] IndexNow aceptado (HTTP 202) para Bing/Yandex/Seznam.
- [x] **Google Search Console — configuración**: propiedad `https://nol3.vercel.app/` verificada
      con el archivo `public/googlec341ecc98db2c4a8.html` (servido en producción, HTTP 200);
      `sitemap.xml` enviado el 2026-12-17 (3 URL descubiertas; después añadido el caso de estudio →
      sitemap con 4 URLs). Inspección de URLs: `/` **indexada**; `/f1-steward/` y
      `/demos/f1-steward/` aún no («Google no reconoce esta URL»); `/f1-steward/caso-estudio/`
      pendiente de rastreo.
- [~] **Solicitar indexación**: cupo diario agotado el 2026-12-17 al intentar `/f1-steward/` y
      `/demos/f1-steward/` («Cuota superada»). Reintentar en 24 h para esas dos y para
      `/f1-steward/caso-estudio/`; el sitemap ya las anuncia.
- [~] **Backlinks externos**: material de LinkedIn y dev.to preparado en
      `Desktop\Linkedin_MOMENTO` (post 2686 caracteres, primer comentario, tarjeta 1:1 y borrador
      dev.to con canonical); **pendiente publicar** desde las cuentas del propietario.
- [ ] **Monitorizar indexación**: `site:nol3.vercel.app f1-steward` y consultas de marca; no se puede
      prometer el puesto #1.

## Límites y decisiones

- No se copian datos privados ni 727 packs del competidor; su evaluación publicada no es reproducible
  con su clon.
- No se usa el título como pista (solo ablación) porque filtra la etiqueta.
- No se sustituye el RAG híbrido con citas verificadas por FTS5; FTS5 es una segunda ruta barata y
  auditable para el triaje.
- El vídeo/PDF firmado y el HITL siguen siendo el diferencial frente a un demo de panel LLM.
- No se garantiza el puesto #1 en Google: se controlan contenido, sitemap, JSON-LD, enlaces y
  verificación; la indexación y la autoridad las decide el buscador.

## Verificación reproducible

```bash
uv run ruff check src scripts tests
uv run pytest -q
uv run python scripts/qa/verificar_numeros.py
uv run python scripts/generar_packs_triage.py
uv run python scripts/qa/evaluar_triage.py
uv run python scripts/generar_packs_reales_triaje.py
uv run python scripts/qa/evaluar_triage.py --packs docs/demo/triage_packs_reales \
  --out docs/qa/triage_benchmark_reales.json
npm --prefix frontend ci && npm --prefix frontend run build
```
