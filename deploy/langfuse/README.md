# Langfuse self-hosted (Docker)

Stack oficial de Langfuse v4 para el Hito 1.4 (observabilidad dual LangSmith vs Langfuse).

## Requisitos

- **Docker Desktop arrancado** (si está parado, `docker compose` no conecta con el daemon).
- **Disco: ~5,8 GB** de imágenes (`langfuse` 1,79 GB + `langfuse-worker` 1,84 GB + `clickhouse`
  1,13 GB + `postgres` 640 MB + `minio` 243 MB + `redis` 167 MB) más lo que crezcan los volúmenes.
- **RAM: ~2,1 GB** con el stack completo, medido con `docker stats`:

  | Contenedor | RAM | CPU (reposo) |
  |---|---|---|
  | `langfuse-web` | 854 MB | 0,4 % |
  | `langfuse-worker` | 714 MB | 0,5 % |
  | `clickhouse` | 402 MB | 3,8 % |
  | `postgres` | 78 MB | 0,4 % |
  | `minio` | 63 MB | 4,4 % |
  | `redis` | 6 MB | 0,3 % |

- Puertos libres en el host: **3000** (el único que se publica), más 3030, 8123, 9000, 9090 y 9091.

## Servicios

| Servicio | Imagen | Para qué |
|---|---|---|
| `langfuse-web` | `langfuse/langfuse:4` | Interfaz web y API en **http://localhost:3000** |
| `langfuse-worker` | `langfuse/langfuse-worker:4` | Procesa la ingesta en segundo plano |
| `postgres` | `postgres:17` | Metadatos (usuarios, proyectos, prompts) |
| `clickhouse` | `clickhouse-server:25.12` | Almacén de trazas y observaciones |
| `redis` | `redis:7` | Colas de ingesta |
| `minio` | `chainguard/minio` | Almacén de objetos (eventos y media) |

## Puesta en marcha

```bash
cd F1/deploy/langfuse
docker compose up -d          # primera vez: descarga ~3 GB de imágenes
docker compose ps             # todo debe aparecer como "healthy"
```

La primera arrancada tarda **2–5 minutos**: se descargan las imágenes y Postgres/ClickHouse
ejecutan sus migraciones. Que `langfuse-web` reinicie un par de veces al principio es normal.

## Acceso

- **UI:** http://localhost:3000
- **Credenciales de administrador:** están en `.env` (`LANGFUSE_INIT_USER_EMAIL` y
  `LANGFUSE_INIT_USER_PASSWORD`). No se versionan ni se muestran por chat.
- **Claves del proyecto (para el código):** también en `.env`
  (`LANGFUSE_INIT_PROJECT_PUBLIC_KEY` / `LANGFUSE_INIT_PROJECT_SECRET_KEY`).

El stack se **auto-configura en el primer arranque**: gracias a las variables `LANGFUSE_INIT_*`
se crean la organización `f1-llm-lab`, el proyecto `f1-virtual-steward` y las claves de API sin
tener que registrarse ni crearlas a mano en la interfaz.

Esas claves van después al `.env` del proyecto:

```
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=http://localhost:3000
```

Y se comprueba con `uv run python scripts/check_keys.py`.

## Parar y borrar

```bash
docker compose stop           # para los contenedores, conserva los datos
docker compose down           # los elimina, conserva los VOLÚMENES (las trazas siguen ahí)
docker compose down -v        # elimina también los volúmenes: borra TODAS las trazas
```

Para trabajar en el proyecto hay que tenerlo levantado; si está parado, el SDK de Langfuse
fallará al enviar trazas (no rompe la aplicación, pero se pierden las observaciones).

## Diferencias con el compose oficial

Cuatro cambios, todos documentados en la cabecera del propio `docker-compose.yml`:

1. **Puertos limitados a localhost.** El original publica `3000:3000` y `9090:9000` en todas las
   interfaces, lo que deja la interfaz accesible desde cualquier equipo de la red local. Aquí se
   fijan a `127.0.0.1` porque es un servicio de desarrollo en una sola máquina.
2. **Secretos generados.** El original trae `SALT=mysalt`, `ENCRYPTION_KEY=000...` y
   `REDIS_AUTH=myredissecret` como valores por defecto, que son inservibles en cualquier uso real.
   El `.env` de este directorio los genera aleatorios.
3. **Puerto de Redis no publicado** (`6379`). Langfuse lo alcanza por la red interna. En este
   equipo publicarlo hacía fallar el arranque con `WSAEACCES / error 10013` de Windows.
4. **Puerto de Postgres no publicado** (`5432`). También es interno, y en este equipo el 5432 ya
   lo ocupa otro proyecto (`sk2-postgres`), lo que abortaba el arranque con
   `Bind for 0.0.0.0:5432 failed: port is already allocated`.

`env.example` documenta **qué** variables hacen falta, con los secretos marcados como `CAMBIAME`.
El `.env` real está en `.gitignore`.

## Cómo inspeccionar las tripas (sin puertos publicados)

```bash
docker compose exec postgres psql -U postgres
docker compose exec redis redis-cli -a <REDIS_AUTH>     # REDIS_AUTH está en .env
docker compose exec clickhouse clickhouse-client --user clickhouse --password <CLICKHOUSE_PASSWORD>
```

> ⚠️ **Langfuse v4 cambió el modelo de datos: no busques trazas en las tablas `traces` ni
> `observations`.** Siguen existiendo en ClickHouse pero están **vacías**; son del modelo antiguo.
> Los datos reales viven en **`events_full`** y **`events_core`**:
> ```sql
> SELECT name, type, trace_id, toString(start_time) FROM events_full ORDER BY start_time DESC LIMIT 10;
> ```
> Por lo mismo, los endpoints REST `GET /api/public/traces` y `/api/public/observations` devuelven
> `404 - not available on deployments running in Langfuse v4 events_only mode`. Es esperado: la
> interfaz web los lee por otra vía. Para verificar desde código, usa la API de métricas o
> consulta `events_full`.

## Problemas típicos

| Síntoma | Causa y solución |
|---|---|
| `error during connect` / `cannot connect to the Docker daemon` | Docker Desktop no está arrancado. |
| `Bind for 0.0.0.0:5432 failed: port is already allocated` | Otro proceso usa el 5432 (en este equipo, `sk2-postgres`). Ya está resuelto quitando la publicación del puerto. |
| `bind: Intento de acceso a un socket no permitido por sus permisos de acceso` (WSAEACCES) | Colisión con el rango de puertos dinámico de Windows. Ya resuelto quitando la publicación del 6379; si vuelve con otro puerto, publica solo lo imprescindible. |
| `port is already allocated` | Otro proceso usa el 3000 (u otro puerto). `netstat -ano \| findstr :3000` y ciérralo. |
| `langfuse-web` reinicia en bucle los primeros minutos | Normal: espera a las migraciones. Mira `docker compose logs -f langfuse-web`. |
| La UI carga pero no hay trazas | Revisa que `LANGFUSE_HOST` apunte a `http://localhost:3000` (sin barra final). |
| Las tablas `traces` y `observations` están vacías en ClickHouse | Es lo esperado en Langfuse v4: los datos viven en `events_full` (ver arriba). |
| Se pierden las trazas al reiniciar el PC | El stack está parado. `docker compose up -d` para volver a levantarlo. |
