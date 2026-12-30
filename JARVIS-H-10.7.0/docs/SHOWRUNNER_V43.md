# v43 — Habla como el showrunner (y el mensaje de la captura, arreglado)

Pedido: «falta arreglar esto» (la captura del mensaje «No pude
conectar con el motor lingüístico…»), «haz que hable como Mr.
Puzzles» y «mejora y arregla algunas cosas más».

## El mensaje de la captura, arreglado

El texto que veías sonaba a error de sistema y repetía «modo local»
dos veces. Ahora habla JARVIS en personaje:

> «No pude conectar con el motor lingüístico —mi modelo no responde
> ahora mismo—, pero el espectáculo no se detiene: sigo operativo
> en modo local para saludos, la hora, los cálculos y las
> herramientas del panel…» + pasos numerados claros.

La primera frase se conserva **exacta** a propósito: el propio
programa la usa para detectar que el modelo cayó (planificación,
revisión y backend la reconocen). Todo lo demás es nuevo: sin
redundancias, con los comandos de siempre (`ollama pull …`,
`python main.py --doctor --llm`).

## Hablar como Mr. Puzzles (el showrunner)

- **Perfil activo** (`puzzle_showrunner` en `config/personalities.yaml`):
  ya era un anfitrión de enigmas inspirado en el arquetipo de
  Mr. Puzzles, con identidad original (sin copiar diálogos ni
  escenas) y límites honestos. La v43 añade dos balas de
  presentador: aperturas de maestro de ceremonias («¡Damas y
  caballeros…», «redoble de tambores», «y se levanta el telón»)
  para juegos y celebraciones — y bajar el teatralismo en
  diagnóstico o temas delicados.
- **Prompt por defecto** (`DEFAULT_PROMPT`): alineado a esa misma
  energía de showrunner con moderación y los mismos guardarraíles.
- **Modo local** (lo que se ve sin Ollama): nueva charla de
  anfitrión —color y comida favoritos («morado escénico»),
  «¿te caigo bien?», «¿tienes sueño?», «¿qué harás hoy?»,
  «estoy aburrido» con opciones de concursante, datos curiosos y
  minihistorias rotativas, «feliz cumpleaños» y despedida
  «hasta mañana». Todo honesto: es software, sin fingir.
- **Voz**: la emoción juguetona ahora también se dispara con
  «espectáculo», «telón», «redoble» o «damas y caballeros».

## Más arreglos (de una batería de prueba)

- «Mañana qué día será» y cuentas atrás exactas para **Navidad**
  y **Año Nuevo** (antes: silencio).
- El saludo en modo local suma guiño de telón («el telón de mi
  modelo está cerrado, pero yo sigo en escena»).
- «A qué hora amanece» sigue sin respuesta inventada: no hay
  datos astronómicos locales y no se fingen.

Verificación: suite **830 passed** (7 nuevos en
`tests/test_149_v43_showrunner.py`), `.cjs` 7/7 y la personalidad
cargando el perfil `puzzle_showrunner` con el YAML válido.
