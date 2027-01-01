# JARVIS-H 10.7.0 — Mejora integral v57: lote exacto

Fecha de trabajo: 2026-12-31 (según el reloj del entorno).
Base: v56 publicada (`f7aa054`, tag `v56-liviano`).
Suite: **937 passed, 1 warning** (6 pruebas nuevas en `tests/test_163_v57_more_exact.py`).

## Cómo se eligió el alcance

Sondas frescas sobre el motor offline y el verificador, antes de tocar
nada. Solo entran huecos reales confirmados; lo que ya respondía bien
(potencias, raíz cúbica, perímetro del cuadrado, áreas, volúmenes,
circunferencia, «13 en binario», «255 en hexadecimal», descuento en
forma «X% de Y») no se retocó.

## Motor offline (lote 3)

- **Repartos equitativos**: «reparte 100 entre 4 personas» →
  «Cada parte recibe 25 (reparto de 100 entre 4).» También acepta
  «divide N entre M» sin la palabra «personas».
- **Perímetro del rectángulo**: «perímetro de un rectángulo de 5 por 3»
  → 16. El del cuadrado sigue respondiendo como en v47.
- **Bases en imperativo**: «pasa 13 a binario» → `1101`;
  «pasa 255 a hexadecimal» → `FF`. Las formas «13 en binario» y
  «1010 en decimal» conservan su redacción histórica.
- **Hexadecimal con letras a decimal**: «ff en decimal» →
  «FF en hexadecimal es 255 en decimal.» Antes el token «ff» no era
  numérico y la pregunta caía en silencio.
- **Partes del año con convención declarada**: «¿cuántas semanas hay
  en 2 años?» → 104 (52/semana por año); días → 730 (365/año, sin
  bisiestos); meses → 36 para 3 años. La convención va en la respuesta,
  nunca se presenta como exacta.
- **Precio final con descuento**: «200 con 15 por ciento de
  descuento» → «200 queda en 170 (ahorras 30)». La forma inversa
  («descuento del 15% en 200») ya existía desde v47.
- **Lados de polígonos**: «¿cuántos lados tiene un octágono?» → 8.
  Tabla cerrada (triángulo…decágono): fuera de tabla devuelve silencio
  honesto en vez de inventar.
- **Cuenta atrás a una hora**: «¿cuánto falta para las 18:00?» →
  «Faltan 23 hora(s) y 38 minuto(s) para las 18:00.» (si la hora ya
  pasó hoy, apunta a mañana). El reloj «qué hora será dentro de
  N horas» ya existía y sigue intacto.

## Verificador de afirmaciones con palabras

Antes solo se recalculaban porcentajes y operaciones con símbolos.
Ahora `_word_math_claims_mismatch` recomputa también:

- «La raíz cuadrada de 16 es 5» → marcado (correcto: 4; 2 decimales
  con tolerancia de redondeo).
- `2^10 = 1000`, «2 elevado a 3 es 9», «3 al cuadrado es 6»,
  «3 al cubo es 28» → marcados.
- «1/2 de 80 es 41» → marcado.
- «El doble de 15 es 31», «La mitad de 100 es 51»,
  «El triple de 7 es 22» → marcados.

Las afirmaciones correctas equivalentes pasan limpias. El chequeo se
cablea en `audit()` como `arithmetic_claim_mismatch`, junto a los
existentes, sin cambiar ningún otro contrato.

Nota de la sesión: al insertar el método nuevo, el ancla del parche
consumió el `@staticmethod` de `_percentage_claims_mismatch` y dejó
decoradores duplicados; la suite lo cazó al instante (49 fallos por
`TypeError`) y se reparó restaurando ambos decoradores. Queda
documentado como recordatorio de anclar siempre la línea real.

## Bolsillo (frontend JS)

- Los temporizadores/recordatorios guardan su handle en
  `pocketTimers`; cancelar limpia de verdad el `setTimeout`
  (`clearTimeout` + borrado del registro) y al disparar se retiran
  solos.
- «cancela el temporizador/recordatorio» y «vacía el bolsillo»
  (con confirmación «Bolsillo vaciado»); variantes de listado
  («qué tienes en el bolsillo»).

## Assets

`?v=56` → `?v=57` ×4 en `index.html`; pines actualizados en
`test_137`, `test_149`, `test_160`, `test_161` y `test_162`.

## Lo que sigue igual (sin simular)

Sin GPU/CUDA, sin LLM real y sin `.pth` de RVC en este entorno: el
hardware real sigue siendo fase siguiente honesta, con los estados
degradados claros que ya existían. Catálogo 191/189, deep pin 1.5.0,
DOM de 500 ids y las prohibiciones de `test_141` intactos.
