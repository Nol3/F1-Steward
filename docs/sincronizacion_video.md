# Sincronizar un vídeo de carrera con los tiempos de la telemetría

El problema: tienes la carrera grabada (2 h, 1,87 GB) y los datos de FastF1 con los tiempos de sesión.
Para cortar el clip de un incidente hay que saber en **qué segundo del vídeo** ocurre algo que los datos
sitúan en un tiempo de sesión. Sin eso, los clips salen de otro momento de la carrera.

Hasta ahora esto se hacía **a mano**: se leía el contador de vueltas en pantalla, se buscaba el momento
exacto en que cambiaba, y el desfase resultante se **escribía en el código**
(`OFFSET_VIDEO = 2890,7`). Ese número solo valía para esa grabación; cambiar de carrera obligaba a
recalibrar a ojo. Y peor: un desfase equivocado no da error, da **un clip de otro momento**.

---

## El método

El contador de vueltas de la retransmisión cambia **una vez por vuelta**. Eso es un reloj, y se puede
leer sin analizar el vídeo:

1. **Extraer solo esa franja** (200×30 px de la esquina) a 1 fps, en **una pasada** de ffmpeg.
   Extraer el fotograma entero costaría ~1,9 GB de PNG y horas; la franja son 700 recortes en 9 s.
2. **Detectar los cambios** por diferencia de píxeles: local, determinista y **gratis**.
3. **Preguntar al modelo solo unas pocas veces** para anclar qué número de vuelta es cada tramo. Leer
   dígitos no se puede hacer por píxeles, pero son ~60 lecturas de una imagen de 200×30, no 400
   lecturas del fotograma completo.
4. **Calcular el desfase por mediana**, con su incertidumbre, y **decir si sirve**.

---

## Las cuatro trampas, todas medidas

### 1. El gráfico es semitransparente

Comparando el recorte en crudo, la mediana de diferencia entre fotogramas era **25** y el cambio de
vuelta solo llegaba a **62**: un ratio de **2,5**, indistinguible del ruido. La causa: detrás del
"LAP 35/51" se ven los coches moviéndose.

Quedándose solo con los píxeles claros (>180) la mediana baja a **24** y el cambio de vuelta sube a
**1371**: ratio **57**. El cambio de vuelta pasa de invisible a inequívoco.

### 2. El umbral relativo se desploma cuando el contador está quieto

Con umbral `mediana × 8`, a 1 fps el contador está estático la mayor parte del tiempo, así que la
mediana cae a ~0 y **todo parece un cambio**: 155 "cambios" en 700 s donde solo hay 7 vueltas. Hace
falta un **suelo absoluto** además del criterio relativo.

### 3. Un cambio de vuelta es una RACHA, no un pico

El gráfico **anima** la transición, así que aparece como varias muestras altas consecutivas. Se agrupan
y se toma el inicio de la racha, que es cuando el contador empieza a cambiar.

### 4. El contador nunca baja, y las lecturas sí

Medido: las lecturas del modelo salían `23, 24, 24, 25, 24, 25, 26, 25...`. Esos retrocesos son
**errores de lectura**. El contador de una retransmisión en directo es monótono por física de la
carrera, así que un retroceso se descarta. Una regla del dominio es más fiable que intentar leer mejor.

---

## El cálculo del desfase: mediana, no mínimos cuadrados

Se probó primero un ajuste por mínimos cuadrados y **se va entero**: con 6-8 pares y un outlier daba
pendientes de 0,92 o 1,09 y residuos de 20-170 s, cuando el desfase de cada par era casi constante.

Lo robusto es otra cosa: cada par da un desfase (`inicio_de_vuelta − t_video`) y el desfase verdadero
es el mismo para todos. La **mediana** de esos desfases no se mueve por un par malo, y la **desviación
absoluta mediana (MAD)** dice cuánto se dispersan: esa es la incertidumbre real del corte.

```
pares (video, datos): 50            <- las 51 vueltas de la carrera
desfase (mediana): 2892.5s | incertidumbre (MAD): 14.5s
pendiente: NO MEDIBLE con 5660s de linea base. Se asume 1 (tiempo real) y se dice.
VEREDICTO: ACEPTABLE CON AVISO: sirve para cortar clips de mas de 29s, no para menos.
```

**Contraste con la calibración manual**: hecha a mano, leyendo fotogramas uno a uno y buscando la
transición 27→28, dio **2890,7 s**. La automática da **2892,5 s**. **1,8 s de diferencia**, partiendo de
cero y sin leer un solo fotograma a mano. Y el incidente del turno 1, que la calibración manual situaba
en t≈4582 s del vídeo, sale en **t=4581 s**.

Y la **pendiente solo se estima si hay línea base**. Con pares repartidos en 641 s, un error de 5 s en
un extremo ya inventa una pendiente del 1%: no es medible, y afirmarla sería inventarla. El programa lo
dice en vez de dar un número. Con las 2 horas completas la línea base es de 5660 s, pero la dispersión
(14,5 s) sigue por encima del umbral, así que tampoco la afirma.

---

## Veredicto explícito

Una sincronización imprecisa **no se usa**: se dice. El programa termina siempre con un veredicto, y el
cortador lo lee antes de cortar nada:

| Incertidumbre | Veredicto |
|---|---|
| ≤ 5 s | **FIABLE** |
| 5–15 s | **ACEPTABLE CON AVISO**: sirve para clips de más de 2× la incertidumbre |
| > 15 s | **NO FIABLE**: no sirve para cortar clips |

---

## La integración: el desfase deja de estar en el código

`cortar_incidentes.py` ya no lleva el desfase escrito. Lee el JSON de la sincronización y lo declara:

```
calibracion: automatica (sincronizacion_2026-09-26_12-56-24.json)
  sesion = 1.000016 * video + 2896.9 | residuo maximo 9.6s
```

Y si no hay sincronización, cae al valor medido a mano **avisando** de que solo vale para la grabación
con la que se midió. Además, la conversión divide por la pendiente: si el vídeo no fuera tiempo real
(fotogramas perdidos, grabación acelerada), ignorarla desplazaría el corte ~394 s a la altura del
incidente del turno 1, y ~670 s al final de la grabación.

---

## Límites que quedan

- **La detección por píxeles tiene falsos positivos, y son muchos.** Medido en la carrera completa:
  **397 "cambios" para 51 vueltas**, uno cada ~13 s. El recorte (200×30 px) contiene más contenido
  brillante que el texto, y el fondo semitransparente cambia solo. Se probaron tres formas de
  separarlos y **ninguna funcionó**: la fuerza no distingue (los falsos positivos son tan fuertes como
  las transiciones: mediana 1249, máximo 5970), y descartar los intervalos con más de un cambio dejó el
  análisis con **un solo par**, porque con 8 cambios por vuelta casi todos los intervalos son ambiguos.
  Se usa el cambio más fuerte del intervalo y se informa de cuántos eran ambiguos (49 de 50).
- **La precisión es de segundos, no de décimas.** El desfase mediano es bueno (±2 s frente a la
  calibración manual), pero **cada par se dispersa ±14 s**, y eso es lo que hay que suponerle a un corte
  concreto. Para clips de 30 s sobra; para medir un instante de contacto, no.
- **Lo que arreglaría esto**: aislar el texto del contador con OCR en vez de por umbral de brillo, o
  recortar solo los dígitos. Es la línea siguiente, y no se ha hecho.
- **La pendiente necesita una línea base larga** (>1500 s y dispersión < 10 s). Analizando un segmento
  no se puede medir, y el programa no la inventa.
