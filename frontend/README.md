# Workbench web — F1 Steward

Esqueleto de la SPA del portfolio: React + TypeScript + Vite + Tailwind v4, con tres pestañas que
consumen el gateway FastAPI (`src/project2_race_engineer/api.py`).

| Pestaña | Endpoints que usa |
|---|---|
| Reglamento | `POST /regulations/ask` |
| Race Engineer | `POST /chat`, `POST /approve`, `GET /plots/{id}` |
| Steward forense | `GET /incidents/cases`, `GET /incidents/{id}`, `GET /incidents/{id}/pdf`, `GET /incidents/{id}/strip`, `POST /incidents/{id}/sign` |

## Arrancar en local

```bash
# terminal 1 — API (desde la raíz del repo)
uv run python -m uvicorn src.project2_race_engineer.api:app --port 8077

# terminal 2 — SPA
cd frontend
cp .env.example .env.local   # ajusta VITE_API_URL si hace falta
npm install
npm run dev                  # http://localhost:5173
```

La API acepta CORS desde `http://localhost:5173` por defecto (`F1_CORS_ORIGINS` la cambia).

## Variables

- `VITE_API_URL`: URL del gateway (por defecto `http://127.0.0.1:8077`).
- `VITE_API_KEY`: solo para desarrollo si arrancas el backend con `F1_API_KEY`. **No** metas una
  clave en el bundle de una demo pública: en producción la SPA debe hablar con un proxy/BFF del
  servidor que añada la cabecera `X-API-Key`.

## Demo pública

La demo pública está desplegada en el portfolio (Vercel):
**https://nol3.vercel.app/demos/f1-steward/** (build con `VITE_DEMO_MODE=1`): el bundle incluye
fixtures precargados (una consulta real de reglamento, una comparativa real de telemetría y un
expediente sintético con su tira) y un aviso visible en la UI. No se publican claves ni el backend;
para preguntas nuevas o HITL real hay que ejecutar la API en local.

```bash
VITE_DEMO_MODE=1 VITE_API_DOCS=https://github.com/Nol3/F1-Steward npm run build
```

## Build

```bash
npm run build
```

Genera `dist/`. Para actualizar la demo pública se copia `dist/` a
`public/demos/f1-steward/` del repo del portfolio (Vercel lo despliega en cada push a `main`).
