"""v22 toolset: emotion_analyze, tone_rewrite, speech_script.

Same house contract: executors take the args dict, return JSON-native
dicts and raise ValueError on invalid input. All three are pure, bounded
transforms over caller-supplied text (no I/O, no model).

emotion_analyze mirrors the frontend heuristics in
frontend/static/face_expressions.js (requestEmotion) and
frontend/static/emotion_voice.js (prosody): what a text says (lexicon)
weighted by HOW it is delivered (shouting caps, exclamation storms,
repeated question marks, emoji, urgency words, trailing ellipsis).
tone_rewrite is deterministic rule-based rewriting with an explicit
change log. speech_script turns text into a speakable script with a
per-sentence emotion and timing, mirroring expressSweep's sweep.
"""
from __future__ import annotations

import re
from typing import Any

_MAX_TEXT = 12_000
_MAX_REWRITE = 6_000
_MAX_SENTENCES = 200

_LETTERS_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
_UPPERS_RE = re.compile(r"[A-ZÁÉÍÓÚÜÑ]")
_NEGATION_GUARD_RE = re.compile(
    r"\b(?:no hay|sin|ning[uú]n|ni)\s+(?:ning[uú]n\s+)?(?:error|problema|riesgo|fallo)\b",
    re.IGNORECASE,
)
_URGENT_RE = re.compile(
    r"\b(urgente|urgencia|deprisa|rápido|rapido|ahora mismo|inmediatamente|emergencia|asap|ya mismo)\b",
    re.IGNORECASE,
)
_ELLIPSIS_RE = re.compile(r"(\.\.\.|…)")

_EMOJI_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("happy", ("😊", "🙂", "😄", "😃", "😀", "🎉", "🚀", "✨")),
    ("laughing", ("😂", "🤣", "😆")),
    ("love", ("😍", "🥰", "❤️", "💛", "💖")),
    ("sad", ("😢", "😭", "😞", "😔", "🙁")),
    ("angry", ("😡", "😠", "🤬")),
    ("surprised", ("😮", "😲", "🤯")),
)

