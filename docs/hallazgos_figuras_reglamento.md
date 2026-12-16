# Las figuras del reglamento: por qué NO se describen con un modelo

> **Qué resuelve este documento:** el hito D-5 proponía *"describir cada figura con el modelo de visión
> e indexar la descripción como texto"*. Se probó, y **la lectura del modelo no es verificable**. Aquí
> está la medición, y la vía que sí funciona — que resulta ser más simple y no necesita ningún modelo.
>
> Medido el 2026-10-12 · Reproducible con `uv run python scripts/extraer_figuras_reglamento.py`

---

## El titular

> **Las 13 figuras existen** (el número del roadmap era correcto). **Los planos sí son normativos** —
> el reglamento **define sus términos apuntando a ellos**. Pero **la descripción por modelo de visión
> no se puede verificar**, y la alternativa verificable es **indexar el texto que cita cada dibujo,
> con la ruta de la imagen al lado**.

---

## 1. El número era correcto (y la extracción anterior estaba a medias)

| | |
|---|---|
| Imágenes embebidas en los 4 PDFs | **2.821** |
| De ellas, repetidas (misma huella) | **2.808** |
| Huellas distintas | 35 |
| Superan 300×200 px | **13** |
| Y son distintas entre sí | **13** |

**Las 13 coinciden exactamente con lo que afirmaba el roadmap**, todas en la sección C (técnica). El
resto son adornos de página repetidos: 2.808 de 2.821 imágenes son la misma decoración una y otra vez.

**Pero la extracción anterior había guardado 5.** No había script que la reprodujera: era una prueba
puntual que quedó a medias. Ahora hay `scripts/extraer_figuras_reglamento.py`, y el número se
**regenera** en vez de citarse.

---

## 2. Los planos SÍ son normativos

El roadmap decía *"13 figuras con contenido normativo de verdad"*. Es cierto, y de una forma más
fuerte de lo que el roadmap sugería: **el reglamento define sus términos señalando el dibujo**.

> *"**Journal Bearing Diameter**": (Appendix C3, **Drawing 7**) The maximum diameter of the bearing
> journal across its entire width excluding fillet radii.*
>
> *"**Deck Height**": (Appendix C3, **Drawing 6**) The distance on each bank between the crank axis and
> the Top Deck.*

Así que el dibujo no es una ilustración de apoyo: **es la referencia que fija la definición**. Quien no
puede verlo, no tiene la definición completa.

**10 de los 13 dibujos están citados por el texto** (Drawings 1–10), con sus artículos.

---

## 3. Por qué NO se describen con un modelo de visión

Se probó. El modelo leyó el dibujo de la página 223 — el único con pie de artículo — y devolvió:

> *"Bearing Dimension Definitions (**Articles 5.6.6 and 5.6.7**)"*

**Esos artículos no existen.** El pie de página del propio PDF dice `(Articles C5.4.6, C5.4.7)`, y
`5.6.6` solo aparece en el reglamento como parte de `C15.6.6` (otro artículo, sobre gomas y juntas).
El artículo que de verdad corresponde, C5.4.6, es el de los cojinetes de bancada del cigüeñal — que es
justo lo que el dibujo muestra.

**Y aquí está el problema, que no es el error en sí:**

- Puede ser que **el modelo leyera mal** (ya se midió que leyó "61" donde ponía "51").
- Puede ser que **el plano lleve una referencia obsoleta** de una edición anterior.

**No se puede distinguir sin ver la imagen.** Y eso es exactamente lo que descalifica el método: una
lectura que **no se puede comprobar** no sirve para indexar. El proyecto entero está construido sobre
no meter en el corpus nada que no se pueda verificar — sería incoherente hacerlo aquí.

