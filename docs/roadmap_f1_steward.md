# Roadmap F1-Steward — plan activo y handoff para siguientes sesiones

Fecha de corte: **2026-12-17**. Este documento sustituye al resumen anterior como fuente de verdad
del estado y del trabajo pendiente de F1-Steward. El roadmap de aprendizaje original
(`docs/roadmap.md`) queda como registro histórico.

Repositorios:

- Local de desarrollo: `F1_steward` (rama `main`).
- Copia pública curada: **https://github.com/Nol3/F1-Steward** (MIT; rama `main`; snapshot con
  historial propio que se actualiza desde la copia local en `RAG_F1/releases/F1-Steward_public`).
- Demo pública: **https://nol3.vercel.app/demos/f1-steward/**
- Landing: **https://nol3.vercel.app/f1-steward/**
- Caso de estudio: **https://nol3.vercel.app/f1-steward/caso-estudio/** (vive en Portfolio_Nol3)
- Portfolio: **https://nol3.vercel.app/** · **https://github.com/Nol3/Portfolio_Nol3**

## 0 · Retomar en 60 segundos

1. Lee la sección **1 (Estado verificado)** y la **4 (Backlog)**.
2. En el repo local: `git status --short && git log --oneline -5`.
3. Comprueba CI público: `gh run list -R Nol3/F1-Steward --limit 3`.
4. Si vas a tocar código: `uv run ruff check src scripts tests && uv run pytest -q`.
5. Si cambias tests o cobertura: **vuelve a medir en clon limpio** y actualiza todas las cifras
   (ver sección 3). El verificador `scripts/qa/verificar_numeros.py` falla si los docs no coinciden.
6. Tras cambios: commit local → sincronizar la copia pública sin `--force` → push → esperar CI verde.
7. Artefactos, informes y copias de seguridad: carpeta `RAG_F1` (fuera de ambos repos).
   Material de la campaña LinkedIn/dev.to: carpeta `Linkedin_MOMENTO`.

## 1 · Estado verificado (2026-12-17)

| Elemento | Valor |
|---|---|
| Tests (clon limpio) | **545** · smoke **30** en ~4 s · `ruff` sin avisos |
| Cobertura (clon limpio) | **76,97 %** · 5948 sentencias, 1370 sin cubrir · 45 módulos ≥15 sentencias, media 83,9 % |
| Módulos destacados | `incident_triage/triage.py` 100 % · `fts_store.py` 95,0 % · API triage 89,4 % · `fastf1_pack.py` 77,8 % · `grafo.py` 93,2 % · `graph.py` 87,6 % |
| CI | GitHub Actions `ci.yml`: jobs `test` + `frontend` (`npm ci && npm run build`). Últimos verdes: `49936056774` (3m9s, docs roadmap) y `49928164758` (2m30s, benchmark real). |
| Commits recientes (local) | `2a110e5` docs roadmap · `ad9db09` benchmark real n=4 · `ee58635` demo 4 packs · `49f21b2` demo real + API docs + roadmap |
| Commits recientes (público) | `d695a09` docs roadmap · `3a89bb1` benchmark real n=4 · `8cfc6e1` demo 4 packs · `96c6b70` demo real |
| Frontend | React 19 + Vite + Tailwind 4, 4 pestañas (Reglamento, Race Engineer, Steward forense, Triage). Demo estática con 4 ejemplos de triaje. |
| Benchmark sintético | n=8: `full` 8/8, `rules_only` 8/8, `telemetry_only` 5/8, `title_prior` 6/8 (+2 REVIEW, fuga de etiqueta) |
| Benchmark real | n=5 (sprint Singapur 2026 + carrera Azerbaiyán 2026, FastF1 + etiquetas FIA): **2/5** en todos los modos; ver §5 |
| Evals P1.7 | Router heurístico 11/12; router LLM real 12/12; P2 guionizado 6/6; P3 n=9 detección 8/9, estricta 1/9, categoría 1/4, coches 10,4 %; coste forense ~$0,0038, 113 s frío / 0,04 s caché |
| Search Console | Propiedad `https://nol3.vercel.app/` **verificada** con archivo `googlec341ecc98db2c4a8.html`; sitemap enviado con 4 URLs; `/` **indexada**; landing, demo y caso de estudio pendientes (ver §7) |

