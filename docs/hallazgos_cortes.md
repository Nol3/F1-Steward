# Localizar y cortar incidentes en una carrera grabada

Medido sobre el **GP de Azerbaiyán 2026** (vídeo de 2 h 10 min, 1280×720, 50 fps, 1,87 GB) y los datos
de FastF1 de esa misma sesión.

---

## 1. ¿Se puede saber en qué vuelta fue cada incidente? Sí, pero NO en Ergast

**Ergast no sirve para esto.** Es la interfaz de resultados: clasificaciones, tiempos de vuelta, paradas,
estados de finalización. No tiene ningún concepto de "incidente".

**FastF1 sí, y con dos fuentes complementarias:**

| Fuente | Qué da | Precisión |
|---|---|---|
| `session.race_control_messages` | Los mensajes de la FIA: *"INCIDENT INVOLVING CAR X NOTED"*, *"UNDER INVESTIGATION"* y **la decisión final**, incluidas las sanciones | 139 mensajes, 18 de incidentes |
| `session.track_status` | Ventanas de bandera amarilla, safety car, VSC y bandera roja, con **tiempo de sesión exacto** | Exacto |

Ejemplo real de lo que sale de aquí:

```
TURN 1 INCIDENT INVOLVING CARS 1 (NOR), 10 (GAS) AND 43 (COL) NOTED
FIA STEWARDS: 10 SECOND TIME PENALTY FOR CAR 43 (COL) - CAUSING A COLLISION
```

Eso no es solo "dónde está el incidente": **es el ground truth completo** — qué pasó, quién, y qué
decidieron los comisarios. Gratis y con la firma de la FIA.

### Tres trampas de estos datos, todas medidas

1. **La columna `Lap` de un mensaje es la vuelta en que se EMITIÓ, no la del incidente.** Los mensajes
   de "NOTED" e "UNDER INVESTIGATION" se escriben minutos después: el incidente del turno 1 fue en la
   vuelta ~35 y los mensajes que lo describen dicen vuelta **38 a 42**. Usar esa columna sitúa el
   incidente 3-7 vueltas tarde.
2. **La hora fiable es la que va entre paréntesis**: `(16:11:31)`. Se repite idéntica en todos los
   mensajes del mismo incidente y es la hora **local del circuito** (UTC+4 en Baku).
3. **Las banderas son la mejor huella** porque se emiten en tiempo real: el incidente del turno 1
   generó amarillas en los sectores 1 y 2 **solo 5 s después** (12:11:36, con el incidente a las
   12:11:31) y el safety car 69 s después. Y ocurrió **en plena fase de safety car** — había uno desde
   la vuelta 33-35 —, que es justo cuando se producen este tipo de toques.

---

## 2. La sincronización: del dato al segundo del vídeo

El dato dice *cuándo* (en su reloj) y el vídeo va por su cuenta. Hacen falta dos desfases:

### Desfase del vídeo — se mide leyendo el contador de vueltas en pantalla

La retransmisión lleva `LAP n / 51` en pantalla. Se muestrean fotogramas y se busca el momento exacto
del **cambio** de vuelta (no el valor en un instante cualquiera, que arrastra hasta una vuelta entera
de error: la primera medición dio desfases entre 2734 y 2887 s por eso).

Medido: la vuelta 28 empieza en **t=3437 s** del vídeo y en **6327,7 s** de la sesión.

```
OFFSET_VIDEO = 2890,7 s      video_t = sesion_t − 2890,7
```

### Desfase de hora local — se cruza con el safety car

Se toma el safety car de `track_status` (tiempo de sesión) y su hora local del mensaje
(16:12:40). Resultado: `OFFSET_LOCAL = −50818 s`.

### Las dos fuentes de tiempo no coinciden, y una es mejor

La lista de banderas permite comparar las dos vías:

| Fuente | Bandera amarilla del incidente del turno 1 |
|---|---|
| `track_status` (tiempo de sesión, exacto) | video t=**4587,7 s** |
| Hora local del mensaje + calibración | video t=**4610 s** |
| **Lo que muestra el vídeo** (el gráfico "YELLOW FLAG" en pantalla) | video t=**4596 s** |

`track_status` se queda a **8 s** y la calibración por hora local a **14 s**. Los dos sirven para cortar
(el clip es de ±15 s), pero **`track_status` es la fuente preferente**: su tiempo de sesión es exacto y
no necesita convertir husos horarios, que es justo donde metí el bug de las 4 horas.