# Lexicon mirrored from face_expressions.js rules + extraSignals + user
# extras (weights are the JS emotionWeights / signal weights).
_LEXICON: tuple[tuple[str, re.Pattern[str], int], ...] = (
    ("insane", re.compile(r"\b(modo ca[oó]tico|caos total|modo locura|insane face|desquiciado|perd[ií] la paciencia|qué locura)\b", re.I), 2),
    ("disappointed", re.compile(r"\b(lo siento|lamento|no salió|no se logró|resultado incompleto|aún falta|todavía no)\b", re.I), 4),
    ("clenched", re.compile(r"\b(conteniendo la ira|apretando los dientes|frustraci[oó]n contenida|mantener la compostura)\b", re.I), 5),
    ("maniacal", re.compile(r"\b(risa malvada|risa man[ií]aca|victoria absoluta|ja ja ja|dominaci[oó]n teatral)\b", re.I), 5),
    ("narcissistic", re.compile(r"\b(soy brillante|genio incomparable|vanidoso|admirando mi trabajo|obra maestra propia)\b", re.I), 4),
    ("sadistic", re.compile(r"\b(villanesco|villanesca|broma de villano|crueldad teatral|antagonista)\b", re.I), 3),
    ("shocked", re.compile(r"\b(qu[eé] acaba de pasar|totalmente at[oó]nito|giro impactante|impactante revelaci[oó]n)\b", re.I), 4),
    ("blushing", re.compile(r"\b(me sonroj[oó]|sonrojado|verg[uü]enza|qu[eé] verg[uü]enza|ruborizado)\b", re.I), 5),
    ("proud", re.compile(r"\b(orgulloso|orgullosa|buen trabajo|bien construido|gran logro|lo construimos|avance notable)\b", re.I), 4),
    ("blushing", re.compile(r"\b(gracias por el elogio|qué amable|me halagas|qué cumplido)\b", re.I), 5),
    ("laughing", re.compile(r"\b(ja{2,}|jajaja|jaja|jeje|jiji|qué gracioso|eso fue divertido)\b", re.I), 6),
    ("concerned", re.compile(r"\b(no pude|no se pudo|fall[oó]|error|problema|riesgo|peligro|bloqueado|inconsisten|no est[aá] disponible|precauci[oó]n|preocup)\b", re.I), 5),
    ("disappointed", re.compile(r"\b(no funcion[oó]|resultado insuficiente|no era lo esperado|no sali[oó] como|decepcionante)\b", re.I), 4),
    ("triumphant", re.compile(r"\b(objetivo conseguido|lo logramos|completado con [eé]xito|todo funciona|pruebas superadas|resultado final correcto|misi[oó]n cumplida)\b", re.I), 6),
    ("surprised", re.compile(r"\b(sorpresa|inesperado|incre[ií]ble|no lo esperaba|revelaci[oó]n|descubrimiento inesperado)\b", re.I), 4),
    ("laughing", re.compile(r"\b(jajaja|ja,? ja|me hizo re[ií]r|qu[eé] gracioso|broma excelente)\b", re.I), 6),
    ("irritated", re.compile(r"\b(esto es frustrante|repetido error|fallo persistente|inaceptable|otra vez el mismo error)\b", re.I), 5),
    ("skeptical", re.compile(r"\b(no estoy convencido|no me convence|dudoso|poco fiable|sin evidencia|afirmaci[oó]n no demostrada)\b", re.I), 5),
    ("scheming", re.compile(r"\b(estrategia alternativa|segunda jugada|plan alternativo|varias jugadas|anticipar|tres pasos adelante)\b", re.I), 4),
    ("wink", re.compile(r"(?:;-\)|;\)|\b(gui[nñ]o|entre nosotros|peque[nñ]o secreto)\b)", re.I), 3),
    ("playful", re.compile(r"\b(acertijo|puzzle|juego|jugada|travieso|truco|desaf[ií]o|escenario|showrunner)\b", re.I), 3),
    ("curious", re.compile(r"\b(interesante|curioso|investiguemos|exploremos|pista|¿por qu[eé]|¿c[oó]mo|descubramos|me pregunto|veamos qué)\b", re.I), 2),
    ("smug", re.compile(r"\b(una soluci[oó]n elegante|he aqu[ií]|como hab[ií]a previsto|predecible|exactamente como plane[eé])\b", re.I), 3),
    ("happy", re.compile(r"\b(excelente|genial|fant[aá]stico|perfecto|bien hecho|muy bien|maravilloso|con gusto)\b", re.I), 4),
    ("confident", re.compile(r"\b(confirmado|verificado|comprobado|con certeza|la evidencia|resultado validado)\b", re.I), 3),
    ("thinking", re.compile(r"\b(analizando|evaluando|comparando|descomponiendo|planificando|revisando|calculando|arquitectura|primero debemos|paso siguiente)\b", re.I), 2),
    ("concerned", re.compile(r"\b(me siento mal|estoy triste|estoy frustrad[oa]|me frustra|me cuesta|no puedo|me sale mal|estoy agotad[oa]|me preocupa|estoy preocupado|me siento abrumad[oa])\b", re.I), 7),
    ("blushing", re.compile(r"\b(me halagas|qué lindo|que lindo|te aprecio|qué amable|que amable|un abrazo|gracias por estar)\b", re.I), 5),
    ("happy", re.compile(r"\b(me emociona|estoy emocionad[oa]|qué ilusión|que ilusion|me encanta|estoy feliz|qué alegría|que alegria)\b", re.I), 5),
    ("disappointed", re.compile(r"\b(estoy cansad[oa]|qué aburrido|que aburrido|me decepciona|estoy desanimad[oa])\b", re.I), 4),
    ("curious", re.compile(r"\b(no entiendo|no lo entiendo|qué significa|que significa|cómo funciona|como funciona|por qué ocurre|por que ocurre)\b", re.I), 3),
    ("confident", re.compile(r"\b(al fin|por fin|menos mal|ya funciona|lo conseguimos|funcionó correctamente)\b", re.I), 4),
    ("playful", re.compile(r"\b(juguemos|te reto|vamos a jugar|buen chiste|qué travesura|que travesura)\b", re.I), 4),
    ("irritated", re.compile(r"\b(me estás hartando|me estas hartando|esto me enfada|qué fastidio|que fastidio)\b", re.I), 5),
    ("happy", re.compile(r"\b(qué buena noticia|buenas noticias|me alegra|qué bien|felicidades|enhorabuena|great news|good news)\b", re.I), 5),
    ("surprised", re.compile(r"\b(no lo sabía|no tenía idea|vaya|qué sorpresa|had no idea|no idea)\b", re.I), 4),
    ("curious", re.compile(r"\b(cuéntame más|cuentame mas|profundiza|explícame mejor|tell me more|go on)\b", re.I), 4),
    ("thinking", re.compile(r"\b(déjame pensar|pensándolo bien|por un lado|let me think|on the other hand)\b", re.I), 4),
    ("concerned", re.compile(r"\b(ten cuidado|ojo con|lamentablemente|por desgracia|unfortunately|be careful)\b", re.I), 5),
    ("confident", re.compile(r"\b(sin duda|por supuesto|claro que sí|of course|definitely)\b", re.I), 4),
    ("disappointed", re.compile(r"\b(qué lástima|que lastima|una pena|qué mal|too bad)\b", re.I), 4),
    ("concerned", re.compile(r"\b(me siento mal|estoy triste|estoy frustrad[oa]|me preocupa|estoy agotad[oa])\b", re.I), 12),
    ("laughing", re.compile(r"\b(jajaja|jeje|me hizo re[ií]r|qué gracioso|que gracioso)\b", re.I), 8),
    ("blushing", re.compile(r"\b(gracias|te felicito|buen trabajo|excelente trabajo|eres genial)\b", re.I), 6),
)

