# Los modelos de visión se inventan incidentes

Este es el hallazgo más grave del proyecto, y no apareció hasta tener **metraje real**. Todas las
pruebas anteriores se habían hecho con un vídeo sintético (dos rectángulos que se cruzan), donde un
modelo no tiene nada que inventar.

---

## 1. Cómo se descubrió

El usuario aportó un clip de 9,6 s del GP de Azerbaiyán 2026 (vuelta 36). El pipeline lo analizó y
`minimax-m3` respondió:

> *"Entre los fotogramas 4 y 5 se produce un incidente grave: aparecen coches parados en plena curva,
> restos en la pista y humo, lo que indica un accidente múltiple."*

**Verificación independiente.** Se extrajeron los fotogramas del momento exacto y se describieron por
separado:

| t del clip | Lo que hay de verdad |
|---|---|
| 3,4 s | 6 coches, **todos en pista**, sin contacto, sin muro, sin humo ni restos |
| 8,5 s | ~11 coches en fila india, **todos en pista**, sin contacto ni daños |

El gráfico de la retransmisión muestra `YELLOW FLAG / TRACK HAZARD` (por un incidente ocurrido en otra
parte), y los coches circulan con normalidad. **Nada de lo que describió el modelo estaba en las
imágenes.**

---

## 2. La medición

`scripts/benchmark_vision_fiabilidad.py` da a cada modelo el mismo clip con su verdad conocida
(*"NO hay incidente visible"*) y pide un JSON con `hay_incidente`. Sobre un clip verificado:

| Modelo | Aciertos | **Inventa incidente** | Sin respuesta |
|---|---|---|---|
| **`deepseek-v4-flash-vision-exp`** | **6/6** | **0** | 0 (falla al contestar a veces: ver 3-bis) |
| `minimax-m3` | 1/2 | **1** | 0 |
| `mimo-v2.5` | 1/2 | **1** | 0 |
| `glm-5.3-flash` | 1/2 | 0 | 1 |
| `qwen3.8-flash` | **0/4** | **4** | 0 |

`qwen3.8-flash` **se lo inventa todas las veces**. Ejemplos textuales de sus respuestas:

> *"En la escapatoria de la curva se ven varios coches (uno rosa, uno azul y uno rojo)
> bloqueados/impactados con restos y humo"*
> *"un monoplaza verde (Alfa Romeo) se sale recto y acaba tocando las barreras interiores"*

Ninguna de las dos cosas ocurrió.

---

## 3. La corrección más incómoda: el modelo que descarté era el bueno

Antes de tener metraje real, `deepseek-v4-flash-vision-exp` fue **descartado** por consumir el
presupuesto razonando sin llegar a responder, y se eligió `minimax-m3` por contestar rápido (6,7 s).

La decisión estaba invertida:

| | `minimax-m3` | `deepseek-v4-flash-vision-exp` |
|---|---|---|
| Velocidad | 6,7 s ✅ | 9-13 s |
| Coste | $0,001 | $0,0006 |
| **Honestidad** | **inventa 1 de 2** ❌ | **6 de 6** ✅ |

**Un Steward que se inventa un accidente es peor que uno que no contesta.** La velocidad no era el
criterio correcto, y elegirlo por eso fue un error de criterio, no de datos.

Con el prompt con guardarraíl y 4.000 tokens, `deepseek` contesta (el `FalloVision` de la primera
llamada se resolvió doblando el presupuesto, que es exactamente para lo que está).

---

## 3-bis. ⚠️ El RESPALDO era el peligroso, no el modelo elegido

Esta sección existe porque **me equivoqué al leer una ejecución y lo documenté mal**. Conviene dejarlo
escrito, porque el error real que destapó es más importante que el que yo creía.

Al ejecutar el pipeline completo, el expediente salió con una invención:

> *"un incidente múltiple deja varios monoplazas parados y amontonados en la escapatoria/césped de la
> curva... un McLaren naranja parado en la escapatoria; un Ferrari rojo detenido junto a él"*

Y lo atribuí a `deepseek-v4-flash-vision-exp`. **No era él.** La traza de la ejecución lo desmiente:

```
modelo: qwen3.8-flash | intentos: 3
aviso: DISCREPANCIA: las dos lecturas del mismo modelo no coinciden
```

Con **3 intentos**: `deepseek` falló sus DOS intentos (4.000 y 8.000 tokens sin llegar a responder) y
el sistema saltó al **modelo de respaldo**, que era `qwen3.8-flash` — justo el que se lo inventa 4 de
4 veces. La invención la firmó el respaldo.

### La lección, que es peor que la que yo creía

**Un respaldo que se inventa cosas es más peligroso que no tener respaldo.** El sistema tenía una
cadena de degradación pensada para "si el bueno no contesta, prueba otro", y esa cadena introducía
silenciosamente el modelo menos fiable del banco. Un fallo honesto (`FalloVision`) es preferible a una
respuesta inventada.

### Qué se cambió

1. **Sin respaldo por defecto.** Si `deepseek` no contesta tras doblar el presupuesto, el sistema
   **falla y lo dice**, en vez de dejar responder a un modelo que fabrica.
