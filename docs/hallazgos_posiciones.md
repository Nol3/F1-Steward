# Datos de posición de FastF1: lo que se midió antes de construir el detector

Este documento recoge las mediciones del Hito 3.1 (detector de incidentes desde telemetría, sin LLM).
**Casi todos los supuestos iniciales eran falsos**, y cada uno habría producido un detector que
señalaba incidentes inexistentes.

Todo está medido con datos reales: Monza 2024, carrera, 20 pilotos, 30.637 muestras de posición por
piloto (`scripts/spike_3_1_posiciones.py`).

---

## 1. Las coordenadas están en decímetros, no en metros

| Medición | Valor |
|---|---|
| Suma de segmentos de una vuelta lanzada | 57.587 unidades |
| Longitud real de Monza | 5.793 m |
| **Escala** | **9,94 ≈ 10** |

Sin dividir por 10, **todas las distancias salen diez veces mayores**: un "contacto a 5 m" serían en
realidad 50 m, y un umbral de 25 m estaría midiendo 250 m.

---

## 2. La resolución real: 11,8 m entre muestras

| Medición | Valor |
|---|---|
| Intervalo temporal | 240 ms (mediana) |
| **Separación espacial** | **11,8 m (mediana), 26,3 m (p90)** |
| Velocidad implícita | 227 km/h (coherente → el dato es bueno) |
| Largo de un coche | 5,6 m |

**Conclusión: un contacto NO es detectable de forma fiable.** Los datos avanzan en saltos más grandes
que el propio coche. El detector puede decir "estos dos coches estaban muy próximos", nunca "hubo
contacto".

---

## 3. El 8,9 % de las muestras no tienen posición y vienen como (0,0)

2.738 de 30.637 muestras por piloto son `(0,0)`, y **FastF1 las marca como `OnTrack`**: el campo
`Status` no sirve para filtrarlas, hay que hacerlo por coordenada.

Sin filtrarlas, **todas las parejas de coches dan "contacto a 0,00 m" en el mismo instante**. Fue
literalmente el primer resultado del spike: 190 parejas "en contacto" a la vez. Y era falso.

---

## 4. El artefacto más frecuente: posiciones congeladas

Cuando al canal le falta la posición, **repite la última conocida**. Se midió un caso de:

| Medición | Valor |
|---|---|
| Duración | **1.812 s (media hora)** |
| Distancia entre los dos coches | 2,2 m de media |
| **Velocidad implícita de ambos** | **0 km/h** |

Dos coches "quietos y pegados" durante media hora no es un incidente: es un hueco de datos.

**Detalle que costó encontrarlo:** el rango total (`ptp`) de esas muestras era de **45 m**, así que un
test de "desfase constante" basado en el rango total no lo detectaba. El **rango intercuartílico era
0,00 m**: la firma estaba en la distribución, no en los extremos.

---

## 5. La distancia MÍNIMA no mide nada a esta resolución

Al cruzarse dos trayectorias, la interpolación fabrica un mínimo arbitrario. Medido: dos coches con
una separación mediana de **6,3 m** daban un mínimo de **0,06 m**. A 11,8 m entre muestras, un mínimo
de centímetros es el cruce de dos rectas, no una colisión.

**Lo que se reporta es la MEDIANA del episodio**, que sí es una medida. El mínimo se conserva en los
datos pero marcado como no fiable.

---

## 6. La trayectoria normal se deduce de los propios coches

No hace falta mapa del circuito: la mediana de la posición de los coches en cada tramo de 10 m **es**
la línea habitual. Medido en Monza:

| Medición | Valor |
|---|---|
| Tramos con línea definida | 577 (vuelta de 5.771 m) |
| Dispersión normal de los coches | **2,5 m** |
| **Umbral de "fuera de lo habitual"** | **12 m** (percentil 99) |

Y una trampa de calibración: la primera versión medía el **paso a lo largo de la propia línea** (50 m
por construcción, al comparar tramos separados 5 posiciones) y devolvía un umbral de **124 m**, tan
alto que no detectaba nada. Lo que hay que medir es cuánto se **apartan los coches** de la línea.

**Suelo del método:** la línea se muestrea cada 10 m, así que la desviación de un punto cualquiera
tiene un suelo de ~5 m (media casilla). Por eso el umbral mínimo es 12 m y no 2.

---