_POSITIVE_RE = re.compile(
    r"\b(genial|excelente|fantástico|increíble|perfecto|maravilloso|feliz|alegría|encanta|gracias|felicidades|enhorabuena|victoria|brillante|logramos|éxito|orgulloso|orgullosa)\b",
    re.IGNORECASE,
)
_NEGATIVE_RE = re.compile(
    r"\b(error|problema|riesgo|peligro|fallo|frustrad[oa]|triste|mal|enfadad[oa]|enojad[oa]|odio|miedo|preocupad[oa]|cansad[oa]|aburrido|decepcion)\w*\b",
    re.IGNORECASE,
)
_ANGRY_RE = re.compile(
    r"\b(enfadad[oa]|enojad[oa]|harto|odio|frustrad[oa]|no funciona|esto no funciona)\b", re.IGNORECASE
)
_CELEBRATE_RE = re.compile(
    r"\b(genial|excelente|fantástico|increíble|felicidades|gracias|logramos|ganamos|enhorabuena)\b",
    re.IGNORECASE,
)

# Prosody per face state (rate/pitch), mirroring emotion_voice.js prosody.
_PROSODY: dict[str, dict[str, float]] = {
    "neutral": {"rate": 0.98, "pitch": 1.00},
    "curious": {"rate": 1.01, "pitch": 1.07},
    "happy": {"rate": 1.08, "pitch": 1.12},
    "playful": {"rate": 1.03, "pitch": 1.10},
    "confident": {"rate": 0.94, "pitch": 0.94},
    "concerned": {"rate": 0.91, "pitch": 0.93},
    "blushing": {"rate": 0.93, "pitch": 1.00},
    "laughing": {"rate": 1.06, "pitch": 1.10},
    "surprised": {"rate": 1.05, "pitch": 1.10},
    "triumphant": {"rate": 1.04, "pitch": 1.06},
    "thinking": {"rate": 0.95, "pitch": 0.98},
    "clenched": {"rate": 0.93, "pitch": 0.92},
    "disappointed": {"rate": 0.92, "pitch": 0.95},
    "skeptical": {"rate": 0.95, "pitch": 0.96},
}
_TONE_FOR_FACE: dict[str, str] = {
    "concerned": "empática", "clenched": "empática y calmada",
    "happy": "alegre y cálida", "laughing": "juguetona", "triumphant": "entusiasta",
    "blushing": "cálida", "curious": "explicativa", "thinking": "reflexiva",
    "confident": "segura", "proud": "segura", "smug": "segura y elegante",
    "surprised": "sorprendida y entusiasta", "skeptical": "prudente",
    "playful": "juguetona", "disappointed": "empática", "irritated": "calmada y firme",
    "neutral": "neutra",
}
_TIE_ORDER = (
    "concerned", "clenched", "skeptical", "thinking", "curious", "happy",
    "playful", "laughing", "blushing", "confident", "triumphant", "surprised",
    "disappointed", "irritated", "proud", "shocked", "smug", "scheming",
    "wink", "insane", "maniacal", "narcissistic", "sadistic",
)