La hora local sigue haciendo falta para los incidentes **sin bandera** (una colisión sin amarilla, por
ejemplo), que son la mitad de los de esta carrera.

> Y un detalle que parece un error de cálculo y no lo es: la primera bandera de la sesión da un tiempo
> **negativo** en el vídeo (t=−343 s). Ocurrió **antes** de que empezara la grabación. Los datos de la
> sesión cubren más que el vídeo, así que la herramienta marca esos episodios como "no están en el
> vídeo" en vez de imprimir un número negativo.

### Verificación independiente

No me fié del cálculo: **la bandera amarilla aparece en pantalla en t=4596 s** y la FIA la registró en
lo que equivale a t=4610 s. **14 s de diferencia**, y son dos fuentes distintas (el gráfico del vídeo y
el registro de la FIA). La calibración es correcta.

> Trampa que costó un bug: el desfase se derivó como `sesión = UTC − 36418` y la hora de paréntesis es
> **local**, no UTC. Usar el valor sin convertir daba clips de **0 KB** (pedía el segundo 19000 de un
> vídeo de 7804). Mezclar las dos horas cuesta exactamente 4 horas.

---

## 3. Lo que el vídeo puede cortar

Con `scripts/cortar_incidentes.py`, sobre esta carrera:

| Hora local | Vuelta del vídeo | Instante | Coches | Decisión real |
|---|---|---|---|---|
| 16:11:31 | 36 | t=4582 s | 1, 10, 43 | **10 s de sanción al 43 (COL)** por provocar colisión |
| 16:11:33 | 36 | t=4584 s | 41, 30 | Sin más acciones |
| 16:12:10 | 36 | t=4621 s | 5 | Investigado tras la carrera (bandera amarilla) |
| 16:18:20 | 37 | t=4991 s | 3 | Revisado, sin más investigación |
| 16:42:31 | 51 | t=6442 s | 77 | Investigado tras la carrera |

Y las ventanas de bandera: amarillas en t=6263 y t=6343 s, entre otras.

---

## 4. ⚠️ El hallazgo incómodo: la retransmisión no suele estar mirando

Comprobé el clip de la colisión del turno 1 (la sanción más clara de la carrera) fotograma a fotograma:

| t del clip | Qué muestra el directo |
|---|---|
| 0-12 s | **Vista fija de la pista y las barreras. Ningún coche.** |
| 15-27 s | Dos coches en una recta, y la bandera amarilla aparece en el 21 s |

**El momento exacto del incidente estaba en el vídeo, pero la realización no lo estaba enfocando.**
Es normal: en una carrera hay 20 coches y el realizador elige qué mostrar; el incidente se ve después,
en repetición, o directamente no se ve en un plano claro.

Lo comprobé también en la repetición (aparece el rótulo `REPLAY` en t=4740-4780 s, ~160 s después):
las muestras de ese tramo tampoco mostraban la colisión, sino vistas de pista sin coches.

### Qué significa esto

| Uso | ¿Sirve la grabación de retransmisión? |
|---|---|
| Saber **qué** incidentes hubo, **cuándo** y **qué se decidió** | ✅ Sí, y con la firma de la FIA |
| Cortar el clip **en el instante correcto** | ✅ Sí, con ~15 s de error |
| Tener **evidencia visual** del incidente para que el modelo la describa | ❌ **No de forma fiable** |

**La conclusión cambia la recomendación:** para el análisis visual y para la demo, **grabar tus propios
incidentes en simulador sigue siendo la mejor vía**, porque ahí controlas la cámara y el incidente está
en el encuadre por construcción. La retransmisión vale sobre todo para el **ground truth** (los
incidentes y sus decisiones), que es justo lo que faltaba para evaluar.

### Cómo se arreglaría (siguiente paso concreto)

Buscar la repetición por **movimiento en la imagen**, no por el rótulo `REPLAY`: el detector de
movimiento que ya existe (`frames.movimiento_entre`, coste $0) puede puntuar las ventanas de repetición
y elegir la que de verdad contiene la acción. Es la misma idea del hito 3.1 aplicada al vídeo.

---

## 5. Aviso de derechos

La marca de agua de este vídeo (`me/Santuario_F1`) indica que es una **re-subida**, no una captura
propia. Sirve para desarrollar y medir. **No debe usarse en el vídeo de demo de LinkedIn**: para eso,
grabación propia en simulador o la reconstrucción del hito 3.2.