Documentos clave del repo: `README.md`, `docs/triage_eval.md`, `docs/api_triage.md`,
`docs/roadmap_f1_steward.md` (este), `docs/roadmap_portfolio.md`, `docs/qa/coverage_report.md`,
`docs/qa/README.md`, `docs/seo_landing.md`, `docs/evals_p2_p3.md`, `docs/hallazgos_caso_sintetico.md`.

## 2 · Mapa de código: dónde tocar cada cosa

| Área | Ficheros |
|---|---|
| Triaje determinista | `src/incident_triage/{kinematics,predicates,rules,panel,similar,triage}.py` |
| Adaptador FastF1 → pack | `src/incident_triage/fastf1_pack.py` · CLI `scripts/extraer_pack_fastf1.py` |
| FTS5/BM25 | `src/project1_virtual_steward/fts_store.py` · endpoint en `src/api_gateway/regulations.py` |
| API triaje | `src/api_gateway/triage.py` · router en `src/api_gateway/gateway.py` · esquema/errores en `settings.py`, `errors.py`, `middleware.py` |
| Agente P2 y P3 | `src/project2_race_engineer/{api,graph,telemetry,...}.py` · `src/project3_forensic_steward/{grafo,incidents,...}.py` |
| Workbench | `frontend/src/{App.tsx,api.ts,demoData.ts}` · `frontend/src/components/{RegulationsPanel,RaceEngineerPanel,TriagePanel,ForensicPanel}.tsx` · estilos `frontend/src/styles.css` |
| Fixtures demo | `frontend/src/demo/*.json` · generador `scripts/generar_demo_triage.py` · packs `docs/demo/triage_packs/` · pack real `docs/demo/fastf1_2024_monza_ver_nor_lap1_t10.json` |
| Packs reales etiquetados | `docs/demo/triage_packs_reales/` · generador `scripts/generar_packs_reales_triaje.py` |
| Benchmark | `scripts/qa/evaluar_triage.py` · `docs/qa/triage_benchmark.json` (sintético) · `docs/qa/triage_benchmark_reales.json` (real) |
| Tests | `tests/test_incident_triage.py`, `test_fts_triage.py`, `test_fastf1_pack.py`, `test_api_gateway.py`, `test_evals_p2_p3.py`, `test_race_engineer.py`, `test_pipeline_forense.py`… |
| QA / números | `scripts/qa/verificar_numeros.py` · `docs/qa/numeros.json` · `scripts/qa/cobertura_por_modulo.py` · `scripts/qa/preparar_copia_publica.py` |
| CI | `.github/workflows/ci.yml` (ruff, suite con cobertura JSON, ramas `graph.py` ≥70 %, verificador de números, smoke, job `frontend` con `npm ci && npm run build`, ffmpeg preinstalado o `apt` con timeout) |

## 3 · Runbook: medir, publicar y no romper las cifras

### 3.1 Verificación local rápida

```bash
uv run ruff check src scripts tests
uv run pytest -q
uv run python scripts/qa/verificar_numeros.py
```

`verificar_numeros.py` coteja las afirmaciones de README y docs contra `docs/qa/numeros.json` y la
medición. **Cualquier cambio de tests/cobertura obliga a actualizar**:

1. README.md (badges y tablas), `docs/qa/README.md`, `docs/qa/coverage_report.md`,
   `docs/roadmap_portfolio.md`, `docs/roadmap_f1_steward.md`, `docs/triage_eval.md`,
   `docs/seo_landing.md`, `frontend/index.html` y las cifras equivalentes del Portfolio
   (`Portfolio_Nol3/src/i18n/translations.tsx`, `public/f1-steward/index.html` y home).
2. `docs/qa/numeros.json` (tests, smoke, cobertura_pct, sentencias, tareas…).
3. Medir en **clon limpio** con el procedimiento siguiente (no con el árbol local, que tiene PDFs,
   Qdrant y caché FastF1 y da cifras distintas).

### 3.2 Medición limpia y actualización de cifras