def _str_arg(args: dict[str, Any], key: str, limit: int) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"«{key}» debe ser texto no vacío de hasta {limit} caracteres.")
    return value


def _delivery(text: str) -> dict[str, Any]:
    letters = len(_LETTERS_RE.findall(text))
    uppers = len(_UPPERS_RE.findall(text))
    ratio = (uppers / letters) if letters else 0.0
    emoji: dict[str, bool] = {}
    for name, symbols in _EMOJI_GROUPS:
        emoji[name] = any(sym in text for sym in symbols)
    return {
        "letters": letters,
        "caps_ratio": round(ratio, 2),
        "shouting": letters >= 8 and ratio >= 0.55,
        "exclamations": text.count("!") + text.count("¡"),
        "questions": text.count("?") + text.count("¿"),
        "urgent": bool(_URGENT_RE.search(text)),
        "ellipsis": bool(_ELLIPSIS_RE.search(text)),
        "emoji": emoji,
    }


def _analyze(text: str) -> dict[str, Any]:
    """Lexicon + delivery analysis mirroring JS requestEmotion()."""
    raw = text[:_MAX_TEXT]
    delivery = _delivery(raw)
    source = _NEGATION_GUARD_RE.sub(" ", raw)
    lex_scores: dict[str, int] = {}
    for name, pattern, weight in _LEXICON:
        if pattern.search(source):
            lex_scores[name] = lex_scores.get(name, 0) + weight
    base = "neutral"
    if lex_scores:
        base = sorted(
            lex_scores.items(),
            key=lambda kv: (-kv[1], _TIE_ORDER.index(kv[0]) if kv[0] in _TIE_ORDER else 99),
        )[0][0]
    scores: dict[str, int] = {}
    if base != "neutral":
        scores[base] = 10

    def add(name: str, weight: int) -> None:
        scores[name] = scores.get(name, 0) + weight

    if delivery["shouting"]:
        add("concerned", 6)
        if _ANGRY_RE.search(raw):
            add("clenched", 12)
        elif _CELEBRATE_RE.search(raw):
            add("triumphant", 9)
            add("concerned", -4)
    if delivery["exclamations"] >= 3:
        add("surprised", 4)
    elif delivery["exclamations"] == 2:
        add("happy", 4)
    elif delivery["exclamations"] == 1:
        add("happy", 2)
    if re.search(r"\?{2,}", raw):
        add("surprised", 5)
    emoji = delivery["emoji"]
    if emoji["laughing"]:
        add("laughing", 10)
    if emoji["happy"]:
        add("happy", 8)
    if emoji["love"]:
        add("blushing", 8)
    if emoji["sad"]:
        add("concerned", 10)
    if emoji["angry"]:
        add("clenched", 10)
    if emoji["surprised"]:
        add("surprised", 8)
    if delivery["urgent"]:
        add("concerned", 8 if delivery["shouting"] else 5)
    if delivery["ellipsis"] and base == "neutral":
        add("thinking", 4)

    cues: list[str] = []
    if delivery["shouting"]:
        cues.append("EN MAYÚSCULAS")
    if delivery["exclamations"] >= 2:
        cues.append("EXCLAMACIONES")
    if delivery["questions"] >= 2:
        cues.append("PREGUNTAS INSISTENTES")
    if delivery["urgent"]:
        cues.append("URGENCIA")
    if emoji["happy"] or emoji["laughing"]:
        cues.append("EMOJI ALEGRE")
    if emoji["sad"]:
        cues.append("EMOJI TRISTE")
    if emoji["angry"]:
        cues.append("EMOJI DE ENOJO")
    if delivery["ellipsis"]:
        cues.append("PUNTOS SUSPENSIVOS")

    emotion, intensity = "neutral", 0
    if scores:
        winner, best = sorted(
            scores.items(),
            key=lambda kv: (-kv[1], _TIE_ORDER.index(kv[0]) if kv[0] in _TIE_ORDER else 99),
        )[0]
        if best > 0:
            emotion = winner
            intensity = max(5, min(100, round(best * 6)))
    pos_hits = len(_POSITIVE_RE.findall(raw))
    neg_hits = len(_NEGATIVE_RE.findall(raw))
    total_hits = pos_hits + neg_hits
    polarity = round((pos_hits - neg_hits) / total_hits, 2) if total_hits else 0.0
    return {
        "emotion": emotion,
        "intensity": intensity,
        "polarity": polarity,
        "delivery": delivery,
        "cues": cues,
        "lexicon_top": base,
        "scores": dict(sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:5]),
    }