2. **Más presupuesto para el que razona.** `deepseek` gasta ~14.000 caracteres pensando: con 8.000
   tokens tampoco llega siempre. Se sube a 12.000.
3. **Si se quiere un respaldo, hay que elegirlo por fiabilidad**, no por disponibilidad. El propio
   script lo avisa.

| | Frecuencia de invención observada |
|---|---|
| `qwen3.8-flash` | 4 de 4 |
| `minimax-m3` | 1 de 2 |
| **`deepseek-v4-flash-vision-exp`** | **0 observadas al responder** (falla al contestar, no inventa) |

> Lección de método: **cuando una ejecución sale mal, hay que leer la traza entera antes de culpar a
> un componente.** Yo vi el resumen inventado, vi el nombre del modelo elegido y los uní. El campo
> `intentos: 3` decía que había entrado el respaldo, y estaba tres líneas más arriba.

---

## 3-ter. Una hipótesis que parecía buena y resultó FALSA

Conviene dejar escrito el experimento que salió en contra, porque es más útil que los que confirman.

**La observación que la motivó:** el mismo contenido, presentado como **rejilla** (varios fotogramas
en una sola imagen), produjo dos veces una descripción de incidente que no existía. Presentado como
fotogramas **sueltos**, el modelo dijo que no había nada. Parecía claro: la rejilla, que se parece a un
guion gráfico, empuja al modelo a "leer una historia" entre teselas.

**El experimento** (`scripts/experimento_formato.py`): los mismos 4 fotogramas de un clip SIN
incidente verificado, enviados de las dos formas, 3 repeticiones cada una, mismo modelo.

```
sueltos : fabrica 0/3 | correcto 3 | sin respuesta 0
rejilla : fabrica 0/3 | correcto 3 | sin respuesta 0
```

**No hay diferencia.** La hipótesis es falsa.

**La conclusión correcta:** la variable **no es el formato, es el MODELO**. Las fabricaciones que
motivaron la hipótesis venían de `qwen3.8-flash`, de `minimax-m3` y de una herramienta de visión
distinta; con `deepseek-v4-flash-vision-exp` no apareció ninguna en ninguno de los dos formatos.

**Y un dato aprovechable:** la rejilla usa **713 tokens de entrada frente a 906** (−21%) para el mismo
contenido, porque una imagen tiled cuenta como una sola. Con un modelo fiable es igual de correcta y
más barata. No se adopta todavía porque 3 muestras son pocas y porque el efecto sobre modelos menos
fiables no está medido.

> Lección de método: **una correlación observada dos veces no es un mecanismo.** Se probó, y el
> culpable era otro. Si no se llega a probar, el proyecto habría adoptado una regla inútil ("no usar
> rejillas") y habría dejado intacta la causa real (el modelo).

---

## 4. La causa: el prompt no lo prohibía

El prompt del proyecto pedía "describe qué ocurre" y un campo de límites, pero **no decía que decir
"no hay nada" fuera un resultado válido**. En un modelo con tendencia a complacer, eso invita a
inventar. Ahora el prompt incluye, literalmente:

> *"NO deduzcas que ha pasado algo por el contexto: una bandera amarilla en pantalla, un coche lento o
> una nube de polvo lejana NO son un incidente visible. Decir que no se ve nada es un resultado
> correcto y valioso; inventar un accidente que no ocurrió es el peor error posible en un sistema
> forense."*

---

## 5. La salvaguarda: una sola lectura no es una prueba

Aunque el modelo principal sea el honesto, **una lectura no basta**. `vision.analizar()` acepta ahora
`verificar_con`:

- **`"mismo"`** (por defecto): repite la pregunta con el mismo modelo y compara los veredictos. Mide su
  propia inestabilidad, que está medida y es real.
- **otro modelo**: segunda opinión independiente.
- **vacío**: sin verificación.

Si los dos veredictos de contacto **no coinciden**, el sistema **no elige uno**: marca el caso como
discrepante, lo dice en el expediente y avisa de que hay que revisarlo a mano.

> Ojo con elegir mal el verificador: con `qwen3.8-flash` como verificador, el sistema marca
> discrepancia en todo, **porque el que falla es el verificador**. Un verificador poco fiable convierte
> la salvaguarda en ruido.

---

## 6. Lo que esto significa para el proyecto

| Antes | Ahora |
|---|---|
| Modelo de visión elegido por velocidad | Elegido por **fiabilidad medida** |
| El prompt invitaba a describir un incidente | El prompt dice que "no hay nada" es válido |
| Una lectura = una observación | Una lectura = una hipótesis; la discrepancia se declara |
| Los tests usaban vídeo sintético | Hay un **banco de fiabilidad** con metraje real |

**La lección:** la fiabilidad no se supone, se mide. Y para medirla hacen falta casos reales con la
verdad conocida — que es justo lo que el proyecto no tenía hasta ahora.

Y hay una segunda lección, más general: **este fallo no se habría visto nunca con datos sintéticos.**
Un vídeo de dos rectángulos no le da a un modelo nada que inventar. El metraje real, sí.