```bash
# 1) copia curada en una carpeta temporal (sin .env, PDFs FIA, caché FastF1, Qdrant)
uv run python scripts/qa/preparar_copia_publica.py \
  --destino <carpeta_temporal> --forzar
# 2) dentro de la copia limpia, con el venv local:
pytest -q --cov=src --cov-report=json:data/outputs/coverage.json
# 3) extraer totales y tabla por módulo (≥15 sentencias) del JSON;
#    guardar el JSON en RAG_F1/logs/ con nombre fecha_coverage_clean_<tests>_<pct>.json
# 4) actualizar docs + numeros.json; volver a ejecutar verificar_numeros.py en la copia limpia
```

Último snapshot de cobertura: `RAG_F1/logs/2026-12-16_coverage_clean_545_76.97.json`
(545 tests, 76,97 %, 5948 sentencias, 1370 sin cubrir, 45 módulos, media 83,9 %).

### 3.3 Regenerar demo y fixtures

```bash
uv run python scripts/generar_packs_triage.py
uv run python scripts/qa/evaluar_triage.py
uv run python scripts/generar_demo_triage.py          # frontend/src/demo/triage.json (4 ejemplos)
uv run python scripts/generar_packs_reales_triaje.py  # 4 packs reales (requiere caché FastF1)
uv run python scripts/qa/evaluar_triage.py --packs docs/demo/triage_packs_reales \
  --out docs/qa/triage_benchmark_reales.json --dataset "fia-2026-singapore-sprint-real"

# build de la demo estática para el Portfolio (desde frontend/)
VITE_DEMO_MODE=1 VITE_API_DOCS=https://github.com/Nol3/F1-Steward npm run build
# copiar dist/* a Portfolio_Nol3/public/demos/f1-steward/ y reconstruir Portfolio
```

### 3.4 Publicar en `Nol3/F1-Steward` sin `--force`

El repo local tiene otro `origin` (`Nol3/F1_steward`); la copia pública vive en
`RAG_F1/releases/F1-Steward_public` (remoto `https://github.com/Nol3/F1-Steward.git`).

```bash
# en el repo local, tras commit:
git diff <ultimo_commit_local_publicado> HEAD > <ruta_temporal>/cambio.patch
# en RAG_F1/releases/F1-Steward_public:
git apply --check <ruta_temporal>/cambio.patch && git apply <ruta_temporal>/cambio.patch
git add -A && git commit -m "<mismo mensaje>" && git push
# comprobar: gh run list -R Nol3/F1-Steward --limit 3
```

Nunca hacer `git push --force`; evitar `git add -A` en local sin revisar `git status` porque puede
haber cambios de otras tareas. Si la copia pública diverge, crear snapshot nuevo solo si el usuario
lo pide; el flujo normal es parchear y commit normal.

## 4 · Backlog priorizado (criterios de aceptación)

Estados: `[x]` hecho · `[~]` parcial/en curso · `[ ]` pendiente · `[B]` bloqueado por terceros.

### P0 — producto y evidencia (completo)

- [x] **F1-P0-01 Triaje determinista** (`src/incident_triage/`): cinemática en contacto, predicados
      con procedencia, reglas simbólicas con `rule_id`/referencias, panel de 3 con consenso 2/3,
      vecinos por coseno 8-d y `pack_hash`. Tests en `tests/test_incident_triage.py`.
- [x] **F1-P0-02 Contrato de unidades y desconocidos**: `schema_version`, `units` explícitas y
      `null` para desconocidos; si falta cinemática ⇒ `REVIEW`. Tests en `tests/test_fastf1_pack.py`
      y `tests/test_incident_triage.py`.
- [x] **F1-P0-03 Adaptador FastF1 → pack**: `fastf1_pack.py` + `scripts/extraer_pack_fastf1.py`;
      X/Y decímetros→metros (`0.1`), tiempo relativo al contacto, ventana y `meta` con
      año/GP/sesión/muestras/warnings. Verificado con Monza 2024 VER/NOR vuelta 1 (54–64 filas).
- [x] **F1-P0-04 FTS5/BM25 propio** (`fts_store.py`, `GET /regulations/search`): filtros
      año/sección/tipo, cobertura mínima 60 %, stopwords, seeds desde el triaje; si falta corpus no
      se inventan citas.
- [x] **F1-P0-05 API de producto**: `POST /incidents/triage`, `GET /regulations/search`, auth/rate
      limit/request-id/errores sanitizados; documentado en `docs/api_triage.md`.
