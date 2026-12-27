"""Degradación elegante sin modelo: respuestas locales deterministas.

Cuando el proveedor LLM no responde (Ollama apagado, URL incorrecta o
entornos sin modelo como una vista previa), JARVIS-H no debe limitarse a
mostrar un error técnico: debe seguir siendo útil. Este módulo responde
sin red ni modelo los casos simples y frecuentes —saludos, identidad,
capacidades, hora/fecha, aritmética acotada, agradecimientos y estado— y
para el resto ofrece una guía accionable para reactivar el modelo.

Es puro y acotado: normaliza acentos, solo acepta saludos breves como
saludo completo, y la aritmética se evalúa con un AST con operadores y
funciones permitidas (sin eval/exec). Nunca finge conversación abierta:
si no reconoce la intención devuelve None y el gestor muestra la guía
de reconexión.
"""
from __future__ import annotations

import ast
import math
import re
import unicodedata
from datetime import datetime

_MAX_MESSAGE = 600
_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
           "agosto", "septiembre", "octubre", "noviembre", "diciembre")

_MODO_LOCAL = ("Ahora mismo estoy en modo local: mi modelo de lenguaje "
               "(Ollama) no responde desde aquí, así que te contesto lo "
               "básico sin él. En tu PC, con Ollama abierto, converso de todo.")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = plain.lower().strip()
    cleaned = re.sub(r"[¿¡!?]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" ")


def _bounded(message: str) -> str:
    return message.strip()[:_MAX_MESSAGE] if isinstance(message, str) else ""


# ------------------------------------------------------------------- arithmetic

_MATH_CHARS_RE = re.compile(r"[0-9\s+\-*/().,%a-z]+")
_MATH_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max, "pow": pow}
_MATH_NAMES = {"pi": math.pi, "e": math.e}
_MATH_OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
             ast.USub, ast.UAdd)


