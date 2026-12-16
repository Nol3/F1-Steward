# Mejora nº 4: el *pit loss* por circuito, medido — y por qué casi no cambia nada

> Fecha: 2026-10-14 · Scripts: [`scripts/medir_pit_loss.py`](../scripts/medir_pit_loss.py),
> [`scripts/medir_sensibilidad_pit_loss.py`](../scripts/medir_sensibilidad_pit_loss.py) ·
> Datos: [`data/processed/pit_loss.json`](../data/processed/pit_loss.json),
> [`data/processed/pit_loss_sensibilidad.json`](../data/processed/pit_loss_sensibilidad.json) ·
> Determinista y sin LLM (todo sale de la caché local de FastF1).

## El problema

`strategy.py` decidía con `DEFAULT_PIT_LOSS_S = 22.0`: un valor por defecto **documentado pero no
medido**. Y el propio proyecto lo describía como *"el parámetro que más mueve el resultado de la
estrategia"* (`README.md`, `docs/roadmap.md`, y el comentario del módulo). Dos afirmaciones, ninguna
medida. Esta mejora mide las dos.

## Parte 1 — cuánto se pierde de verdad por circuito

**Método.** Para cada GP se localiza cada parada (una vuelta de entrada `PitInTime` seguida de la
vuelta de salida `PitOutTime`, del mismo piloto) y se calcula

    pérdida = (t_vuelta_entrada + t_vuelta_salida) − 2 × referencia

donde `referencia` es la **mediana de las vueltas limpias de ese mismo piloto** en la sesión. Si no
hubiera parado, esas dos vueltas habrían costado `2 × referencia`; el exceso es el tiempo perdido por
entrar, parar y salir. Se exige pista verde en ambas vueltas (bajo SC/VSC/amarilla el ritmo no es
comparable) y se usan medianas, robustas a paradas largas por reparación.

**Resultado** (caché local: 7 GP, 186 paradas):

| Circuito | `n` | Mediana | P25–P75 | Nota |
|---|---:|---:|---:|---|
| Austin (EEUU 2024) | 21 | **21,87 s** | 20,9–23,5 | |
| Barcelona (España 2024) | 41 | **22,41 s** | 21,8–24,0 | |
| Suzuka (Japón 2024) | 35 | **22,80 s** | 21,2–24,5 | |
| Marina Bay (Singapur 2026) | 16 | **24,06 s** | 22,9–24,7 | |
| Monza (Italia 2024) | 30 | **26,55 s** | 24,3–28,8 | calle de boxes larga |
| Silverstone (GB 2024) | 41 | ~~36,89 s~~ | — | **descartado: carrera mixta seco/mojado** |
| Bakú (Azerbaiyán 2026) | 2 | ~~25,77 s~~ | — | **descartado: muestra insuficiente (n<5)** |

**Global (circuitos estables y fiables): 23,49 s** (mediana de 143 paradas) frente a los **22,0 s** del
valor por defecto. El rango entre circuitos estables es **21,9 → 26,6 s**: 4,7 s de diferencia.

**Dos descartes, no dos olvidos.** Silverstone 2024 midió 36,89 s — pero fue una carrera **mixta
seco/mojado**: las vueltas "limpias" mezclan goma seca y mojada y la referencia deja de significar
nada. Se detecta desde los propios tiempos (el IQR de las vueltas limpias es 8,3 s, frente a ~2 s en
una carrera estable) y se marca, en vez de publicar un número inflado. Bakú 2026 solo tuvo 2 paradas
en verde: se marca como muestra insuficiente.

**Uso en el código.** `strategy.PIT_LOSS_POR_CIRCUITO_S` lleva los cinco valores fiables indexados por
la `Location` de FastF1; `pit_loss_for_session()` los resuelve y, si el circuito no está medido, cae al
valor por defecto. La procedencia (`"medido"` / `"por defecto"` / `"explicito"`) **viaja con la
decisión** (`pit_loss_source`): sustituir un número afirmado por uno medido no sirve si luego nadie
puede distinguirlos.

## Parte 2 — cuánto mueve el pit loss a la recomendación (la afirmación, medida)

**Método.** Se barren escenarios reales a lo largo de las carreras: por cada GP y cada piloto se evalúa
la recomendación en muchas vueltas (de la 3 a la penúltima, cada 3), **con la misma función que usa el
agente** (`strategy.pit_strategy`), con el pit loss a 20, 22 y 24 s (±2 s). Se cuenta en cuántos
escenarios cambia el veredicto.

**Resultado: 2506 escenarios, 3 cambian (0,12 %).**

- Recomiendan **parar** con 22 s: **10 casos** de 2506.
- Flips al bajar 22 → 20 s: **2**. Al subir 22 → 24 s: **1**.
- Los **3 flips ocurren en Silverstone 2024**, la carrera de condiciones mixtas. En las carreras
  estables, mover el pit loss ±2 s **no cambia ni una** recomendación.

**Por qué (medido, no supuesto).** El umbral a batir es `degradación × vueltas_restantes > pit_loss`.
La degradación estimada por el proyecto es **casi nula**: mediana **0,035 s/vuelta** (y negativa en 922
de 2506 casos, porque la ganancia por combustible ~igual a la degradación del neumático). Con eso,
`degradación × vueltas` tiene mediana **0,39 s** y P95 **6,71 s** — muy por debajo de los ~22 s. **Solo
10 escenarios de 2506** llegan a cruzar el umbral, y 9 de ellos son de la carrera mixta.

## Conclusión: la afirmación no se sostiene, y el hallazgo es más grande

1. **El pit loss ya está medido por circuito** (21,9–26,6 s; global 23,5 s). Ese trabajo está hecho y
   es correcto: sustituye un 22 fijo por valores reales con su procedencia a la vista.
2. **Pero NO es "el parámetro que más mueve el resultado"**: moverlo ±2 s cambia la recomendación en
   **3 de 2506 casos (0,12 %)**, y solo en la carrera anómala. La afirmación se retira.
3. **Lo que de verdad gobierna la decisión es la degradación**, y ahí está el hallazgo de fondo: con
   una degradación mediana de 0,035 s/vuelta, la regla `degradación × vueltas > pit loss` **casi nunca
   puede dispararse** (10 de 2506). El agente, con su regla actual, recomienda parar en ~0,4 % de los
   momentos evaluados. No es un fallo de aritmética —es correcta— sino una consecuencia de que el
   problema es más rico que "degradación contra coste" (posición en pista, *cliff* del neumático,
   paradas obligatorias por reglamento, seguridad). La siguiente palanca, si se quiere un agente que
   recomiende parar de verdad, no es afinar el pit loss: es enriquecer la regla.

> **Lo que se ha medido, en una línea:** un valor por defecto que nadie había medido, medido; una
> afirmación sobre su peso, medida y **desmentida**; y el motivo real del inmovilismo, señalado.