# -------------------------------------------------------------- emotion_analyze

def emotion_analyze(args: dict[str, Any]) -> dict[str, Any]:
    """Emotion + delivery of a text, with suggested face, tone and prosody."""
    text = _str_arg(args, "text", _MAX_TEXT)
    result = _analyze(text)
    face = result["emotion"]
    return {
        "emotion": face,
        "intensity": result["intensity"],
        "polarity": result["polarity"],
        "delivery": result["delivery"],
        "cues": result["cues"],
        "label": ("SEGÚN TU TONO · " + " · ".join(result["cues"])) if result["cues"] else "SEGÚN EL CONTENIDO",
        "suggested_face": face,
        "suggested_tone": _TONE_FOR_FACE.get(face, "neutra"),
        "prosody": dict(_PROSODY.get(face, _PROSODY["neutral"])),
        "lexicon_top": result["lexicon_top"],
        "scores": result["scores"],
        "words": len(text.split()),
    }


# ------------------------------------------------------------------ tone_rewrite

_TONES = ("formal", "friendly", "urgent", "empathetic", "confident", "playful", "concise")
_GREETING_RE = re.compile(r"\b(hola|buenos días|buenas tardes|buenas noches|estimad[oa])\b", re.IGNORECASE)
_HEDGES: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (r"\bquizás\s*", r"\btal vez\s*", r"\bcreo que\s*", r"\bme parece que\s*",
              r"\bsupongo que\s*", r"\bno sé si\s*")
)
_FILLERS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (r"\bbásicamente\b\s*", r"\brealmente\s+", r"\ben realidad\s+",
              r"\bde hecho\s*,?\s*", r"\bo sea\s*,?\s*", r"\bbueno\s*,\s*", r"\bpues\s*,\s*")
)


def _deshout(text: str, changes: list[str]) -> str:
    if not _delivery(text)["shouting"]:
        return text
    lowered = text.lower()
    fixed = re.sub(
        r"(^|[.!?¡¿]\s*)([a-záéíóúüñ])",
        lambda m: m.group(1) + m.group(2).upper(),
        lowered,
    )
    changes.append("Mayúsculas de énfasis llevadas a capitalización normal.")
    return fixed