**Un detalle que agrava el riesgo:** el dibujo **no tiene cotas numéricas**. El modelo lo dijo bien
(*"No hay ninguna cota numérica escrita en el dibujo. Las únicas anotaciones presentes son textos
descriptivos"*) y lo confirmó el texto: los números (44,95 mm, 18,95 mm…) están en el **artículo**, no
en el plano. Así que la descripción de un plano solo aportaría rótulos — y los rótulos son justo lo
que el modelo puede transcribir mal.

> **Nota de método.** Mi primera comprobación buscaba *cotas numéricas* y reportó dos "inventadas"
> (5.6 y 8.7). Eran **números de artículo** (`5.6.6`, `C15.8.7`) que mi propia expresión regular
> confundió con medidas. **La medición estaba mal, no el modelo.** Se corrigió antes de sacar
> conclusiones: es el mismo error que BUG-035, esta vez cazado a tiempo.

---

## 3-bis. Cómo se sabe QUÉ fichero es cada dibujo

Para adjuntar la imagen a su definición hay que saber qué fichero es el "Drawing 7". **No se deduce
del PDF**: no tiene marcadores (0 entradas de índice) y las páginas del apéndice no garantizan el orden
de las figuras dentro de la página.

**La hipótesis, escrita antes de leer nada:** el apéndice ocupa las páginas 220–224 y tiene 10 figuras;
el texto cita Drawings 1–10; luego **cada página contiene su par**.

**La comprobación:** se le pidió al modelo que **transcribiera el rótulo** de cada plano —que incluye
"Drawing N"— y se contrastó con la predicción.

| Página | Predicho | Leído | |
|---|---|---|---|
| 220 | {1, 2} | {1, 2} | ✅ |
| 221 | {3, 4} | {3, 4} | ✅ |
| 222 | {5, 6} | {5, 6} | ✅ |
| 223 | {7, 8} | {7, 8} | ✅ |
| 224 | {9, 10} | {9, 10} | ✅ |

**5 de 5 páginas y 10 de 10 dibujos identificados.** Y son **dos confirmaciones independientes**: la
predicción por página (hecha antes) y el rótulo leído del propio plano.

**Por qué este uso del modelo SÍ vale y el otro no.** En el caso que se descartó (§3) se le pedía
**describir** el plano: sin nada contra lo que comparar, una lectura inventada es indistinguible de una
correcta. Aquí hay **una predicción hecha de antemano**: el modelo no establece el mapa, solo puede
**confirmarlo o refutarlo**, y si se equivoca se nota.

> **Un fallo propio en esta comprobación, y cómo se detectó.** La primera versión del script emparejaba
> las figuras por posición (`sorted()`), pero el nombre de fichero lleva un hash, así que ese orden es
> **arbitrario**. Dio 4 "no coinciden" y concluyó que la hipótesis caía. Al mirar los **conjuntos**,
> los 5 cuadraban: lo que estaba mal era mi emparejamiento, no la hipótesis. Corregido comparando
> conjuntos. **Un falso negativo habría descartado un mapa que sí funciona.**

Artefacto: `data/outputs/pdf_images/mapa_dibujo_fichero.json`.

---

## 4. Lo que sí funciona (y no necesita ningún modelo)

**El texto del reglamento ya describe cada dibujo.** Se extrae de forma literal y verificable: para
cada dibujo, los párrafos que lo citan.

| Drawing | Qué define el reglamento citándolo |
|---|---|
| 6 | *"Deck Height"*, *"Top Deck"* |
| 7 | *"Journal Bearing Diameter"*, *"Journal Bearing Width"* |
| 4 | Las restricciones dimensionales del turbo |
| 8 | Las tres zonas donde se permite fabricación aditiva |
| 9 | El resumen de masas |
| 10 | La posición de las luces y los transpondedores |
| 1, 2, 3, 5 | Volúmenes, cámaras, planos de cilindro |

Artefacto: `data/outputs/pdf_images/mapa_dibujo_articulo.json`.

**La ventaja no es que sea más barato: es que se puede comprobar.** Cada fragmento es texto literal
del reglamento. Si alguien duda, abre el PDF en esa página y lo lee.

**Y responde la pregunta del hito.** El roadmap quería poder contestar *"¿qué muestra el dibujo que
define X?"*. Con esto: se busca `X`, el índice devuelve **la definición literal del reglamento más la
ruta del plano** — y el usuario ve la definición y la imagen, sin que ningún modelo haya descrito
nada por el medio.

**La arquitectura no cambia**, que era otro requisito del hito: se indexa texto y se devuelve además
una ruta de imagen. Es el mismo patrón que ya usa el proyecto con los PNG de telemetría.

---

## 5. Lo que queda por hacer de este hito

1. **Indexar el mapa** en el mismo vector store, con la ruta de la imagen en el metadato. Es el paso
   que falta; el artefacto ya está.
2. **Decidir qué hacer con los 3 dibujos que el texto no cita.** De 13 figuras, 10 tienen referencia.
   Las otras 3 no se pueden vincular a ningún artículo, así que **no se pueden verificar** — y por el
   criterio de este documento, **no se indexan**. Se declara cuáles son.
3. **Probar la recuperación**: preguntar por "deck height" o "journal bearing diameter" y comprobar que
   devuelve la definición y el plano correcto. Sin eso, el punto 1 no está verificado.

**Una precision sobre el punto 1, que cambia lo que aporta.** El texto que cita los planos **ya estaba
en el corpus** (medido: *"Journal Bearing Diameter"* aparece en 1 chunk, con su *"(Appendix C3,
Drawing 7)"*). Asi que **volver a indexar ese texto no aportaria nada de recuperacion**. Lo que falta
es **la imagen**, y por eso la integracion no crea chunks nuevos: **adjunta la ruta del plano a los
chunks que ya lo citan**. Menos piezas y sin duplicar texto.

---

## Lo que este documento demuestra

1. **La premisa se verificó antes de construir.** El "13" era correcto; la extracción que lo respaldaba
   estaba a medias. Se rehízo el número antes de usarlo.
2. **Se probó el método propuesto y se descartó con evidencia**, no por opinión. La lectura del modelo
   es incompatible con el propio texto del reglamento, y no se puede saber cuál de los dos se equivoca.
3. **La alternativa es más simple y más fuerte**: en vez de pedirle a un modelo que describa un plano,
   se indexa **lo que el reglamento dice del plano**. Menos piezas, y ninguna que pueda inventar.
4. **Un error de medición propio, cazado y corregido** antes de sacar conclusiones: mi expresión
   regular confundía números de artículo con cotas.
