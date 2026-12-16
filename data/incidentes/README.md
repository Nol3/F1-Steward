# Casos de incidente para evaluar el Steward visual

Deja aquí los clips y su etiqueta. Esta carpeta es la que convierte el proyecto en algo **medible**:
sin casos reales solo se puede decir "funciona", no "acierta X de Y".

## Convención

Un vídeo y un `.md` con el mismo nombre:

```
caso_01_contacto_t1.mp4
caso_01_contacto_t1.md
caso_02_limites_pista.mp4
caso_02_limites_pista.md
```

## Plantilla de la etiqueta

```markdown
- Tipo: causing a collision
- Qué pasó: el coche azul se cierra al rojo en la frenada de la curva 1 y toca su rueda trasera
- Decisión (real o la que consideres justa): no procede sanción, incidente de carrera
- Fuente: grabación propia en Assetto Corsa
```

La línea **decisión** es la que permite medir si el sistema propone lo mismo que un humano. Si no la
sabes, escribe lo que te parezca justo.

## Requisitos del clip

- **3–10 segundos** (el sistema localiza el incidente por el pico de movimiento; en un clip largo
  puede quedar fuera de la ventana analizada).
- **Los dos coches en el encuadre**, con el momento del contacto dentro del clip.
- **Incluye los 2–3 s previos**: la aproximación define la maniobra.
- Cámara estable o de persecución, sin HUD tapando los coches, luz de día.
- Resolución ≥ 640×360 (por debajo no se ahorra nada y se pierde detalle).

## Tipos que interesan (por frecuencia en las decisiones reales de la FIA)

| Categoría | Clips | Facilidad en simulador |
|---|---|---|
| Provocar una colisión | 2 | Fácil |
| Salirse de la pista y ganar ventaja | 2 | Muy fácil |
| Exceso de velocidad en el pit lane | 1 | Fácil |
| Obstruir a otro piloto | 1 | Media |
| Soltar el coche de forma insegura | 1 | Fácil |

Con 5 clips que cubran 3 categorías ya se puede medir. Ocho es el objetivo bueno.

**Bonus que vale mucho:** el mismo incidente desde **dos ángulos** distintos. Permite comprobar si el
sistema da la misma respuesta con el mismo hecho — una prueba de robustez que casi nadie hace.

## Lo que NO debe ir aquí

- ❌ Grabaciones de retransmisiones (F1 TV, YouTube, DAZN): derechos de autor, y no deben aparecer en
  LinkedIn.
- ❌ Clips de más de ~30 segundos.
- ❌ Onboards donde no se ve el otro coche.

## Nota técnica

Los vídeos de esta carpeta están **excluidos de git** (son binarios grandes y pueden tener derechos).
Las etiquetas `.md` **sí** se versionan: son la parte valiosa y reproducible.
