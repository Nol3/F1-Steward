# Auditoría del proyecto — 2026-10-13

**Qué es.** Una revisión del proyecto entero buscando lo que **no cuadra**, con el estado medido antes y
después. No es una lista de deseos: cada punto de abajo se encontró con un dato, y donde se pudo arreglar,
se arregló y se midió.

**Para qué.** El proyecto se presenta como evidencia para una oferta en F1/FIA. Lo primero que hace quien
evalúa es buscar incoherencias: un número que no cuadra hace dudar de todos los demás, **incluidos los
que sí son ciertos**. Eso es lo que se ha priorizado.

---

## Resumen

| | Antes | Después |
|---|---|---|
| Números desfasados en la documentación | **17** en 5 ficheros | **0** (21 afirmaciones comprobadas) |
| Defectos con entrada completa | 31 de 43 | **43 de 43** |
| Defectos con test de regresión | (no declarado) | **declarado caso por caso** |
| Comprobación automática de los números | no existía | **paso de CI** |
| Cobertura declarada | 78,18 % (falso) | **78,46 %** (medido) |

---

## 1. Los números estaban escritos a mano en cinco sitios, y habían divergido

**El hallazgo.** El README —lo primero que lee quien evalúa— decía **399 tests** cuando había **461**, y
**78,18 %** de cobertura cuando había **78,4 %**. Y no era solo el README:

| Fichero | Decía | Había |
|---|---|---|
| `README.md` (4 sitios distintos) | 399 tests · 28 de humo · 35 y **38** defectos · 78,18 % | 461 · 30 · **43** · 78,46 % |
| `docs/qa/README.md` | 399 tests · 38 defectos · 78.18 % | ídem |
| `docs/roadmap.md` | 399 tests · 28 de humo · 38 defectos · 78,18 % | ídem |

Dentro del **mismo fichero** el recuento de defectos aparecía como 35 y como 38. Ninguno de los dos era 43.

**Por qué importa más de lo que parece.** Un reclutador técnico no audita el proyecto: lee tres números y
si dos no cuadran, deja de creerse el resto. Los que sí eran ciertos caen con los falsos.

**El arreglo no es escribir 43.** Escribir el número bueno a mano **vuelve a quedarse viejo** en el
siguiente commit — de hecho pasó durante esta auditoría: añadí 5 tests y los tres ficheros quedaron
desfasados en el acto. Lo que se hizo fue **quitar la posibilidad de que mientan**:

- `scripts/qa/verificar_numeros.py` **mide** (tests, humo, defectos, casos de evaluación, cobertura) y
  comprueba **21 afirmaciones** repartidas por los documentos, una por una.
- Es un **paso del CI**. Un número que deja de ser cierto rompe la build.
- Si alguien **reescribe la frase**, el comprobador lo dice: una afirmación que ya no se busca es una
  afirmación que puede volver a mentir. (Esto saltó dos veces durante el arreglo, y las dos veces el
  patrón era mío, no del documento.)

> **Detalle que vale la pena**: la primera versión del comprobador contaba **0 tests** —leía un formato de
> `pytest` que no era el que `pytest` imprime— y habría publicado "el README miente" señalando un cero
> inventado por el propio comprobador. Un instrumento roto con aspecto de dato es el fallo que este
> proyecto ya tiene registrado tres veces (BUG-021, BUG-023, BUG-035).

---

## 2. Doce defectos estaban en la tabla pero no tenían entrada

**El hallazgo.** El registro anunciaba **43 defectos** y solo **31** tenían reproducción, causa raíz y
test. Los otros doce (`BUG-018` a `BUG-029`) eran **una fila**: título, severidad y tipo, nada más.

**Por qué importa.** El registro de defectos es la pieza central del pack de QA — es lo que se lleva a una
entrevista de testing. "43 defectos" con doce filas vacías es peor que "31 defectos" completos: el número
grande invita a mirar dentro, y dentro no hay nada en doce casos.

**Y la afirmación del encabezado era falsa.** Decía que cada entrada lleva *"the regression test that now
guards it"*. De esos doce, **solo dos** tenían test o referencia alguna en el código.

**Lo que se hizo.** Se escribieron las doce entradas con **lo que está respaldado**:

- el hecho, tal como lo recoge la fila resumen (que sí es concreta: *"0.9 s vs 1.4 s"*, *"3 MB"*,
  *"9 places"*);
- el **arreglo, verificado en el código de hoy** (con fichero y línea: `incidents.py:101` rechaza el
  frame sin las columnas, `case_file.py:219` numera dinámicamente…);
- y **el estado real del test de regresión, dicho caso por caso**. Diez dicen "None" y explican por qué:
  porque el arreglo es estructural (al modelo ya no se le pregunta eso) o porque el fallo estaba en la
  **medición**, no en el código.

**Y se corrigió el encabezado**, que ahora declara que la mayoría de entradas llevan test, que donde no lo
hay se dice, y que los recuentos los comprueba un script.

**Lo que NO se hizo.** Inventar reproducciones que nadie observó. Una entrada con pasos plausibles y
falsos es exactamente el tipo de documento que este pack dice no producir.

---

## 3. Higiene del repositorio: un fallo que ya había ocurrido, sin red que lo impidiera

**El hallazgo.** `BUG-020` cuenta que **se colaron 3 MB de vídeo** porque los patrones de `.gitignore`
eran de un solo nivel (`data/incidentes/*.mp4` no cruza subcarpetas). El arreglo estaba puesto — y
**nada lo comprobaba**: el siguiente que añada un patrón de un solo nivel vuelve a colar un binario.

**Lo que se hizo.** `tests/test_repo_hygiene.py`, que **le pregunta a git** (`git check-ignore`) sobre
rutas anidadas reales en vez de razonar sobre el texto del fichero. Es comprobar la regla como la aplica
la herramienta, no como uno cree que la aplica.

---

## 4. Lo que la auditoría encontró y **no** se ha arreglado (y por qué)

Se dice aquí para que no se descubra después.

| | Por qué sigue abierto |
|---|---|
| **No hay remoto git** | El CI existe y **nunca se ha ejecutado**: nadie puede ver el badge. Es una decisión del usuario (visibilidad del repositorio), no técnica. |
| **`docs/demo/` tiene un solo GIF, del 30/09** | El material de demo depende de la decisión sobre metraje publicable (P-1 del roadmap). |
| **Cobertura por ramas** | La cobertura de línea puede ser 100 % en un condicional cuyo `else` nunca se ejecutó, y los `else` son los que protegen la regla de datos. Medirlo es barato; **no se hizo hoy** por no mezclarlo con la auditoría. |
| **`project2_race_engineer/graph.py` al 64,1 %** | Es el agente (enrutado, memoria y HITL) y es el único módulo crítico por debajo del 70 %. Subirlo necesita tests que ejerciten el grafo con estado real. |
| **6 scripts no referenciados por nadie** | No son código muerto (se ejecutan a mano), pero **son indescubribles**: ni el README ni los docs los nombran. Un lector no sabe que existen. Candidato a un índice de scripts. |
| **`docs/qa/accessibility_review.md`** | El contraste, el color y el `alt` están automatizados; el orden de encabezados y el cambio de idioma siguen siendo revisión manual. |

---

## Cómo se comprueba todo esto

```bash
uv run python scripts/qa/verificar_numeros.py      # 19 afirmaciones contra la medida real
uv run pytest -p no:warnings                       # la suite completa
uv run ruff check src scripts tests                # cero avisos
```

Los tres pasos están en `.github/workflows/ci.yml`, en ese orden: el de los números **después** de la
suite, porque necesita la cobertura recién medida.