- [x] **F1-P0-06 Workbench y demo**: 4 pestañas; 3 packs sintéticos + 1 pack FastF1 real
      (Monza 2024 VER/NOR, `NFA`, gap 40,66 m, 64 filas); descarga JSON; contrato de unidades
      visible; demo pública desplegada en Vercel.
- [x] **F1-P0-07 Benchmark sintético honesto** (`docs/qa/triage_benchmark.json`, n=8): full 8/8,
      rules_only 8/8, telemetry_only 5/8, title_prior 6/8 + 2 REVIEW; declarar siempre que es
      sintético. No usar el título como pista por defecto.
- [x] **F1-P0-08 HITL obligatorio**: `human_signoff_required: true`; panel como crítica, no como
      tribunal automático; `llm_voter` opcional que degrada a `REVIEW` si falla.

### P1 — reproducibilidad, datos y calidad

- [x] **F1-P1-01 CI backend + frontend** (`test` + `frontend`); ruff, cobertura JSON, ramas de
      `graph.py` ≥70 %, verificador de números. Último verde: `49936056774` (docs) y `49928164758`
      (features), 2m30–3m9s.
- [x] **F1-P1-02 CI robusta con ffmpeg**: usa binario preinstalado; si no, `apt` con timeout 180 s.
- [x] **F1-P1-03 Cifras sincronizadas**: 545 tests / 76,97 % / 5948 sentencias / 45 módulos · media 83,9 %
      en docs, README, landing y Portfolio; `verificar_numeros.py` OK.
- [x] **F1-P1-04 Tests del adaptador** (`tests/test_fastf1_pack.py`, 4 tests).
- [x] **F1-P1-05 QA docs al día** (`docs/qa/README.md`: 30 smoke, 43 defectos, CI real).
- [~] **F1-P1-06 Benchmark real etiquetado** — hecho n=5 en dos sesiones, falta ampliar:
      - Hecho: packs `fia-2026-singapore-sprint-s{1,3,5,6}.json` y `fia-2026-azerbaijan-race-b.json`,
        `docs/qa/triage_benchmark_reales.json`, `scripts/generar_packs_reales_triaje.py` (ampliado
        para leer `vuelta N` y cargar varias sesiones).
      - Resultado: **2/5 (40 %)** en todos los modos (S1 PENALTY y B NFA aciertan; S3 y S6 salen
        NFA por falta de señal con resolución ~11,8 m; S5 sale PENALTY y la FIA lo revisó como NFA).
        Etiqueta = categoría/disposición FIA, no sanción final. S2/S4 fuera por un solo coche y A
        por tres coches.
      - Siguiente: sumar más casos reales de dos coches con etiquetas humanas (revisar
        `data/processed/casos_evaluacion.jsonl`, `data/processed/decisions.jsonl` y sesiones en
        `data/f1_cache/`: 2024 Japón, España, Gran Bretaña, Italia, EE. UU.; 2026 Singapur,
        Azerbaiyán), guardar `label_basis` y fuente, medir agreement global y por categoría. Las
        sesiones 2024 no traen `race_control_messages` y FastF1 no pudo descargarlas en esta
        máquina (sin red para la API); las 2026 en caché solo tienen dos carreras con mensajes.
      - Criterio de cierre: **≥30 packs reales** con etiqueta revisada por personas y resultados
        separados de detección/categoría/veredicto. No maquillar el 2/5 actual.
      - Trampas conocidas: el timestamp del mensaje FIA no es el del contacto; `pos_data` puede
        venir con ceros repetidos; los coches deben ser dos; la sanción final no está en
        `casos_evaluacion.jsonl`.
- [ ] **F1-P1-07 Corpus Apéndice L / DSG** — pendiente por derechos: no redistribuir PDFs FIA.
      Si se añade corpus local, reconstruir FTS5, comprobar citas de colisión y actualizar
      `citations_note`; no incluir PDFs en la copia pública.