def _single_marks(text: str) -> str:
    text = re.sub(r"!{2,}", "!", text)
    return re.sub(r"\?{2,}", "?", text)


def _ensure_end(text: str, mark: str = ".") -> str:
    text = text.rstrip()
    if text and text[-1] not in ".!?…":
        text += mark
    return text


def _capitalize_first(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def tone_rewrite(args: dict[str, Any]) -> dict[str, Any]:
    """Deterministic rule-based rewrite of a text into a chosen tone."""
    original = _str_arg(args, "text", _MAX_REWRITE)
    tone_raw = args.get("tone")
    tone = str(tone_raw or "").strip().lower()
    if tone not in _TONES:
        raise ValueError(f"«tone» debe ser uno de: {', '.join(_TONES)}.")
    text = original.strip()
    changes: list[str] = []
    lower = text.lower()

    if tone == "formal":
        text = _deshout(text, changes)
        text = _single_marks(text.replace("¡", "").replace("!", "."))
        if not _GREETING_RE.search(text):
            text = "Buenos días. " + _capitalize_first(text)
            changes.append("Saludo formal añadido al inicio.")
        text = _ensure_end(text, ".")
        if "quedo atento" not in text.lower():
            text += " Quedo atento a su respuesta."
            changes.append("Cierre formal añadido.")
    elif tone == "friendly":
        text = _deshout(text, changes)
        text = _single_marks(text)
        if not re.search(r"¡hola\b", text, re.IGNORECASE):
            text = "¡Hola! " + text[:1].lower() + text[1:]
            changes.append("Saludo cordial añadido al inicio.")
        if "!" not in text:
            text = _ensure_end(text.rstrip("."), "!")
            changes.append("Cierre con una sola exclamación amable.")
    elif tone == "urgent":
        text = _deshout(text, changes)
        text = _single_marks(text)
        if not text.lower().startswith("urgente:"):
            text = "URGENTE: " + text[:1].upper() + text[1:]
            changes.append("Marcado URGENTE al inicio.")
        if text.rstrip().endswith("."):
            text = text.rstrip()[:-1] + "!"
            changes.append("Cierre marcado con exclamación.")
        elif not text.rstrip().endswith(("!", "?")):
            text = _ensure_end(text, "!")
            changes.append("Cierre marcado con exclamación.")
    elif tone == "empathetic":
        text = _deshout(text, changes)
        text = _single_marks(text)
        if "entiendo" not in lower:
            text = "Entiendo que esto puede ser difícil. " + _capitalize_first(text)
            changes.append("Apertura empática añadida.")
        text = _ensure_end(text, ".")
        if "estoy contigo" not in text.lower():
            text += " Estoy contigo en esto."
            changes.append("Cierre de acompañamiento añadido.")
    elif tone == "confident":
        removed_any = False
        for pattern in _HEDGES:
            text, removed = pattern.subn("", text)
            removed_any = removed_any or bool(removed)
        if removed_any:
            changes.append("Muletillas de duda eliminadas (quizás/tal vez/creo que…).")
        text = _deshout(text, changes)
        text = _single_marks(text)
        text = _capitalize_first(text.strip())
        text = _ensure_end(text, ".")
    elif tone == "playful":
        text = _deshout(text, changes)
        text = _single_marks(text)
        if "!" not in text:
            text = _ensure_end(text.rstrip("."), "!")
            changes.append("Cierre con energía añadido.")
        if "energía" not in text.lower() and "energia" not in text.lower():
            text += " ¡Vamos con energía!"
            changes.append("Remate juguetón añadido.")
    elif tone == "concise":
        removed_any = False
        for pattern in _FILLERS:
            text, removed = pattern.subn("", text)
            removed_any = removed_any or bool(removed)
        if removed_any:
            changes.append("Muletillas eliminadas (básicamente/de hecho/o sea…).")
        text = _deshout(text, changes)
        text = _single_marks(text.replace("¡", "").replace("!", "."))
        text = _ensure_end(text, ".")

    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    text = re.sub(r"\s+([.!?])", r"\1", text)
    old_len = len(original.strip())
    new_len = len(text)
    return {
        "tone": tone,
        "rewritten": text,
        "changes": changes,
        "original_chars": old_len,
        "rewritten_chars": new_len,
        "length_change_pct": round((new_len - old_len) / max(1, old_len) * 100, 1),
    }


# ----------------------------------------------------------------- speech_script

_SENTENCE_RE = re.compile(r"[^.!?…]+(?:[.!?…]+[\"')\]]*)?")


def _pause_after(sentence: str) -> int:
    if sentence.endswith("…") or sentence.endswith("..."):
        return 800
    if sentence.endswith("!"):
        return 650
    if sentence.endswith("?"):
        return 550
    if sentence.endswith("."):
        return 450
    return 300


def speech_script(args: dict[str, Any]) -> dict[str, Any]:
    """Speakable script: per-sentence emotion, estimated seconds and pause."""
    text = _str_arg(args, "text", _MAX_TEXT)
    wpm_raw = args.get("words_per_minute", args.get("wpm", 150))
    try:
        wpm = int(float(wpm_raw))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise ValueError("«words_per_minute» debe ser un entero entre 60 y 300.") from None
    if not 60 <= wpm <= 300:
        raise ValueError("«words_per_minute» debe ser un entero entre 60 y 300.")
    sentences = [s.strip() for s in _SENTENCE_RE.findall(text)]
    sentences = [s for s in sentences if s]
    if not sentences:
        sentences = [text.strip()]
    kept = sentences[:_MAX_SENTENCES]
    rows: list[dict[str, Any]] = []
    total_words = 0
    total_seconds = 0.0
    for i, sentence in enumerate(kept, start=1):
        analysis = _analyze(sentence)
        words = len(sentence.split())
        seconds = round(words / wpm * 60, 1)
        pause = _pause_after(sentence)
        total_words += words
        total_seconds += seconds + pause / 1000.0
        rows.append({
            "index": i,
            "text": sentence,
            "emotion": analysis["emotion"],
            "intensity": analysis["intensity"],
            "words": words,
            "seconds": seconds,
            "pause_after_ms": pause,
        })
    return {
        "words_per_minute": wpm,
        "sentence_count": len(kept),
        "omitted_sentences": len(sentences) - len(kept),
        "word_count": total_words,
        "total_seconds": round(total_seconds, 1),
        "sentences": rows,
    }


V22_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("emotion_analyze", "Analizador de emoción y tono", "Comunicación",
     "Lee qué emoción trae un texto y cómo viene dicho (mayúsculas, exclamaciones, emoji, urgencia): emoción dominante estilo cara del Showrunner, intensidad, polaridad, claves de entrega y expresión, tono y prosodia sugeridos.",
     {"text": "¡Estoy muy feliz, lo logramos! 😊"}, emotion_analyze),
    ("tone_rewrite", "Reescritor de tono", "Texto",
     "Reescribe un texto en un tono elegido (formal, amable, urgente, empático, seguro, juguetón o conciso) con reglas deterministas y sin modelo: devuelve el texto reescrito y la lista exacta de cambios aplicados.",
     {"text": "hola, quizás puedas mirar esto?? gracias!!!", "tone": "empathetic"}, tone_rewrite),
    ("speech_script", "Guion de voz por frases", "Comunicación",
     "Convierte un texto en un guion hablable: frase a frase asigna emoción (estilo de la cara), duración estimada según palabras por minuto y pausa sugerida tras cada signo, con totales de lectura.",
     {"text": "¡Qué alegría, todo salió bien! Esto es un análisis tranquilo y paso a paso. ¿Seguimos?", "words_per_minute": 150},
     speech_script),
)
