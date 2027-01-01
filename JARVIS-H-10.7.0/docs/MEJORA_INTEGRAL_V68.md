# Mejora integral v68 — «juicio»: memoria que recuerda mejor y verificación que caza más

Alcance fijado por el usuario (otra vez): **solo potencia y
procesamiento de la IA**. Sin interfaz, sin skills nuevas (272/270
intacto), sin bump de assets. Tres piezas: memoria, verificador y
multi-intención offline. Método: sondas antes/después con baterías
plantadas (hechos con interferentes, afirmaciones falsas/verdaderas).

## 1. Memoria (`core/memory/memory_engine.py`)

Problemas medidos antes:

- **Ventana ciega**: `search_relevant_memories` solo escaneaba los
  últimos 300 hechos; uno antiguo era invisible (verificado: ausente
  tras 400 hechos nuevos) aunque `get_facts` sí lo encontraba.
- **Substring ingenuo**: «llamado» (la mascota) secuestraba la consulta
  «¿cómo se llama el usuario?» empatando en densidad y ganando por
  timestamp.
- **Sin plegado de acentos**: «musica» no casaba con «música»; las
  stopwords con tilde («cómo») se colaban como términos de búsqueda.
- **`get_facts` ordenaba solo por confianza** decaída: un hecho que
  casa 1 término ganaba a uno que casa 5.
- **Ruido**: una consulta sin relación («qué opina de la política»)
  devolvía hechos irrelevantes que entraban al prompt.

Ahora, las tres rutas (`search_relevant_memories`, `get_facts` y —vía
ellas— `semantic_search`/`relevant_memory_context`) comparten:

- **Plegado de acentos** en consulta y hechos (misma idea que
  `_normalize` offline y el stemmer v67, que se reutiliza con import
  perezoso y caché).
- **Emparejamiento por stem**: stem exacto = 1.0; substring plegado = 0.5
  (conserva casos como «familia» ⊂ «familiar» sin dejar que «llamado»
  empate con «llama»).
- **Densidad ponderada por IDF** sobre el corpus recuperado y **suelo
  anti-ruido 0.18**: un solo acierto ubicuo («usuario») ya no basta.
- **Recall completo de hechos**: prefiltro por stem plegado sobre toda
  la tabla (2000→sin ventana) y ordenación en `get_facts` por
  densidad → confianza decaída. Conversaciones/correcciones/
  experiencias mantienen su ventana por recencia.

Medido: 10/10 consultas con objetivo en top-1 (antes «se llama»
fallaba), consulta irrelevante → `[]` en ambas rutas, hecho tras 400
interferentes encontrado en ambas. Coste: escaneo lineal sobre la
tabla de hechos (~40 ms con 3012 hechos de relleno; con bases
realistas, pocos ms).

## 2. Verificador (`core/brain/verification.py`)

Antes: 8 afirmaciones falsas pasaban la auditoría sin issue alguno.
Siete familias nuevas de recomputación exacta (mismo contrato: si no
se puede recomputar con certeza, no se afirma nada):

- **Factorial** (`5! = 100` falso; n ≤ 100, igualdad entera exacta).
- **Temperatura** afín (°C/°F/K, tolerancia 0.6/1% por redondeos
  declarados tipo 22.22).
- **Romanos** con validación canónica (lo no canónico nunca se condena).
- **Primalidad** afirmada/negada (división de prueba, n ≤ 10¹⁰).
- **MCD/MCM** con `math.gcd/lcm`.
- **Intervalos de fechas** («del 1 al 10 de enero hay 5 días»): solo se
  condena si el claim falla en año normal **y** bisiesto (el 29 de
  febrero nunca produce falso positivo).
- **Geometría** acotada: cuadrado y triángulo equilátero por lado,
  círculo por radio/diámetro (tolerancia 2% por π), rectángulo y área
  de triángulo con base/altura etiquetadas.
- **Unidades ampliadas**: el checker v61 ahora fusiona la tabla única
  de unidades del cerebro offline (longitud/masa/tiempo/volumen) —
  «5 km son 500 metros» ya se caza como `unit_claim_mismatch`.

Medido: **12/12 afirmaciones falsas nuevas detectadas** con el nombre
de issue correcto y **11/11 controles verdaderos limpios** (incluido
«entre el 1 y el 28 de febrero hay 27 días» y «área de radio 2 es
12.57»). Los issues nuevos no colisionan con los existentes y la suite
histórica del verificador (test_103/151/152/153/154/157/159/161/163/164)
sigue verde.

## 3. Multi-intención offline (`core/brain/offline_fallback.py`)

El divisor temprano aceptaba solo «;», «y también», «y además». Con
« y » la segunda pregunta se perdía **en silencio** («¿qué hora es y
qué día es hoy?» respondía solo la hora; «convierte 2 horas a minutos
y 3 km a metros» solo la primera conversión). Ahora « y » también
parte — con la misma guarda estricta: **solo si TODAS las partes se
responden solas** en el dispatcher completo. Si alguna no puede, no se
parte nada: «suma 5 y 3» sigue siendo una sola intención (8) y
«suma 5 y 3 y multiplica 4 por 2» sigue en silencio honesto.

## Verificación

- Suite completa: **1084 passed** (`test_176_v68`, 30 tests: recall
  con acentos/stemming, relevancia sobre confianza, suelo anti-ruido,
  recall tras 400 interferentes, 13 falsos cazados + 11 verdaderos
  limpios, multi-intención y su guarda).
- Invariantes intactos: 272/270, DOM 500 ids, assets `?v=65`, pin
  profundo 1.5.0, sesión token+CSRF. Sin embeddings ni LLM real en el
  entorno: la memoria vectorial sigue siendo opcional y declarada.