- [x] **F1-P1-08 Carga y accesibilidad documental** — hecho 2026-12-17:
      - carga: `scripts/qa/carga_api.py` (100 peticiones, concurrencia 8, pack real S1, sin citas:
        100/0, p50 17,86 ms, p95 26,71 ms, p99 27,90 ms, ~407,6 req/s en uvicorn local); resultado en
        `RAG_F1/logs/2026-12-17_carga_triage.json` y `docs/qa/load_test.md`;
      - accesibilidad del PDF: `scripts/qa/revisar_pdf_accesible.py`; el generador ahora pone
        `lang="es"` y `displayDocTitle=True`; auditoría en
        `RAG_F1/logs/2026-12-17_pdf_accesibilidad.json` y `docs/qa/accesibilidad_documental.md`.
      - límite honesto: no es benchmark de producción ni PDF/UA; carga fuera de CI; etiquetado PDF
        y `/Alt` por imagen siguen pendientes y declarados.
- [ ] **F1-P1-09 Re-medición cuando cambien tests**: cualquier test nuevo sube el contador; ejecutar
      §3.2 y actualizar Portfolio; no editar solo un archivo.

### P2 — SEO, distribución y adopción

- [x] **F1-P2-01 SEO técnico**: README canónico `F1-Steward`, badges, comparativa sin nombrar
      competidores; landing `/f1-steward/` (H1, canonical, OG 1200×630, `SoftwareApplication` con
      `featureList`, `FAQPage`); demo con meta y JSON-LD; `sitemap.xml`, `robots.txt`, `llms.txt`.
- [x] **F1-P2-02 Caso de estudio**: `https://nol3.vercel.app/f1-steward/caso-estudio/` en
      Portfolio_Nol3 con `Article` + `FAQPage` + `BreadcrumbList`, cifras y límites, enlazado desde
      la landing, sitemap (4 URLs), `llms.txt`, demo y README. Lighthouse 98/100/100/100.
- [x] **F1-P2-03 Backlinks propios**: README del perfil `github.com/Nol3`, README de
      Portfolio_Nol3, landing/caso de estudio, descripción/topics del repo, release `v1.1.0`.
- [x] **F1-P2-04 IndexNow** aceptado (HTTP 202) para Bing/Yandex/Seznam.
- [x] **F1-P2-05 Google Search Console — configuración**:
      - Propiedad `https://nol3.vercel.app/` verificada con archivo
        `public/googlec341ecc98db2c4a8.html` en Portfolio_Nol3 (HTTP 200, contenido exacto
        `google-site-verification: googlec341ecc98db2c4a8.html`). **No borrar ese archivo.**
      - `sitemap.xml` enviado el 2026-12-17; Google leyó 3 URLs y después se añadió la cuarta
        (`/f1-steward/caso-estudio/`); si hace falta, reenviar el sitemap una vez para refrescar.
      - Inspección de URLs: `/` **indexada**; `/f1-steward/` y `/demos/f1-steward/` aún no
        («Google no reconoce esta URL»); `/f1-steward/caso-estudio/` pendiente de rastreo.
- [~] **F1-P2-06 Solicitar indexación (humano, cuota diaria)**:
      - 2026-12-17: cupo diario agotado al intentar `/f1-steward/` y `/demos/f1-steward/`
        («Cuota superada»).
      - Siguiente sesión (pasadas 24 h): en Search Console → Inspeccionar URL, solicitar indexación
        para `https://nol3.vercel.app/f1-steward/`, `https://nol3.vercel.app/demos/f1-steward/` y
        `https://nol3.vercel.app/f1-steward/caso-estudio/`. Una por una; si vuelve la cuota, esperar.
      - No enviar el sitemap repetidamente ni tocar la verificación.
- [~] **F1-P2-07 Backlinks externos**:
      - Material preparado en `Linkedin_MOMENTO/` (no publicado): `post-principal.txt` (2686
        caracteres, hook 207), `primer-comentario.txt`, `post-linkedin.md` (ES/EN/corta/checklist),
        `01-f1-steward-card.jpg` (1200×1200), `source_demo_triage.png`, `make_card.py`,
        `2026-12-17_post_devto.md` (frontmatter con canonical al caso de estudio).
      - Siguiente: publicar LinkedIn (post sin enlaces en el cuerpo; primer comentario con
        caso de estudio, landing, demo y repo; fijarlo) y dev.to (canonical a
        `https://nol3.vercel.app/f1-steward/caso-estudio/`). Anotar URLs públicas en este roadmap
        cuando existan.
      - No inventar perfiles ni menciones; hashtags ya en el post.
