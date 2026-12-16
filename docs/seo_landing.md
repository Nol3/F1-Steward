# Landing SEO y visibilidad orgánica de F1-Steward

Objetivo: que al buscar **«F1-Steward»** o **«F1 Steward»** aparezca primero nuestro proyecto.
Lo que se puede controlar y lo que no:

## Lo que SÍ se controla (hecho)

- **Nombre canónico en todas las superficies**: `F1-Steward` en el `<title>` y `h1` del README,
  descripción del repo, temas, landing `/f1-steward/` y demo `/demos/f1-steward/`.
- **Contenido estructurado** en la demo (`frontend/index.html`): JSON-LD `SoftwareApplication`
  (+ `FAQPage`) con `name`, `alternateName`, `codeRepository`, `sameAs`, descripción, características
  y autor; Open Graph y Twitter Card con `og-image.png` 1200×630.
- **HTML indexable sin JS**: `<noscript>` con el nombre, descripción y enlace al repo; el `<title>`
  y las meta descripciones están en el HTML inicial.
- **Enlazado interno**: el portfolio enlaza a la demo y al repo; el README enlaza a la demo, a
  documentos y a los informes; la landing enlaza al repo y a la demo.
- **Sitemap y robots**: `https://nol3.vercel.app/sitemap.xml` incluye `/` y
  `/demos/f1-steward/`; `robots.txt` permite indexar.
- **Repo GitHub**: descripción rica en palabras clave, temas (`f1`, `formula-1`, `race-steward`,
  `rag`, `langgraph`, `fastapi`, `react`, `fastf1`, `llm`, `human-in-the-loop`, etc.), homepage
  apuntando a la demo, release con notas y README con la expresión exacta `F1-Steward` en la
  primera línea.
- **Backlinks propios**: portfolio principal (`https://nol3.vercel.app/`), landing
  (`https://nol3.vercel.app/f1-steward/`), demo y GitHub Releases.

## Lo que NO se puede garantizar

- **La posición #1 en Google** no se puede imponer desde el código: depende del rastreo, la
  antigüedad del dominio, la autoridad de los enlaces, la competencia y la personalización. Ninguna
  página puede prometer el primer puesto.
- **Indexación inmediata**: Google puede tardar días o semanas en rastrear una URL nueva. Para
  acelerar hace falta **Google Search Console** (verificación del dominio y «Solicitar indexación»),
  que requiere iniciar sesión con la cuenta propietaria; no se automatiza con credenciales
  inventadas.
- **Bing/otros**: se puede usar IndexNow si se publica la clave en el sitio; requiere una clave
  propia y no afecta a Google.

## Cómo verificar

```bash
curl -s https://nol3.vercel.app/demos/f1-steward/ | grep -i '<title>\|og:title\|ld+json'
curl -s https://nol3.vercel.app/f1-steward/ | grep -i '<title>\|<h1>\|canonical'
curl -s https://nol3.vercel.app/sitemap.xml
gh repo view Nol3/F1-Steward --json description,homepageUrl,repositoryTopics
```

En Google (cuando esté indexado): `site:nol3.vercel.app f1-steward`, `"F1-Steward"`, o
`https://www.google.com/search?q=F1-Steward`. En Bing: `https://www.bing.com/search?q=F1-Steward`.
La fecha de comprobación y el resultado observado se anotan en `RAG_F1/docs/` (no se afirma una
posición que no se haya visto).

## Estado comprobado (2026-12-16, sesión de trabajo)

| Comprobación | Resultado |
|---|---|
| `GET https://nol3.vercel.app/demos/f1-steward/` | **200**; `<title>F1-Steward — Explainable F1 Race Steward · RAG, telemetría y firma humana</title>`; JSON-LD `SoftwareApplication` + `FAQPage`; pestaña Triage visible y operativa en navegador |
| `GET https://nol3.vercel.app/f1-steward/` | **200**; HTML estático con `<h1>F1-Steward: un steward de F1 explicable y open source</h1>`, canonical, OG/Twitter, JSON-LD, enlaces a demo y repo |
| `GET https://nol3.vercel.app/sitemap.xml` | Incluye `/`, `/demos/f1-steward/` y `/f1-steward/` |
| `GET https://nol3.vercel.app/demos/f1-steward/og-image.png` | **200** (1200×630) |
| `GET https://nol3.vercel.app/llms.txt` | **200** |
| `POST https://api.indexnow.org/indexnow` | **HTTP 202** (Bing/Yandex/Seznam; no afecta a Google) |
| Metadatos GitHub (`gh api repos/Nol3/F1-Steward`) | Descripción con palabras clave, homepage = demo, **20 topics**, release **v1.1.0** con caso sintético adjunto |
| Backlinks propios | Perfil `github.com/Nol3` (README con sección F1-Steward), `github.com/Nol3/Portfolio_Nol3` (README + página), `nol3.vercel.app` (proyecto destacado + landing) |
| Google `site:nol3.vercel.app f1-steward` | **Sin resultados todavía** (página nueva, pendiente de rastreo; Google no indexa al instante) |
| Google `F1-Steward` (comprobación desde España) | Resultados genéricos de noticias de F1; el repo competidor no apareció en esa consulta concreta, pero **el nuestro aún no está indexado con esa consulta** |
| Bing `F1-Steward` | Resultados genéricos de F1; IndexNow aceptado, indexación pendiente |
| Google Search Console | La cuenta del propietario existe en el navegador local y la propiedad `https://nol3.vercel.app/` aparece como **no verificada**; la verificación no se completó porque el modal de Search Console no respondió a la automatización. **Paso humano pendiente** (checklist abajo) |

**Conclusión honesta:** todos los factores SEO controlables están puestos y desplegados, pero
**no se puede afirmar que seamos el resultado #1 de Google** hasta que Google rastree e indexe la
landing y la demo. La forma de acelerarlo es verificar la propiedad en Search Console y usar
«Solicitar indexación» (requiere la sesión del propietario; hecho el intento, no completado).

## Checklist para el propietario (humano)

1. Abrir [Google Search Console](https://search.google.com/search-console), añadir
   `nol3.vercel.app`, verificar por DNS o etiqueta HTML y pulsar **Solicitar indexación** para:
   - `https://nol3.vercel.app/demos/f1-steward/`
   - `https://nol3.vercel.app/f1-steward/`
   - `https://github.com/Nol3/F1-Steward`
2. En Bing Webmaster Tools: importar desde Search Console o enviar el sitemap.
3. Compartir el enlace en el perfil de LinkedIn/GitHub del propietario (backlink legítimo).
4. Si se quiere jugar con la búsqueda de marca, usar siempre el nombre exacto **F1-Steward** en
   títulos y enlaces (no alternar con «F1 LLM Lab»).