def _eval_math(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _eval_math(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and isinstance(node.op, _MATH_OPS):
        left, right = _eval_math(node.left), _eval_math(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        return left ** right
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _MATH_FUNCS and not node.keywords:
        args = [_eval_math(arg) for arg in node.args]
        result = _MATH_FUNCS[node.func.id](*args)
        return float(result)
    if isinstance(node, ast.Name) and node.id in _MATH_NAMES:
        return float(_MATH_NAMES[node.id])
    raise ValueError("Expresión no permitida")


def _format_number(value: float) -> str:
    if not math.isfinite(value) or abs(value) >= 1e15:
        raise ValueError("Resultado fuera de rango")
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _try_arithmetic(normalized: str) -> str | None:
    text = normalized
    for prefix in ("cuanto es ", "cuanto da ", "calcula ", "calcular ", "resuelve ",
                   "dime cuanto es ", "cual es el resultado de "):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    text = text.replace("×", "*").replace("÷", "/").replace("^", "**")
    match = _MATH_CHARS_RE.fullmatch(text)
    if not match:
        return None
    candidate = re.sub(r"(?<=\d),(?=\d)", ".", text)
    candidate = candidate.replace(" ", "")
    if not re.search(r"\d", candidate) or not re.search(r"[+\-*/%]", candidate):
        return None
    if len(candidate) > 80 or candidate.count("(") != candidate.count(")"):
        return None
    try:
        tree = ast.parse(candidate, mode="eval")
        result = _eval_math(tree)
        formatted = _format_number(result)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, SyntaxError, MemoryError):
        return None
    pretty = candidate.replace("**", "^").replace("*", "×").replace("/","÷")
    return f"{pretty} = {formatted}."


# ---------------------------------------------------------------------- intents

_GREETING_RE = re.compile(
    r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|hello|hi)"
    r"(\s*,?\s+jarvis)?(\s*,?\s*(que tal|como estas|como estas hoy))?[. ]*$")


def _greeting_reply(hour: int) -> str:
    if 6 <= hour < 13:
        opening = "¡Buenos días!"
    elif 13 <= hour < 21:
        opening = "¡Buenas tardes!"
    else:
        opening = "¡Buenas noches!"
    return (f"{opening} Soy JARVIS-H. {_MODO_LOCAL} "
            "¿En qué te ayudo? Puedo darte la hora, hacer cálculos simples "
            "y mostrarte mis herramientas locales mientras tanto.")


def offline_response(message: str, *, model_name: str = "llama3:8b") -> str | None:
    """Respuesta local sin modelo para intenciones simples; None si no aplica."""
    raw = _bounded(message)
    if not raw:
        return None
    text = _normalize(raw)
    now = datetime.now()

    arithmetic = _try_arithmetic(text)
    if arithmetic:
        return arithmetic

    if re.fullmatch(r"que hora es.*|dime la hora.*|la hora actual.*", text):
        return f"Son las {now:%H:%M} ({now:%d/%m/%Y})."
    if re.search(r"\b(fecha de hoy|que dia es hoy|dia es hoy|fecha actual)\b", text):
        return (f"Hoy es { _WEEKDAYS[now.weekday()]} {now.day} de "
                f"{_MONTHS[now.month - 1]} de {now.year}.")

    if _GREETING_RE.match(text):
        return _greeting_reply(now.hour)

    if re.fullmatch(r"(como estas|que tal|como te va)(\s+hoy)?[?! ]*", text):
        return ("Bien, gracias — en modo local y listo. "
                + _MODO_LOCAL +
                " ¿Qué necesitas?")

    if re.search(r"\b(estas ahi|sigues ahi|funcionas|me escuchas|respondes)\b", text) \
            or "ollama" in text or "sin conexion" in text or "no respondes" in text:
        return ("Estoy aquí, en modo local: la interfaz y mis herramientas "
                "siguen activas, pero mi modelo de lenguaje no responde "
                "ahora. " + _connection_steps(model_name))

    if re.search(r"quien eres|tu nombre|c[oó]mo te llamas|eres (una )?(ia|humano|robot|persona)|que eres", text):
        return ("Soy JARVIS-H, tu agente IA local: una aplicación que "
                "conversa, usa herramientas locales y recuerda contexto "
                "en este equipo. No soy una persona ni tengo conciencia; "
                "mi calidad de conversación depende del modelo que "
                "configures (por defecto, Ollama en tu PC).")

    if re.search(r"que puedes hacer|que sabes hacer|ayuda|comandos|herramientas|que haces", text):
        return ("Puedo ayudarte en dos niveles:\n"
                "- Conversación completa con mi modelo de lenguaje: "
                "preguntas, textos, código, planes y análisis (requiere "
                "Ollama abierto con el modelo descargado).\n"
                "- Herramientas locales del panel, sin modelo: las 186 "
                "habilidades del catálogo (cálculos, fechas, texto, "
                "archivos del proyecto…) se ejecutan desde la interfaz.\n"
                "Ahora mismo, sin modelo, también puedo saludarte, decirte "
                "la hora/la fecha y resolver cálculos simples: prueba "
                "«¿cuánto es 6 × 7?» o «¿qué hora es?».")

    if re.fullmatch(r"(gracias|muchas gracias|genial|perfecto|excelente)[.! ]*", text):
        return "De nada. Aquí estoy para lo que necesites."

    if re.fullmatch(r"(adios|chao|hasta luego|nos vemos|bye)([.! ]*jarvis)?[.! ]*", text):
        return "¡Hasta luego! Cuando quieras seguimos — con Ollama abierto, además, conversando de todo."

    if re.fullmatch(r"(prueba|test|estas|hola\?)[?! ]*", text):
        return ("Aquí estoy: te leo bien. " + _MODO_LOCAL +
                " Escríbeme qué necesitas.")
    return None


def _connection_steps(model_name: str) -> str:
    model = str(model_name or "llama3:8b").strip() or "llama3:8b"
    return (
        "Para activar la conversación completa:\n"
        "1. Abre Ollama en tu PC (o ejecútalo con `ollama serve`).\n"
        f"2. Descarga el modelo si falta: `ollama pull {model}`.\n"
        "3. Comprueba el enlace con `python main.py --doctor --llm`.\n"
        "Si usas otro proveedor, revisa `JARVIS_LLM_BASE_URL` en tu `.env`. "
        "Mientras tanto sigo en modo local para lo básico y las herramientas del panel."
    )


def unavailable_message(model_name: str = "llama3:8b", base_url: str = "") -> str:
    """Guía de reconexión sin jerga técnica.

    Conserva el prefijo histórico «No pude conectar con el motor
    lingüístico» porque la planificación, la revisión y el backend lo
    usan para detectar respuestas de proveedor caído; lo que cambia es
    el resto: pasos accionables en vez del nombre de la excepción.
    """
    return ("No pude conectar con el motor lingüístico. "
            "Sigo operativo en modo local para lo básico (saludos, hora, "
            "cálculos simples y las herramientas del panel), pero la "
            "conversación completa necesita el modelo. "
            + _connection_steps(model_name))