- [ ] **F1-P2-08 Monitorizar indexación** (humano, 3–7 días): `site:nol3.vercel.app`,
      `F1-Steward`, `F1 Steward`; Search Console → Páginas (indexadas / rastreada no indexada) y
      Core Web Vitals. Registrar resultados y fecha en este documento.
- [ ] **F1-P2-09 No prometer #1**: el ranking depende de rastreo, autoridad y competencia. La
      landing compite con demos genéricas y con el repo `kolyakr/f1-steward`; mantener honestidad.

## 5 · Datos, evals y límites que no se deben maquillar

### 5.1 Benchmark sintético (n=8)

`docs/qa/triage_benchmark.json` · `docs/triage_eval.md` · packs `docs/demo/triage_packs/` (`syn-001`…
`syn-008`). `full` 8/8, `rules_only` 8/8, `telemetry_only` 5/8, `title_prior` 6/8 + 2 REVIEW. Es un
banco de regresión; **no** es una muestra real de la FIA. La ablación `title_prior` demuestra fuga
de etiqueta; por eso `use_title_prior=false` por defecto.

### 5.2 Benchmark real (n=5)

`docs/qa/triage_benchmark_reales.json` · packs `docs/demo/triage_packs_reales/` · script
`scripts/generar_packs_reales_triaje.py`. Fuente: sprint de Singapur 2026 (FastF1) + mensajes FIA de
`data/processed/casos_evaluacion.jsonl`.

| Caso | Coches/pilotos | Etiqueta (`truth`) | Predicción `full` | Acierto | Motivo |
|---|---|---|---|---|---|
| S1 | 11/18 PER/STR | PENALTY | PENALTY | sí | contacto claro en telemetría |
| S3 | 5/23 BOR/ALB | PENALTY | NFA | no | sin acercamiento en telemetría (9,34 m) |
| S5 | 10/27 GAS/HUL | NFA | PENALTY | no | telemetría ve gap ~0,1 m; FIA revisó NFA |
| S6 | 1/81 NOR/PIA | PENALTY | NFA | no | mínimo 2,38 m con resolución ~11,8 m |
| B | 41/30 LIN/LAW | NFA | NFA | sí | vuelta 40 Azerbaiyán; hueco mínimo 49,13 m, FIA `no further action` |

Resultado **2/5 (40 %)** en full/rules_only/telemetry_only/title_prior. Límites: n=5 de dos
sesiones; etiqueta = categoría/disposición FIA, no sanción final; `title_prior` no aporta; S2/S4
excluidos (la FIA solo nombra un coche) y A excluido (tres coches). Cualquier mejora de reglas debe
re-evaluar ambos sets y no tocar `truth` para subir el score.

### 5.3 Forense P3 y otros

- Evaluación forense n=9: detección 8/9, estricta 1/9, categoría 1/4, coches 10,4 %; el control
  negativo falla y se declara. Coste ~$0,0038/análisis, 113 s en frío, 0,04 s con caché.
- Caso sintético firmado: `docs/demo/caso_sintetico/` (clip 640×360, PDF firmado, md/json);
  clip/PDF propios permitidos en copia pública por allowlist de `preparar_copia_publica.py`.
- Corpus local: 1672 chunks; no incluye Apéndice L ni DSG; no hay PDFs FIA redistribuibles.
- Auditoría competitiva: `RAG_F1/docs/2026-12-16_mejora_competitiva.md` (fortalezas/debilidades
  del competidor, decisiones y datos; **no nombrar competidores en README/marketing**).

## 6 · Search Console / SEO: estado exacto y runbook humano

Propiedad: `https://nol3.vercel.app/` (URL prefix). Verificación: archivo HTML
`googlec341ecc98db2c4a8.html` en `Portfolio_Nol3/public/` (sirve HTTP 200 en
`https://nol3.vercel.app/googlec341ecc98db2c4a8.html`). También existe la cuenta
la cuenta propietaria y una segunda cuenta de Gmail; la propiedad puede verse desde la cuenta
propietaria; si hace falta, añadir la otra como Propietario en Configuración → Usuarios y permisos.

Sitemap: `https://nol3.vercel.app/sitemap.xml` con 4 URLs:

1. `https://nol3.vercel.app/` — **indexada**
2. `https://nol3.vercel.app/f1-steward/` — pendiente
3. `https://nol3.vercel.app/f1-steward/caso-estudio/` — pendiente (nueva)
4. `https://nol3.vercel.app/demos/f1-steward/` — pendiente