## 7. Resultado: qué encuentra el detector

Sobre Monza 2024 (carrera completa):

| | Cantidad |
|---|---|
| Salidas de pista (desviación > 12 m) | **99** |
| Acercamientos (mediana < 11,8 m) | **174** |
| **Artefactos descartados, con motivo** | **247** |

Los descartes se informan en vez de esconderse: cada uno lleva su razón (posiciones congeladas,
coordenadas idénticas, separación imposible de mantener).

**Y los candidatos que quedan son eso: candidatos.** Los más cercanos son dos coches a 3 m de media
durante 5–30 s. ¿Es una batalla real o un dato compartido? **Desde las posiciones no se puede saber.**
Eso es exactamente el motivo por el que existe el análisis visual: el detector **propone** y el vídeo
**confirma**.

---

## 8. Consecuencias en el diseño

| Hallazgo | Qué se hizo |
|---|---|
| Escala en decímetros | `ESCALA = 10.0`, aplicada en un solo sitio (`posiciones`) |
| Resolución de 11,8 m | Constante documentada; **ningún** mensaje afirma un contacto |
| Muestras (0,0) | Filtradas por coordenada, porque `Status` dice `OnTrack` |
| Posiciones congeladas | Descartadas por velocidad implícita < 5 km/h |
| Desfase constante | Descartado por rango intercuartílico, no por rango total |
| Mínimo no fiable | Se reporta la **mediana** del episodio |
| Umbral mal calibrado | Percentil 99 de la desviación real, calculado donde están los puntos crudos |
| Ruido de la línea normal | Se exige 12 m y medio segundo para señalar una desviación |
| Candidatos irrevisables | Se reportan solo los acercamientos de verdad cercanos (2.431 → 174) |

**La lección, otra vez la misma: medir antes de construir.** De los seis supuestos iniciales, cinco
eran falsos, y cuatro de ellos producían falsos positivos silenciosos — un detector que señala
incidentes que no existen es peor que uno que no señala nada.

---

## 9. Dos hallazgos al construir la reconstrucción (Hito 3.2)

### 9.1 El detector tardaba 148 segundos, y no era el dibujo

Medido con cronómetro por etapas:

| Etapa | Antes | Después |
|---|---|---|
| Cargar la sesión | 2,6 s | 1,9 s |
| **Construir la línea normal** | **~140 s** | **5,6 s** |
| Detección completa | **148,9 s** | **9,4 s** |
| Dibujar el PNG | 0,2 s | 0,2 s |
| Generar el GIF | 1,2 s | 1,2 s |

La causa: `linea_normal` pedía `max_vueltas * 20` vueltas — **800 llamadas a `get_telemetry()`**, que
es cara en FastF1. La media de 24 vueltas repartidas por la carrera describe la línea igual de bien.

> **16× más rápido.** Un CLI que tarda dos minutos y medio no se usa.

### 9.2 La anotación más honesta: dibujar la incertidumbre

Con el circuito completo, dos coches a 2,8 m son **dos puntos superpuestos** y la maniobra no se ve.
Se añadió zoom sobre el incidente... y entonces aparece otro problema: el dibujo sugiere una precisión
que los datos no tienen.

**Solución: dibujar la incertidumbre.** Cada coche lleva un círculo semitransparente de radio
`11,8 / 2 = 5,9 m`, que es dónde puede estar realmente. Dos coches a 2,8 m con círculos de 5,9 m
**se solapan**, y eso es exactamente lo que hay que comunicar:

> *«No es que no hubiera contacto: es que a esta resolución no se puede saber.»*

Es la anotación más útil de toda la reconstrucción, y es la única que no finge. Un punto exacto sería
mentir con un dibujo.

---

## 10. Lo que esto significa para el proyecto

| | Puede | No puede |
|---|---|---|
| **Detector (3.1)** | Encontrar candidatos, descartar artefactos con motivo | Confirmar un contacto |
| **Reconstrucción (3.2)** | Dibujar trayectorias reales y su incertidumbre | Mostrar el instante del golpe |
| **Análisis de vídeo (3.6)** | Describir la secuencia, categorizar, citar el reglamento | Sustituir al comisario |

Las tres piezas encajan en un mismo flujo: **el detector propone, la reconstrucción sitúa, el vídeo
confirma.** Ninguna afirma más de lo que sus datos permiten, y cada una lo dice en su salida.
