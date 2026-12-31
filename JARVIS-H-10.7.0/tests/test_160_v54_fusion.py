"""v54 — fusion de las dos versiones refinadas entregadas por el usuario.

El ZIP amado (interfaz de estudio) reemplaza lo obsoleto de la interfaz:
marquesina roja, dock con labs/bolsillo/manifiesto, panel ESTUDIO con
escenario de caras WebP, tres acentos, modo calma y sonidos cortos, todo
sobre el motor v53 (191 habilidades reales del servidor, no del navegador).
El cerebro offline suma las familias que la calculadora refinada traia y
v53 no tenia: estadistica, primos/factorizacion, regla de tres, interes
compuesto/simple, unidades largas y temperaturas.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/templates/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend/static/style.css").read_text(encoding="utf-8")
JS = (ROOT / "frontend/static/app.js").read_text(encoding="utf-8")


def test_marquesina_estudio():
    assert 'id="studio-marquee"' in HTML
    assert "16 SPRITES" in HTML and "24 EMOCIONES" in HTML
    assert "EL TELÓN SUBE" in HTML and "191 HERRAMIENTAS REALES" in HTML
    assert "@keyframes studio-marquee-scroll" in CSS
    assert 'html[data-calm="1"] .studio-marquee-track{animation:none}' in CSS


def test_dock_y_bolsillo():
    assert "LABS QUE FUNCIONAN" in HTML and "MEMORIA DE BOLSILLO" in HTML
    assert "Menos rígido, más vivo" in HTML
    for frag in ('id="pocket-count-memories"', 'id="pocket-count-reminders"',
                 'id="pocket-count-alerts"', 'id="btn-pocket-memory"',
                 'id="btn-pocket-tasks"', 'id="studio-skill-note"'):
        assert frag in HTML, frag
    # Los botones de labs reutilizan el manejador [data-lab] existente.
    assert 'data-lab="research"' in HTML and 'data-lab="game"' in HTML
    # Bolsillo: persistencia local, temporizador real, voz y avisos.
    assert "function pocketHandle" in JS
    assert "jarvisH.pocket.v54" in JS
    assert "recu[eé]rdame en" in JS
    assert "speechSynthesis" in JS
    assert "pocketFire" in JS and "pocketSchedule" in JS


def test_panel_estudio_acentos_calma_sonido():
    assert 'id="studio-face"' in HTML
    assert 'src="/static/faces/studio/normal.webp"' in HTML
    faces = sorted((ROOT / "frontend/static/faces/studio").glob("*.webp"))
    assert len(faces) == 16, [f.name for f in faces]
    for frag in ('id="accent-ember"', 'id="accent-gold"', 'id="accent-mint"',
                 'id="toggle-calm"', 'id="toggle-sound"'):
        assert frag in HTML, frag
    for frag in ('html[data-accent="ember"]', 'html[data-accent="gold"]',
                 'html[data-accent="mint"]', "--violet:#ff4438",
                 "--violet:#e5b95f", "--violet:#56e0b6"):
        assert frag in CSS, frag
    assert "function applyEstudioPrefs" in JS
    assert "jarvisH.accent" in JS and "jarvisH.calm" in JS and "jarvisH.sound" in JS
    assert "function chimeEstudio" in JS


def test_tipografia_del_estudio():
    assert "family=Anton" in HTML and "Instrument+Serif" in HTML and "DM+Sans" in HTML
    assert '.view-heading h1{font-family:"Anton"' in CSS
    assert '.serif-accent{font-family:"Instrument Serif"' in CSS
    assert 'body{font-family:"DM Sans"' in CSS
    # La identidad terminal v52 sigue presente debajo de la capa nueva.
    assert "--violet:#d97757" in CSS and '"JetBrains Mono"' in CSS


def test_offline_estadistica_exacta():
    from core.brain.offline_fallback import offline_response as off
    assert off("media de 2 4 6 8") == "La media de 2, 4, 6, 8 es 5."
    assert off("promedio de 10 y 20") == "La media de 10, 20 es 15."
    assert off("mediana de 1 3 5 7 9") == "La mediana es 5."
    assert off("mediana de 1 2 3 4") == "La mediana es 2.5."
    assert off("moda de 1 2 2 3") == "La moda es 2 (aparece 2 veces)."
    sin_moda = off("moda de 1 2 3")
    assert sin_moda and "única" in sin_moda


def test_offline_primos_y_factorizacion():
    from core.brain.offline_fallback import offline_response as off
    assert off("es primo el 17") == "El 17 es primo."
    assert off("el numero 17 es primo") == "El 17 es primo."
    assert off("es primo el 18") == "El 18 no es primo: 18 = 2 x 3^2."
    assert off("factoriza el 36") == "La factorización prima de 36 es 2^2 x 3^2."
    assert off("factores primos de 60") == "La factorización prima de 60 es 2^2 x 3 x 5."
    assert "no tiene factores primos" in (off("factoriza el 1") or "")


def test_offline_regla_de_tres_e_interes():
    from core.brain.offline_fallback import offline_response as off
    directa = off("si 3 kilos cuestan 15 euros cuanto cuestan 7 kilos")
    assert directa and directa.endswith("= 35."), directa
    inversa = off("si 4 obreros tardan 10 dias cuantos dias tardan 8 obreros")
    assert inversa and inversa.endswith("= 5 días."), inversa
    compuesto = off("interes compuesto de 1000 al 5 por ciento durante 3 anos")
    assert compuesto and compuesto.endswith("da 1157.63."), compuesto
    simple = off("interes simple de 1000 al 5 por ciento durante 3 anos")
    assert simple and simple.endswith("da 1150.00."), simple


def test_offline_unidades_largas_y_temperatura():
    from core.brain.offline_fallback import offline_response as off
    assert off("cuanto es 5 kilometros en metros") == "5 kilometros = 5000 metros."
    millas = off("cuanto es 10 millas en kilometros")
    assert millas and millas.startswith("10 millas = 16.09344"), millas
    assert off("cuanto es 2000 gramos en kilos") == "2000 gramos = 2 kilos."
    assert off("cuanto son 100 grados celsius en fahrenheit") == "100 °C = 212 °F."
    assert off("0 celsius a kelvin") == "0 °C = 273.15 K."
    # Nada de lo anterior rompio las familias v53.
    assert off("cuanto es 5!") == "El factorial de 5 es 120."
    assert off("cuantos segundos hay en 2 horas") == "2 horas = 7200 segundos."


def test_offline_base64_morse_slug():
    from core.brain.offline_fallback import offline_response as off
    assert off("codifica en base64 hola mundo") == "aG9sYSBtdW5kbw=="
    # La vuelta usa el texto crudo: el base64 distingue mayusculas.
    assert off("codifica en base64 Hola Mundo") == "SG9sYSBNdW5kbw=="
    assert off("decodifica base64 SG9sYSBNdW5kbw==") == "Hola Mundo"
    invalido = off("decodifica base64 @@@")
    assert invalido and "base64 válido" in invalido
    assert off("convierte hola a morse") == ".... --- .-.. .-"
    assert off("morse de hola mundo") == ".... --- .-.. .- / -- ..- -. -.. ---"
    assert off("slug de Mi Titulo Nuevo") == "mi-titulo-nuevo"


def test_volteo_sin_relleno():
    # v54: «al reves el texto hola» volteaba la frase entera con el relleno.
    from core.brain.offline_fallback import offline_response as off
    assert off("al reves el texto hola") == "aloh"
    assert off("escribe al reves la frase hola mundo") == "odnum aloh"
    assert off("invierte el texto hola") == "aloh"
    assert off("en mayusculas hola") == "HOLA"


def test_assets_v54_y_composer():
    for asset in ("style.css", "app.js", "emotion_voice.js", "face_expressions.js"):
        assert f"/static/{asset}?v=56" in HTML, asset
    assert 'placeholder="Escribe, pregunta, calcula o pide que recuerde algo…"' in HTML
    assert "MODO LOCAL HONESTO · ENTER ENVÍA · SHIFT+ENTER SALTO" in HTML