Runbook cuando se reinicie la cuota (24 h):

1. Search Console → Inspección de URLs → pegar URL → Enter.
2. Si dice «La URL no está en Google» → pulsar **Solicitar indexación** → esperar confirmación.
3. Repetir con las tres pendientes; si sale «Cuota superada», parar y reintentar al día siguiente.
4. No reenviar el sitemap más de una vez si ya aparece «Correcto»; no quitar el archivo de
   verificación.
5. Tras 3–7 días, revisar Páginas/Core Web Vitals y anotar en el roadmap y en
   `RAG_F1/docs/2026-12-16_q1_q2_q3_cierre.md` (o nuevo informe fechado).

Si en el futuro se cambia de dominio o se añade uno nuevo: crear propiedad nueva, verificar,
sitemap, canonical, `llms.txt` y IndexNow; no reutilizar el archivo de verificación de otro dominio.

## 7 · Artefactos y organización (fuera de los repos)

- `RAG_F1/docs/`: informes de P1.6–P1.9, mejora competitiva, cierres q1/q2/q3, API triage,
  roadmaps copiados, SEO, guion de vídeo, `auditoria_2026-12-16/` (axe + Lighthouse), `screenshots/`.
- `RAG_F1/fixtures/`: benchmarks JSON (sintético y real), packs reales, demo triage, evals, costes,
  telemetría, OG image, ejemplo FastF1 Monza.
- `RAG_F1/logs/`: cobertura limpia por hitos (`502/73.58`, `506/74.33`, `541/76.90`,
  `545/76.97`), logs de caso sintético, firma y CI.
- `RAG_F1/releases/F1-Steward_public/`: clon git de la copia pública sincronizado; no editar desde
  ahí sin aplicar parches desde local.
- `RAG_F1/releases/caso_sintetico_2026-12-16/` y `.zip` (adjunto de release v1.1.0).
- `RAG_F1/scripts/`: generador de fixtures y copia del script de packs reales.
- `Linkedin_MOMENTO/`: paquete de campaña; ver README propio. Todo lo relacionado con LinkedIn se
  guarda aquí por indicación del usuario.
- Las capturas y artefactos pueden contener nombres locales; **no** copiar rutas de usuario a los
  repos públicos ni a la landing.

## 8 · Riesgos, bloqueos y decisiones abiertas

- **Bloqueo humano**: cuota diaria de «Solicitar indexación» hasta 24 h; publicar LinkedIn/dev.to
  desde cuentas propias; la verificación de Google ya está hecha.
- **Datos**: no hay corpus Apéndice L/DSG redistribuible; los 727 casos del competidor no están en
  su repo y no se copian. Los sets propios son n=8 sintético + n=5 real; no presentarlos como
  precisión real.
- **Calidad**: no romper el contrato de unidades/`null`; no usar título por defecto; mantener HITL.
- **Publicación**: sincronizar la copia pública por parche normal, no `--force`; vigilar que
  `preparar_copia_publica.py` no excluya archivos nuevos legítimos (allowlist para clip/PDF
  sintéticos).
- **Cifras**: cualquier test nuevo obliga a re-medir en clon limpio y actualizar todos los docs +
  Portfolio; el verificador de números es la red de seguridad.
- **No hacer**: reescribir el grafo P2, copiar datos privados, quitar verificación de Search
  Console, añadir claves al frontend, presentar el set sintético como real.

## 9 · Próxima sesión: orden sugerido

1. Comprobar CI y `git status`; leer este roadmap.
2. (Humano) solicitar indexación de las 3 URLs pendientes si pasaron 24 h; publicar sesión de
   LinkedIn/dev.to si el usuario quiere; registrar URLs.
3. (Opcional, producto) ampliar benchmark real: añadir casos de `casos_evaluacion`/decisiones con
   dos coches y sesiones cacheadas; medir y actualizar docs y `RAG_F1`.
4. (Opcional, calidad) pruebas de carga y revisión de accesibilidad del PDF; corpus Apéndice L si
   el usuario aporta documento con derechos.
5. Revisar `Portfolio_Nol3/docs/roadmap_nol3_portfolio.md` para lo relativo a la web/SEO.
