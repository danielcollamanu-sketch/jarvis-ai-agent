"""Expansion toolset (v12): 41 new deterministic, side-effect-free skills.

Every executor takes the args dict, returns a JSON-native dict and raises
ValueError on invalid input (SkillRegistry.run wraps errors). Inputs are
bounded well below the registry's 24 KB payload cap; outputs are capped
lists with explicit counts. Nothing here touches the filesystem, network
or processes; seeded randomness is only used when a seed is supplied.
"""
from __future__ import annotations

import ast
import base64
import html as _html
import ipaddress
import json
import math
import re
import statistics
import sys
import threading
from collections import Counter
import unicodedata
import urllib.parse
import zlib
from datetime import date, datetime, timedelta
from typing import Any

_MAX_TEXT = 20_000


def _text(args: dict[str, Any], key: str, limit: int = _MAX_TEXT, default: str = "") -> str:
    value = args.get(key, default)
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"El campo «{key}» debe ser texto de hasta {limit} caracteres.")
    return value


def _number(args: dict[str, Any], key: str) -> float:
    value = args.get(key)
    if isinstance(value, bool) or value is None:
        raise ValueError(f"El campo «{key}» debe ser un número.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"El campo «{key}» debe ser un número.") from None
    if not math.isfinite(number):
        raise ValueError(f"El campo «{key}» debe ser un número finito.")
    return number


def _integer(args: dict[str, Any], key: str, default: int | None = None) -> int:
    value = args.get(key, default)
    if value is None:
        raise ValueError(f"Falta el campo entero «{key}».")
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"El campo «{key}» debe ser un entero.") from None


def _round(value: float, digits: int = 4) -> float:
    return round(float(value), digits)

# --------------------------------------------------------------- regex safety
# Shared ReDoS guard (lifted from registry._regex_extract, which pioneered
# it): nested/repeated quantified groups, ambiguous repeats, quantified
# alternations and backreferences can trigger catastrophic backtracking.
_NESTED_REPEAT_RE = re.compile(r"\([^)]*(?:[+*]|\{\d+(?:,\d*)?\})[^)]*\)(?:[+*]|\{\d+(?:,\d*)?\})")
_AMBIGUOUS_REPEAT_RE = re.compile(r"(?:\.\*|\.\+|\[[^\]]+\][+*]){2,}")
_QUANTIFIED_ALTERNATION_RE = re.compile(r"\((?:\?:)?[^()]*\|[^()]*\)(?:[+*]|\{\d+(?:,\d*)?\})")
_BACKREFERENCE_RE = re.compile(r"\\[1-9]")

_RISKY_PATTERN_MSG = (
    "El patrón usa una construcción potencialmente costosa "
    "(cuantificadores anidados, alternancia cuantificada o backreferences); simplifícalo."
)


def pattern_is_risky(pattern: str) -> bool:
    """True when a user pattern could backtrack catastrophically."""
    return bool(
        _NESTED_REPEAT_RE.search(pattern)
        or _AMBIGUOUS_REPEAT_RE.search(pattern)
        or _QUANTIFIED_ALTERNATION_RE.search(pattern)
        or _BACKREFERENCE_RE.search(pattern)
    )


def assert_pattern_safe(pattern: str) -> None:
    if pattern_is_risky(pattern):
        raise ValueError(_RISKY_PATTERN_MSG)


def run_bounded(fn: Any, timeout: float = 3.0) -> Any:
    """Run fn() in a daemon thread; raise ValueError if it overruns timeout.

    The stdlib regex engine has no native timeout; a hung worker keeps
    burning CPU in the background (daemon) but the calling request returns
    promptly. The heuristic guard above rejects the classic catastrophic
    shapes before execution ever starts.
    """
    box: dict[str, Any] = {}

    def _target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # re-raised in the calling thread below
            box["error"] = exc

    worker = threading.Thread(target=_target, daemon=True, name="jarvis-bounded-regex")
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise ValueError("La evaluación superó el tiempo límite; simplifica el patrón.")
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _strip_accents(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", text)
                   if unicodedata.category(ch) != "Mn")


# ------------------------------------------------------------------- texto

def text_transform(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    if not text:
        raise ValueError("No se recibió texto para transformar.")
    mode = str(args.get("mode") or "reverse").strip().lower()
    if mode == "reverse":
        result = text[::-1]
    elif mode == "reverse_words":
        result = " ".join(text.split()[::-1])
    elif mode == "rot13":
        result = text.translate(str.maketrans(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
            "NOPQRSTUVWXYZABCDEFGHIJKLMnopqrstuvwxyzabcdefghijklm"))
    elif mode == "caesar":
        shift = _integer(args, "shift", 3) % 26
        table = str.maketrans(
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
            "".join(chr((ord(c) - 65 + shift) % 26 + 65) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
            + "".join(chr((ord(c) - 97 + shift) % 26 + 97) for c in "abcdefghijklmnopqrstuvwxyz"))
        result = text.translate(table)
    elif mode == "swap_case":
        result = text.swapcase()
    elif mode == "remove_accents":
        result = _strip_accents(text)
    else:
        raise ValueError("Modo no soportado: reverse, reverse_words, rot13, caesar, swap_case, remove_accents.")
    return {"mode": mode, "result": result, "chars_in": len(text), "chars_out": len(result)}


_MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.",
    "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.",
    "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-",
    "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....",
    "7": "--...", "8": "---..", "9": "----.", "0": "-----",
    ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "!": "-.-.--",
    "/": "-..-.", "(": "-.--.", ")": "-.--.-", "-": "-....-", "=": "-...-",
}
_MORSE_REV = {v: k for k, v in _MORSE.items()}


def morse_codec(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        words: list[str] = []
        for word in text.upper().split():
            codes = []
            for ch in word:
                if ch not in _MORSE:
                    raise ValueError(f"Carácter sin código Morse: {ch!r}.")
                codes.append(_MORSE[ch])
            words.append(" ".join(codes))
        return {"mode": mode, "result": " / ".join(words)}
    if mode == "decode":
        out_words: list[str] = []
        for word in re.split(r"\s*/\s*|\s{2,}", text.strip()):
            if not word:
                continue
            letters = []
            for token in word.split():
                if token not in _MORSE_REV:
                    raise ValueError(f"Código Morse no reconocido: {token!r}.")
                letters.append(_MORSE_REV[token])
            out_words.append("".join(letters))
        return {"mode": mode, "result": " ".join(out_words)}
    raise ValueError("Modo no soportado: encode o decode.")


_ROMAN_TABLE = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
_ROMAN_RE = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")


def roman_numerals(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "to_roman").strip().lower()
    if mode == "to_roman":
        number = _integer(args, "value")
        if not 1 <= number <= 3999:
            raise ValueError("El número debe estar entre 1 y 3999.")
        out: list[str] = []
        remaining = number
        for value, symbol in _ROMAN_TABLE:
            while remaining >= value:
                out.append(symbol)
                remaining -= value
        return {"mode": mode, "value": number, "result": "".join(out)}
    if mode == "from_roman":
        roman = _text(args, "value", 32).strip().upper()
        if not roman or not _ROMAN_RE.fullmatch(roman):
            raise ValueError(f"Número romano no válido: {roman!r}.")
        total, index = 0, 0
        symbols = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
        while index < len(roman):
            current = symbols[roman[index]]
            nxt = symbols[roman[index + 1]] if index + 1 < len(roman) else 0
            total += -current if current < nxt else current
            index += 1
        return {"mode": mode, "roman": roman, "result": total}
    raise ValueError("Modo no soportado: to_roman o from_roman.")


_ES_UNITS = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
             "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete",
             "dieciocho", "diecinueve"]
_ES_TENS = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
_ES_HUNDREDS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos",
                "seiscientos", "setecientos", "ochocientos", "novecientos"]


def _es_under_1000(n: int) -> str:
    if n < 20:
        return _ES_UNITS[n]
    if n < 100:
        tens, unit = divmod(n, 10)
        if tens == 2:  # veintidós, veintitrés… (forma fusionada)
            fused = {1: "veintiuno", 2: "veintidós", 3: "veintitrés", 4: "veinticuatro",
                     5: "veinticinco", 6: "veintiséis", 7: "veintisiete", 8: "veintiocho", 9: "veintinueve"}
            return fused[unit] if unit else "veinte"
        return _ES_TENS[tens] + (f" y {_ES_UNITS[unit]}" if unit else "")
    hundreds, rest = divmod(n, 100)
    if hundreds == 1 and rest == 0:
        return "cien"
    return _ES_HUNDREDS[hundreds] + (f" {_es_under_1000(rest)}" if rest else "")


def _es_words(n: int) -> str:
    if n == 0:
        return "cero"
    parts: list[str] = []
    millions, rem = divmod(n, 1_000_000)
    thousands, units = divmod(rem, 1000)
    if millions:
        parts.append("un millón" if millions == 1 else f"{_es_under_1000(millions)} millones")
    if thousands:
        parts.append("mil" if thousands == 1 else f"{_es_under_1000(thousands)} mil")
    if units:
        parts.append(_es_under_1000(units))
    return " ".join(parts)


_EN_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
             "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
             "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _en_under_1000(n: int) -> str:
    if n < 20:
        return _EN_UNITS[n]
    if n < 100:
        tens, unit = divmod(n, 10)
        return _EN_TENS[tens] + (f"-{_EN_UNITS[unit]}" if unit else "")
    hundreds, rest = divmod(n, 100)
    return f"{_EN_UNITS[hundreds]} hundred" + (f" {_en_under_1000(rest)}" if rest else "")


def _en_words(n: int) -> str:
    if n == 0:
        return "zero"
    parts: list[str] = []
    millions, rem = divmod(n, 1_000_000)
    thousands, units = divmod(rem, 1000)
    if millions:
        parts.append(f"{_en_under_1000(millions)} million" + ("" if millions == 1 else "s"))
    if thousands:
        parts.append(f"{_en_under_1000(thousands)} thousand")
    if units:
        parts.append(_en_under_1000(units))
    return " ".join(parts)


def number_to_words(args: dict[str, Any]) -> dict[str, Any]:
    value = _number(args, "value")
    if value != int(value):
        raise ValueError("El valor debe ser un número entero.")
    number = int(value)
    if abs(number) > 999_999_999:
        raise ValueError("El valor debe estar entre -999999999 y 999999999.")
    language = str(args.get("language") or "es").strip().lower()
    if language not in {"es", "en"}:
        raise ValueError("Idioma no soportado: es o en.")
    sign_es, sign_en = ("menos " if number < 0 else ""), ("minus " if number < 0 else "")
    absolute = abs(number)
    result = (sign_es + _es_words(absolute)) if language == "es" else (sign_en + _en_words(absolute))
    return {"value": number, "language": language, "result": result}


_NATO = {c: w for c, w in zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India",
     "Juliett", "Kilo", "Lima", "Mike", "November", "Oscar", "Papa", "Quebec", "Romeo",
     "Sierra", "Tango", "Uniform", "Victor", "Whiskey", "X-ray", "Yankee", "Zulu"])}
_NATO.update({d: w for d, w in zip("0123456789",
             ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Niner"])})
_NATO_REV = {w.lower(): c for c, w in _NATO.items()}


def nato_phonetic(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        words = []
        for ch in text.upper():
            if ch == " ":
                continue
            if ch not in _NATO:
                raise ValueError(f"Carácter sin representación fonética: {ch!r}.")
            words.append(_NATO[ch])
        return {"mode": mode, "result": " ".join(words), "letters": len(words)}
    if mode == "decode":
        letters = []
        for token in re.split(r"[\s\-]+", text.strip()):
            if not token:
                continue
            key = token.lower()
            if key not in _NATO_REV:
                raise ValueError(f"Palabra fonética no reconocida: {token!r}.")
            letters.append(_NATO_REV[key])
        return {"mode": mode, "result": "".join(letters)}
    raise ValueError("Modo no soportado: encode o decode.")


_STOPWORDS = {
    "es": {"el", "la", "de", "que", "y", "en", "los", "del", "las", "un", "una", "por", "con",
           "no", "una", "su", "al", "es", "lo", "como", "más", "pero", "sus", "le", "ya", "o"},
    "en": {"the", "be", "to", "of", "and", "a", "in", "that", "it", "was", "for", "on", "are",
           "as", "with", "his", "they", "i", "at", "be", "this", "have", "from", "or", "one"},
    "pt": {"o", "a", "de", "e", "do", "da", "em", "um", "para", "é", "com", "não", "uma", "os",
           "no", "se", "na", "por", "mais", "as", "dos", "como", "mas", "foi", "ele"},
    "fr": {"le", "la", "de", "et", "à", "un", "il", "être", "et", "en", "avoir", "que", "se",
           "qui", "ce", "dans", "une", "sur", "plus", "pas", "ce", "pour", "au", "par"},
    "de": {"der", "die", "und", "in", "den", "von", "zu", "mit", "sich", "des", "auf", "für",
           "ist", "im", "dem", "nicht", "ein", "eine", "als", "auch", "es", "an", "werden"},
    "it": {"il", "di", "che", "e", "la", "per", "un", "una", "in", "con", "del", "sono", "le",
           "da", "si", "come", "gli", "anche", "ma", "non", "se", "più", "essere"},
}


def text_language_detect(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    if not text.strip():
        raise ValueError("No se recibió texto.")
    tokens = re.findall(r"[a-zà-ÿ']+", text.lower())
    if not tokens:
        raise ValueError("No se encontraron palabras analizables.")
    scores = {lang: sum(1 for tok in tokens if tok in words) for lang, words in _STOPWORDS.items()}
    ranking = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best_lang, best_hits = ranking[0]
    return {
        "language": best_lang if best_hits else None,
        "hits": best_hits,
        "tokens": len(tokens),
        "confidence": _round(best_hits / len(tokens), 3) if best_hits else 0.0,
        "ranking": [{"language": lang, "hits": hits} for lang, hits in ranking if hits],
    }


def sentence_stats(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    if not text.strip():
        raise ValueError("No se recibió texto.")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]
    words_per = [len(s.split()) for s in sentences]
    longest = max(sentences, key=len) if sentences else ""
    return {
        "sentences": len(sentences),
        "words": len(text.split()),
        "questions": text.count("?") + text.count("¿"),
        "exclamations": text.count("!") + text.count("¡"),
        "avg_words_per_sentence": _round(statistics.mean(words_per), 2) if words_per else 0,
        "min_words_per_sentence": min(words_per) if words_per else 0,
        "max_words_per_sentence": max(words_per) if words_per else 0,
        "chars": len(text),
        "longest_sentence_excerpt": longest[:200],
    }


_ACRONYM_SKIP = {"de", "del", "la", "el", "y", "e", "en", "a", "con", "por", "the", "of", "and", "to"}


def acronym_generator(args: dict[str, Any]) -> dict[str, Any]:
    phrase = _text(args, "text", 1000)
    skip_stopwords = bool(args.get("skip_stopwords", True))
    words = [w for w in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", phrase) if w]
    if not words:
        raise ValueError("No se encontraron palabras para formar el acrónimo.")
    used = [w for w in words if not (skip_stopwords and w.lower() in _ACRONYM_SKIP)] or words
    acronym = "".join(w[0].upper() for w in used)
    return {"acronym": acronym,
            "parts": [{"word": w, "letter": w[0].upper()} for w in used],
            "skipped": len(words) - len(used)}


def palindrome_anagram_check(args: dict[str, Any]) -> dict[str, Any]:
    text_a = _text(args, "text_a", 4000)
    text_b = _text(args, "text_b", 4000) if "text_b" in args else None

    def normalize(value: str) -> str:
        return "".join(ch for ch in _strip_accents(value).lower() if ch.isalnum())

    norm_a = normalize(text_a)
    if not norm_a:
        raise ValueError("El primer texto no contiene caracteres alfanuméricos.")
    result: dict[str, Any] = {
        "normalized_a": norm_a[:120],
        "is_palindrome": norm_a == norm_a[::-1],
        "is_pangram": set("abcdefghijklmnopqrstuvwxyz") <= set(
            ch for ch in _strip_accents(text_a).lower() if ch.isalpha()),
    }
    if text_b is not None:
        norm_b = normalize(text_b)
        result["normalized_b"] = norm_b[:120]
        result["are_anagrams"] = sorted(norm_a) == sorted(norm_b)
    return result


_LOREM_WORDS = (
    "tempor incididunt labore dolore magna aliqua enim minim veniam quis nostrud exercitation "
    "ullamco laboris nisi aliquip ex ea commodo consequat duis aute irure dolor reprehenderit "
    "voluptate velit esse cillum fugiat nulla pariatur excepteur sint occaecat cupidatat non "
    "proident sunt culpa qui officia deserunt mollit anim id est laborum lorem ipsum dolor sit "
    "amet consectetur adipiscing elit sed do eiusmod ut labore dolore magna aliqua"
).split()


def lorem_generator(args: dict[str, Any]) -> dict[str, Any]:
    import random as _random
    paragraphs = max(1, min(_integer(args, "paragraphs", 3), 20))
    sentences_per = max(1, min(_integer(args, "sentences_per_paragraph", 4), 20))
    seed = args.get("seed")
    rng = _random.Random(seed if isinstance(seed, int) else 42)
    out_paragraphs: list[str] = []
    for _ in range(paragraphs):
        sentences = []
        for _ in range(sentences_per):
            count = rng.randint(5, 15)
            words = [rng.choice(_LOREM_WORDS) for _ in range(count)]
            sentences.append(" ".join(words).capitalize() + ".")
        out_paragraphs.append(" ".join(sentences))
    return {"seed": seed if isinstance(seed, int) else 42,
            "paragraphs": out_paragraphs,
            "text": "\n\n".join(out_paragraphs)}


# ------------------------------------------------------------- codificación

def hex_codec(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        text = _text(args, "text")
        encoded = text.encode("utf-8").hex()
        if bool(args.get("spaces", False)):
            encoded = " ".join(encoded[i:i + 2] for i in range(0, len(encoded), 2))
        return {"mode": mode, "result": encoded}
    if mode == "decode":
        raw = re.sub(r"\s+", "", _text(args, "text", 40000))
        if len(raw) % 2 or not re.fullmatch(r"[0-9a-fA-F]*", raw):
            raise ValueError("La cadena hexadecimal no es válida.")
        try:
            return {"mode": mode, "result": bytes.fromhex(raw).decode("utf-8")}
        except UnicodeDecodeError:
            raise ValueError("Los bytes no forman texto UTF-8 válido.") from None
    raise ValueError("Modo no soportado: encode o decode.")


def url_codec(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        quote = urllib.parse.quote_plus if bool(args.get("plus", False)) else urllib.parse.quote
        return {"mode": mode, "result": quote(text, safe="")}
    if mode == "decode":
        return {"mode": mode, "result": urllib.parse.unquote_plus(text) if bool(args.get("plus", False)) else urllib.parse.unquote(text)}
    raise ValueError("Modo no soportado: encode o decode.")


def html_entity_codec(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    mode = str(args.get("mode") or "escape").strip().lower()
    if mode == "escape":
        return {"mode": mode, "result": _html.escape(text, quote=bool(args.get("quote", True)))}
    if mode == "unescape":
        return {"mode": mode, "result": _html.unescape(text)}
    raise ValueError("Modo no soportado: escape o unescape.")


def base32_codec(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "encode").strip().lower()
    if mode == "encode":
        return {"mode": mode, "result": base64.b32encode(_text(args, "text").encode("utf-8")).decode("ascii")}
    if mode == "decode":
        raw = re.sub(r"\s+", "", _text(args, "text")).upper()
        raw += "=" * ((-len(raw)) % 8)
        try:
            return {"mode": mode, "result": base64.b32decode(raw).decode("utf-8")}
        except (ValueError, UnicodeDecodeError):
            raise ValueError("La cadena Base32 no es válida o no es UTF-8.") from None
    raise ValueError("Modo no soportado: encode o decode.")


def crc32_text(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text")
    data = text.encode("utf-8")
    crc = zlib.crc32(data) & 0xFFFFFFFF
    adler = zlib.adler32(data) & 0xFFFFFFFF
    return {"chars": len(text), "bytes": len(data),
            "crc32_hex": f"{crc:08x}", "crc32_dec": crc,
            "adler32_hex": f"{adler:08x}", "adler32_dec": adler}


# ------------------------------------------------------------------- datos

def _parse_number_list(args: dict[str, Any], key: str = "values") -> list[float]:
    raw = args.get(key)
    if isinstance(raw, str):
        parts = [p.strip() for p in re.split(r"[,\s;]+", raw) if p.strip()]
        try:
            return [float(p) for p in parts]
        except ValueError:
            raise ValueError("La lista de valores contiene elementos no numéricos.") from None
    if isinstance(raw, list):
        values: list[float] = []
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise ValueError("La lista debe contener solo números.")
            values.append(float(item))
        return values
    raise ValueError(f"El campo «{key}» debe ser una lista de números o texto separado por comas.")


def list_stats(args: dict[str, Any]) -> dict[str, Any]:
    values = _parse_number_list(args)
    if not values:
        raise ValueError("No se recibieron valores numéricos.")
    if len(values) > 10000:
        raise ValueError("Máximo 10000 valores.")
    mean = statistics.mean(values)
    median = statistics.median(values)
    quantiles = statistics.quantiles(values, n=4, method="inclusive") if len(values) >= 2 else [values[0]] * 3
    q1, _, q3 = quantiles
    iqr = q3 - q1
    low_bound, high_bound = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers = [v for v in values if v < low_bound or v > high_bound]
    counts = statistics.mode(values) if values else None
    _freq = Counter(values)
    _max_freq = max(_freq.values()) if _freq else 0
    modes = sorted(v for v, c in _freq.items() if c == _max_freq) if values else []
    return {
        "count": len(values), "min": _round(min(values)), "max": _round(max(values)),
        "range": _round(max(values) - min(values)), "sum": _round(sum(values)),
        "mean": _round(mean), "median": _round(median), "modes": [_round(m) for m in modes[:10]],
        "population_variance": _round(statistics.pvariance(values)) if len(values) > 1 else 0,
        "population_stdev": _round(statistics.pstdev(values)) if len(values) > 1 else 0,
        "sample_stdev": _round(statistics.stdev(values)) if len(values) > 1 else None,
        "q1": _round(q1), "q3": _round(q3), "iqr": _round(iqr),
        "outliers_iqr": [_round(v) for v in outliers[:50]],
        "mode_single": _round(counts) if counts is not None else None,
    }


def percentage_calc(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "of").strip().lower()
    if mode == "of":
        percent = _number(args, "percent")
        value = _number(args, "value")
        return {"mode": mode, "result": _round(percent / 100 * value)}
    if mode == "change":
        start = _number(args, "from")
        end = _number(args, "to")
        if start == 0:
            raise ValueError("El valor inicial no puede ser cero para calcular el cambio porcentual.")
        return {"mode": mode, "absolute": _round(end - start), "percent": _round((end - start) / abs(start) * 100)}
    if mode == "margin":
        cost = _number(args, "cost")
        price = _number(args, "price")
        if price == 0:
            raise ValueError("El precio no puede ser cero.")
        return {"mode": mode, "profit": _round(price - cost), "margin_percent": _round((price - cost) / price * 100),
                "markup_percent": _round((price - cost) / cost * 100) if cost else None}
    if mode == "share":
        part = _number(args, "part")
        total = _number(args, "total")
        if total == 0:
            raise ValueError("El total no puede ser cero.")
        return {"mode": mode, "percent": _round(part / total * 100)}
    raise ValueError("Modo no soportado: of, change, margin, share.")


def number_format(args: dict[str, Any]) -> dict[str, Any]:
    value = _number(args, "value")
    decimals = max(0, min(_integer(args, "decimals", 2), 6))
    locale = str(args.get("locale") or "en-US").strip()
    thousands_sep = {"en-US": ",", "es-ES": ".", "de-DE": ".", "fr-FR": " "}.get(locale)
    decimal_sep = {"en-US": ".", "es-ES": ",", "de-DE": ",", "fr-FR": ","}.get(locale)
    if thousands_sep is None:
        raise ValueError("Locale no soportado: en-US, es-ES, de-DE, fr-FR.")
    rounded = f"{abs(value):.{decimals}f}"
    int_part, _, frac_part = rounded.partition(".")
    groups: list[str] = []
    while len(int_part) > 3:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    groups.append(int_part)
    formatted = thousands_sep.join(reversed(groups))
    if decimals:
        formatted += decimal_sep + frac_part
    prefix = _text(args, "prefix", 16) if "prefix" in args else ""
    sign = "-" if value < 0 else ""
    return {"value": value, "locale": locale, "decimals": decimals, "result": f"{sign}{prefix}{formatted}"}


def loan_schedule(args: dict[str, Any]) -> dict[str, Any]:
    principal = _number(args, "principal")
    annual_rate = _number(args, "annual_rate_percent")
    months = _integer(args, "months")
    if principal <= 0 or months < 1 or months > 600:
        raise ValueError("El capital debe ser positivo y el plazo entre 1 y 600 meses.")
    if annual_rate < 0:
        raise ValueError("La tasa anual no puede ser negativa.")
    if annual_rate > 1000:
        raise ValueError("La tasa anual no puede superar el 1000 %.")
    monthly_rate = annual_rate / 1200
    if monthly_rate == 0:
        payment = principal / months
    else:
        payment = principal * monthly_rate / (1 - (1 + monthly_rate) ** -months)
    if not math.isfinite(payment):
        raise ValueError("La combinación de capital, tasa y plazo produce valores fuera de rango.")
    total_paid = payment * months
    balance_after_param = args.get("balance_after_month")
    balance_after = None
    if balance_after_param is not None:
        k = max(0, min(_integer(args, "balance_after_month"), months))
        try:
            balance_after = _round(principal * (1 + monthly_rate) ** k - payment * (((1 + monthly_rate) ** k - 1) / monthly_rate)) if monthly_rate else _round(principal - payment * k)
        except OverflowError:
            raise ValueError("La combinación de capital, tasa y plazo produce valores fuera de rango; reduce la tasa o el plazo.") from None
    extra_payment = None
    months_with_extra = interest_with_extra = interest_saved = None
    if args.get("extra_monthly_payment") is not None:
        try:
            extra_payment = float(args["extra_monthly_payment"])
        except (TypeError, ValueError):
            raise ValueError("«extra_monthly_payment» debe ser numérico.") from None
        if extra_payment < 0 or not math.isfinite(extra_payment):
            raise ValueError("«extra_monthly_payment» debe ser un número ≥ 0.")
        balance_now = principal
        interest_with_extra = 0.0
        months_with_extra = 0
        while balance_now > 0 and months_with_extra < 1200:
            interest_now = balance_now * monthly_rate
            if payment + extra_payment <= interest_now and balance_now > 0:
                raise ValueError("Con ese pago extra la deuda no baja: no cubre los intereses del mes.")
            interest_with_extra += interest_now
            balance_now = balance_now + interest_now - min(payment + extra_payment, balance_now + interest_now)
            if balance_now < 1e-9:
                balance_now = 0.0
            months_with_extra += 1
        interest_saved = (total_paid - principal) - interest_with_extra
    return {"principal": _round(principal), "annual_rate_percent": annual_rate, "months": months,
            "monthly_payment": _round(payment), "total_paid": _round(total_paid),
            "total_interest": _round(total_paid - principal), "balance_after_month": balance_after_param,
            "balance_after": balance_after,
            "extra_monthly_payment": _round(extra_payment, 2) if extra_payment is not None else None,
            "months_with_extra": months_with_extra,
            "months_saved": (months - months_with_extra) if months_with_extra is not None else None,
            "interest_with_extra": _round(interest_with_extra, 2) if interest_with_extra is not None else None,
            "interest_saved": _round(interest_saved, 2) if interest_saved is not None else None}


def bmi_calculator(args: dict[str, Any]) -> dict[str, Any]:
    weight = _number(args, "weight_kg")
    height_m = args.get("height_m")
    height_cm = args.get("height_cm")
    if height_m is not None:
        if isinstance(height_m, bool):
            raise ValueError("La altura debe ser un número.")
        try:
            height = float(height_m)
        except (TypeError, ValueError):
            raise ValueError("La altura debe ser un número.") from None
    elif height_cm is not None:
        if isinstance(height_cm, bool):
            raise ValueError("La altura debe ser un número.")
        try:
            height = float(height_cm) / 100
        except (TypeError, ValueError):
            raise ValueError("La altura debe ser un número.") from None
    else:
        raise ValueError("Indica height_m o height_cm.")
    if weight <= 0 or not 0.5 <= height <= 2.8:
        raise ValueError("Peso o altura fuera de rango plausible (0.5–2.8 m).")
    bmi = weight / height ** 2
    if bmi < 18.5:
        category = "Bajo peso"
    elif bmi < 25:
        category = "Normal"
    elif bmi < 30:
        category = "Sobrepeso"
    elif bmi < 35:
        category = "Obesidad clase I"
    elif bmi < 40:
        category = "Obesidad clase II"
    else:
        category = "Obesidad clase III"
    return {"weight_kg": weight, "height_m": _round(height, 3), "bmi": _round(bmi, 2),
            "category": category,
            "healthy_weight_range_kg": [_round(18.5 * height ** 2, 1), _round(24.9 * height ** 2, 1)],
            "bmi_prime": _round(bmi / 25, 2)}


def haversine_distance(args: dict[str, Any]) -> dict[str, Any]:
    lat1, lon1 = _number(args, "lat1"), _number(args, "lon1")
    lat2, lon2 = _number(args, "lat2"), _number(args, "lon2")
    for name, lat, lon in (("origen", lat1, lon1), ("destino", lat2, lon2)):
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Coordenadas del {name} fuera de rango (lat ±90, lon ±180).")
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    km = 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(a)))
    unit = str(args.get("unit") or "km").strip().lower()
    factor = {"km": 1.0, "mi": 0.621371, "m": 1000.0}.get(unit)
    if factor is None:
        raise ValueError("Unidad no soportada: km, mi o m.")
    return {"distance": _round(km * factor), "unit": unit, "distance_km": _round(km)}


def dice_roll(args: dict[str, Any]) -> dict[str, Any]:
    import random as _random
    notation = _text(args, "notation", 32).strip().lower().replace(" ", "")
    match = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", notation)
    if not match:
        raise ValueError("Notación no válida. Formato: NdS[±M], por ejemplo 2d6+3.")
    count, sides = int(match.group(1)), int(match.group(2))
    modifier = int(match.group(3)) if match.group(3) else 0
    if not (1 <= count <= 100 and 2 <= sides <= 1000):
        raise ValueError("Dados entre 1 y 100, caras entre 2 y 1000.")
    seed = args.get("seed")
    rng = _random.Random(seed) if isinstance(seed, int) else _random.Random()
    rolls = [rng.randint(1, sides) for _ in range(count)]
    return {"notation": notation, "rolls": rolls, "modifier": modifier,
            "total": sum(rolls) + modifier, "min_possible": count + modifier,
            "max_possible": count * sides + modifier,
            "expected_average": _round(count * (sides + 1) / 2 + modifier, 2),
            "seed": seed if isinstance(seed, int) else None}


# --------------------------------------------------------------- desarrollo

_TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX|NOTE)\b[:\s]*(.*)")


def todo_scanner(args: dict[str, Any]) -> dict[str, Any]:
    code = _text(args, "code", 100_000)
    items: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for lineno, line in enumerate(code.splitlines(), start=1):
        match = _TODO_RE.search(line)
        if match:
            marker = match.group(1)
            counts[marker] = counts.get(marker, 0) + 1
            if len(items) < 200:
                items.append({"line": lineno, "marker": marker,
                              "text": match.group(2).strip()[:160]})
    return {"counts": counts, "total": sum(counts.values()),
            "items": items, "truncated": sum(counts.values()) > len(items)}


def import_analyzer(args: dict[str, Any]) -> dict[str, Any]:
    code = _text(args, "code", 100_000)
    language = str(args.get("language") or "auto").strip().lower()
    found: list[str] = []
    if language in {"auto", "python"}:
        for match in re.finditer(r"^\s*import\s+([A-Za-z_][\w.]*)", code, flags=re.M):
            found.append(match.group(1))
        for match in re.finditer(r"^\s*from\s+([\w.]+)\s+import\b", code, flags=re.M):
            found.append(match.group(1))
    if language in {"auto", "javascript"}:
        for match in re.finditer(r"""(?:from\s+|import\s*\(?\s*|require\s*\()\s*(['"])([^'"]+)\1""", code):
            found.append(match.group(2))
    unique = sorted(set(found))
    stdlib = set(getattr(sys, "stdlib_module_names", set()))
    def classify(name: str) -> str:
        if name.startswith("."):
            return "relative"
        if language == "javascript" or (language == "auto" and (name.startswith(("@", "/", ".")) or "/" in name)):
            if name.startswith((".", "/")):
                return "relative"
            return "external"
        root = name.split(".")[0]
        return "stdlib" if root in stdlib else "external"
    grouped = {"stdlib": [], "external": [], "relative": []}
    for name in unique:
        grouped[classify(name)].append(name)
    return {"language": language, "total": len(unique), **grouped}


def python_docstring_audit(args: dict[str, Any]) -> dict[str, Any]:
    code = _text(args, "code", 100_000)
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"El código Python no es válido (línea {exc.lineno}).") from None
    missing: list[dict[str, Any]] = []
    total_public = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith("_"):
                continue
            total_public += 1
            if ast.get_docstring(node) is None and len(missing) < 200:
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                missing.append({"kind": kind, "name": node.name, "line": node.lineno})
    return {"total_public": total_public, "missing_docstring": len(missing),
            "coverage_percent": _round(100 * (total_public - len(missing)) / total_public, 1) if total_public else 100.0,
            "missing": missing}


def _schema_errors(instance: Any, schema: Any, path: str, errors: list[dict[str, Any]]) -> None:
    if len(errors) >= 100 or not isinstance(schema, dict):
        return
    def fail(message: str) -> None:
        errors.append({"path": path or "$", "message": message})

    if "const" in schema and instance != schema["const"]:
        fail(f"Debe ser igual a {schema['const']!r}.")
    if "enum" in schema and instance not in schema["enum"]:
        fail(f"Debe ser uno de {schema['enum']!r}.")
        return
    expected = schema.get("type")
    type_checks = {
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "null": lambda v: v is None,
    }
    if expected and expected in type_checks and not type_checks[expected](instance):
        fail(f"Tipo incorrecto: se esperaba {expected}.")
        return
    if isinstance(instance, dict):
        for required in schema.get("required", []) if isinstance(schema.get("required"), list) else []:
            if required not in instance:
                fail(f"Falta la propiedad requerida «{required}».")
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for key, subschema in props.items():
            if key in instance:
                _schema_errors(instance[key], subschema, f"{path}.{key}" if path else key, errors)
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    fail(f"Propiedad adicional no permitida: «{key}».")
        if isinstance(schema.get("minProperties"), int) and len(instance) < schema["minProperties"]:
            fail("Tiene menos propiedades del mínimo.")
        if isinstance(schema.get("maxProperties"), int) and len(instance) > schema["maxProperties"]:
            fail("Supera el máximo de propiedades.")
    if isinstance(instance, list):
        items_schema = schema.get("items")
        if isinstance(items_schema, dict):
            for idx, item in enumerate(instance):
                _schema_errors(item, items_schema, f"{path}[{idx}]", errors)
        if isinstance(schema.get("minItems"), int) and len(instance) < schema["minItems"]:
            fail("Tiene menos elementos del mínimo.")
        if isinstance(schema.get("maxItems"), int) and len(instance) > schema["maxItems"]:
            fail("Supera el máximo de elementos.")
    if isinstance(instance, str):
        if isinstance(schema.get("minLength"), int) and len(instance) < schema["minLength"]:
            fail("Texto más corto que minLength.")
        if isinstance(schema.get("maxLength"), int) and len(instance) > schema["maxLength"]:
            fail("Texto más largo que maxLength.")
        if isinstance(schema.get("pattern"), str):
            schema_pattern = schema["pattern"]
            if pattern_is_risky(schema_pattern):
                fail("El patrón del esquema es potencialmente costoso; no se evaluó.")
            else:
                try:
                    matched = run_bounded(lambda: re.search(schema_pattern, instance) is not None, timeout=2.0)
                except re.error:
                    fail("El patrón del esquema no es una regex válida.")
                except ValueError:
                    fail("El patrón del esquema es potencialmente costoso; no se evaluó.")
                else:
                    if not matched:
                        fail("No coincide con el patrón requerido.")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if isinstance(schema.get("minimum"), (int, float)) and instance < schema["minimum"]:
            fail(f"Menor que el mínimo {schema['minimum']}.")
        if isinstance(schema.get("maximum"), (int, float)) and instance > schema["maximum"]:
            fail(f"Mayor que el máximo {schema['maximum']}.")
        if isinstance(schema.get("exclusiveMinimum"), (int, float)) and instance <= schema["exclusiveMinimum"]:
            fail("Debe ser mayor que exclusiveMinimum.")
        if isinstance(schema.get("exclusiveMaximum"), (int, float)) and instance >= schema["exclusiveMaximum"]:
            fail("Debe ser menor que exclusiveMaximum.")
    for keyword, mode in (("allOf", "all"), ("anyOf", "any"), ("oneOf", "one")):
        subschemas = schema.get(keyword)
        if not isinstance(subschemas, list) or not subschemas:
            continue
        results = []
        for sub in subschemas:
            sub_errors: list[dict[str, Any]] = []
            _schema_errors(instance, sub, path, sub_errors)
            results.append(not sub_errors)
        if mode == "all" and not all(results):
            fail("No cumple allOf.")
        if mode == "any" and not any(results):
            fail("No cumple ninguna rama de anyOf.")
        if mode == "one" and sum(results) != 1:
            fail("Debe cumplir exactamente una rama de oneOf.")


def json_schema_validate(args: dict[str, Any]) -> dict[str, Any]:
    if "instance" not in args:
        raise ValueError("Falta el campo «instance» con los datos a validar.")
    schema = args.get("schema")
    if not isinstance(schema, dict):
        raise ValueError("El campo «schema» debe ser un objeto JSON con el esquema.")
    serialized = json.dumps(args, ensure_ascii=False)
    if len(serialized) > 100_000:
        raise ValueError("La validación supera 100 KB.")
    errors: list[dict[str, Any]] = []
    _schema_errors(args["instance"], schema, "", errors)
    return {"valid": not errors, "errors": errors[:100], "error_count": len(errors)}


_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def _parse_semver(version: str) -> tuple[tuple[int, int, int], list[Any]]:
    match = _SEMVER_RE.fullmatch(str(version).strip())
    if not match:
        raise ValueError(f"Versión no válida (se espera X.Y.Z): {version!r}.")
    core = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    prerelease_raw = match.group(4)
    if prerelease_raw is None:
        return core, []
    parts: list[Any] = []
    for part in prerelease_raw.split("."):
        parts.append(int(part) if part.isdigit() else part)
    return core, parts


def _semver_cmp(a: tuple, b: tuple) -> int:
    (core_a, pre_a), (core_b, pre_b) = a, b
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if not pre_a and not pre_b:
        return 0
    if not pre_a:
        return 1
    if not pre_b:
        return -1
    for x, y in zip(pre_a, pre_b):
        if x == y:
            continue
        if isinstance(x, int) and isinstance(y, int):
            return -1 if x < y else 1
        if isinstance(x, int):
            return -1  # numéricos < alfanuméricos
        if isinstance(y, int):
            return 1
        return -1 if str(x) < str(y) else 1
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


def semver_tools(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "compare").strip().lower()
    if mode == "compare":
        left = _parse_semver(_text(args, "version_a", 64))
        right = _parse_semver(_text(args, "version_b", 64))
        cmp_result = _semver_cmp(left, right)
        relation = {"-1": "menor", "0": "igual", "1": "mayor"}[str(cmp_result)]
        return {"mode": mode, "comparison": cmp_result, "relation": relation}
    if mode == "bump":
        version = _text(args, "version", 64)
        core, _ = _parse_semver(version)
        part = str(args.get("part") or "patch").strip().lower()
        major, minor, patch = core
        if part == "major":
            major, minor, patch = major + 1, 0, 0
        elif part == "minor":
            minor, patch = minor + 1, 0
        elif part == "patch":
            patch += 1
        else:
            raise ValueError("part debe ser major, minor o patch.")
        return {"mode": mode, "from": version, "part": part, "result": f"{major}.{minor}.{patch}"}
    if mode == "sort":
        raw = args.get("versions")
        if not isinstance(raw, list) or not raw or len(raw) > 200:
            raise ValueError("«versions» debe ser una lista de 1 a 200 versiones.")
        parsed = [(_parse_semver(str(v)), str(v)) for v in raw]
        from functools import cmp_to_key
        parsed.sort(key=cmp_to_key(lambda a, b: _semver_cmp(a[0], b[0])))
        return {"mode": mode, "sorted": [v for _, v in parsed]}
    if mode == "parse":
        version = _text(args, "version", 64)
        core, pre = _parse_semver(version)
        return {"mode": mode, "version": version,
                "core": {"major": core[0], "minor": core[1], "patch": core[2]},
                "prerelease": pre or None}
    raise ValueError("Modo no soportado: compare, bump, sort, parse.")


def json_flatten(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "flatten").strip().lower()
    separator = _text(args, "separator", 4) or "."
    if mode == "flatten":
        if "data" not in args:
            raise ValueError("Falta el campo «data» con el JSON a aplanar.")
        flat: dict[str, Any] = {}

        def walk(value: Any, prefix: str) -> None:
            if len(flat) >= 2000:
                return
            if isinstance(value, dict) and value:
                for key, item in value.items():
                    walk(item, f"{prefix}{separator}{key}" if prefix else str(key))
            elif isinstance(value, list) and value:
                for idx, item in enumerate(value):
                    walk(item, f"{prefix}{separator}{idx}" if prefix else str(idx))
            else:
                flat[prefix] = value

        walk(args["data"], "")
        return {"mode": mode, "flat": flat, "entries": len(flat)}
    if mode == "unflatten":
        flat = args.get("data")
        if not isinstance(flat, dict) or not flat:
            raise ValueError("«data» debe ser un objeto plano no vacío.")
        root: Any = [] if next(iter(flat)).split(separator)[0].isdigit() else {}

        def assign(container: Any, parts: list[str], value: Any) -> Any:
            if not parts:
                return value
            head, rest = parts[0], parts[1:]
            if isinstance(container, list):
                idx = int(head)
                while len(container) <= idx:
                    container.append(None)
                container[idx] = assign(container[idx], rest, value)
                return container
            child = container.get(head)
            if child is None:
                child = [] if rest and rest[0].isdigit() else {}
            container[head] = assign(child, rest, value)
            return container

        for key, value in flat.items():
            root = assign(root, str(key).split(separator), value)
        return {"mode": mode, "result": root}
    raise ValueError("Modo no soportado: flatten o unflatten.")


def regex_tester(args: dict[str, Any]) -> dict[str, Any]:
    pattern = _text(args, "pattern", 1000)
    text = _text(args, "text")
    flags_str = str(args.get("flags") or "").strip().lower()
    flag_map = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}
    flags = 0
    for char in flags_str:
        if char not in flag_map:
            raise ValueError(f"Flag no soportada: {char!r} (usa i, m, s, x).")
        flags |= flag_map[char]
    assert_pattern_safe(pattern)
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        raise ValueError(f"Expresión regular inválida: {exc.msg}.") from None

    def _collect() -> tuple[int, list[dict[str, Any]]]:
        found: list[dict[str, Any]] = []
        total_found = 0
        for match in compiled.finditer(text):
            total_found += 1
            if len(found) < 50:
                found.append({"match": match.group(0)[:200], "start": match.start(), "end": match.end(),
                              "groups": [g[:100] if isinstance(g, str) else g for g in match.groups()]})
        return total_found, found

    total, matches = run_bounded(_collect, timeout=3.0)
    return {"pattern": pattern, "flags": flags_str, "total_matches": total,
            "matches": matches, "truncated": total > len(matches)}


# ---------------------------------------------------------------------- red

def ip_info(args: dict[str, Any]) -> dict[str, Any]:
    raw = _text(args, "ip", 64).strip()
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        raise ValueError(f"Dirección IP no válida: {raw!r}.") from None
    result: dict[str, Any] = {
        "ip": str(ip), "version": ip.version,
        "is_private": ip.is_private, "is_global": ip.is_global,
        "is_loopback": ip.is_loopback, "is_multicast": ip.is_multicast,
        "is_reserved": ip.is_reserved, "is_unspecified": ip.is_unspecified,
        "reverse_pointer": ip.reverse_pointer,
    }
    if isinstance(ip, ipaddress.IPv4Address):
        first = int(ip) >> 24
        result["class"] = ("A" if first < 128 else "B" if first < 192 else "C"
                           if first < 224 else "D" if first < 240 else "E")
    return result


def cidr_info(args: dict[str, Any]) -> dict[str, Any]:
    raw = _text(args, "cidr", 64).strip()
    try:
        network = ipaddress.ip_network(raw, strict=False)
    except ValueError:
        raise ValueError(f"Notación CIDR no válida: {raw!r}.") from None
    result: dict[str, Any] = {
        "network": str(network.network_address), "prefixlen": network.prefixlen,
        "netmask": str(network.netmask), "num_addresses": network.num_addresses,
        "version": network.version,
    }
    if isinstance(network, ipaddress.IPv4Network):
        result["broadcast"] = str(network.broadcast_address)
        hosts = network.hosts()
        first = next(hosts, None)
        last = None
        for item in network.hosts():
            last = item
        result["first_usable"] = str(first) if first else None
        result["last_usable"] = str(last) if last else None
        result["usable_hosts"] = max(network.num_addresses - 2, 0) if network.prefixlen < 31 else network.num_addresses
    return result


_MD_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
_BARE_URL_RE = re.compile(r"https?://[^\s<>()\[\]{}|]+[^\s<>()\[\]{}|.,;:!?'\"]")


def markdown_links(args: dict[str, Any]) -> dict[str, Any]:
    text = _text(args, "text", 100_000)
    links: list[dict[str, Any]] = []
    masked = list(text)
    for match in _MD_LINK_RE.finditer(text):
        kind = "image" if match.group(1) == "!" else "link"
        links.append({"kind": kind, "text": match.group(2)[:120], "url": match.group(3)[:500]})
        for i in range(match.start(), match.end()):
            masked[i] = " "
    for match in _BARE_URL_RE.finditer("".join(masked)):
        links.append({"kind": "url", "text": "", "url": match.group(0)[:500]})
    return {"total": len(links), "unique_urls": len({item["url"] for item in links}),
            "links": links[:200], "truncated": len(links) > 200}


# ------------------------------------------------------------------- fechas

def _parse_date(value: Any, key: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"El campo «{key}» debe ser una fecha ISO (AAAA-MM-DD).")
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        raise ValueError(f"Fecha no válida en «{key}»: {value!r}. Se espera AAAA-MM-DD.") from None


def date_range_info(args: dict[str, Any]) -> dict[str, Any]:
    start = _parse_date(args.get("start"), "start")
    end = _parse_date(args.get("end"), "end")
    if end < start:
        start, end = end, start
    days = (end - start).days
    business = 0
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            business += 1
        cursor += timedelta(days=1)
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return {"start": str(start), "end": str(end), "days_inclusive": days + 1,
            "days_difference": days, "business_days": business,
            "full_weeks": days // 7, "full_months": max(months, 0)}


_DURATION_PART_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([dhms])")
_DURATION_UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def duration_format(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "to_human").strip().lower()
    if mode == "to_human":
        total_seconds = _number(args, "seconds")
        if total_seconds < 0:
            raise ValueError("Los segundos no pueden ser negativos.")
        whole = int(round(total_seconds))
        parts = []
        remainder = whole
        for unit_seconds, suffix in ((86400, "d"), (3600, "h"), (60, "m"), (1, "s")):
            amount, remainder = divmod(remainder, unit_seconds)
            if amount:
                parts.append(f"{amount}{suffix}")
        return {"mode": mode, "seconds": whole, "result": " ".join(parts) or "0s"}
    if mode == "parse":
        text = _text(args, "text", 100).strip().lower()
        colon = re.fullmatch(r"(?:(\d+):)?([0-5]?\d):([0-5]?\d)", text)
        parts = _DURATION_PART_RE.findall(text)
        joined = "".join(f"{num}{unit}" for num, unit in parts)
        if colon:
            hours = int(colon.group(1) or 0)
            total = hours * 3600 + int(colon.group(2)) * 60 + int(colon.group(3))
            return {"mode": mode, "text": text, "seconds": total}
        if not parts or joined != re.sub(r"\s+", "", text):
            raise ValueError("Duración no válida. Usa formatos como 1h30m, 90s o 1:30:00.")
        total_seconds = sum(float(num) * _DURATION_UNITS[unit] for num, unit in parts)
        return {"mode": mode, "text": text, "seconds": int(round(total_seconds))}
    raise ValueError("Modo no soportado: to_human o parse.")


def age_calculator(args: dict[str, Any]) -> dict[str, Any]:
    birth = _parse_date(args.get("birthdate"), "birthdate")
    at_raw = args.get("at")
    at = _parse_date(at_raw, "at") if at_raw else date.today()
    if at < birth:
        raise ValueError("La fecha de referencia es anterior al nacimiento.")
    years = at.year - birth.year
    months = at.month - birth.month
    days = at.day - birth.day
    if days < 0:
        months -= 1
        prev_month = at.month - 1 or 12
        prev_year = at.year if at.month > 1 else at.year - 1
        import calendar as _calendar
        days += _calendar.monthrange(prev_year, prev_month)[1]
    if months < 0:
        years -= 1
        months += 12
    return {"birthdate": str(birth), "at": str(at), "years": years, "months": months,
            "days": days, "total_days": (at - birth).days}


# --------------------------------------------------------------- utilidades

def _parse_items(args: dict[str, Any]) -> list[str]:
    raw = args.get("items")
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        return [line.strip() for line in re.split(r"[\n,]+", raw) if line.strip()]
    raise ValueError("El campo «items» debe ser una lista o texto separado por comas/saltos.")


def random_picker(args: dict[str, Any]) -> dict[str, Any]:
    import random as _random
    items = _parse_items(args)
    if not items:
        raise ValueError("No se recibieron elementos.")
    if len(items) > 5000:
        raise ValueError("Máximo 5000 elementos.")
    mode = str(args.get("mode") or "pick").strip().lower()
    seed = args.get("seed")
    rng = _random.Random(seed) if isinstance(seed, int) else _random.Random()
    if mode == "pick":
        return {"mode": mode, "result": rng.choice(items), "seed": seed if isinstance(seed, int) else None}
    if mode == "sample":
        count = max(1, min(_integer(args, "count", 1), len(items)))
        return {"mode": mode, "result": rng.sample(items, count),
                "seed": seed if isinstance(seed, int) else None}
    if mode == "shuffle":
        shuffled = list(items)
        rng.shuffle(shuffled)
        return {"mode": mode, "result": shuffled, "seed": seed if isinstance(seed, int) else None}
    raise ValueError("Modo no soportado: pick, sample, shuffle.")


_COMMON_PASSWORDS = {
    "123456", "password", "123456789", "12345", "123123", "111111", "12345678", "qwerty",
    "abc123", "password1", "1234567", "1234567890", "admin", "letmein", "welcome", "monkey",
    "iloveyou", "dragon", "football", "sunshine", "master", "shadow", "superman", "trustno1",
}


def password_strength(args: dict[str, Any]) -> dict[str, Any]:
    password = _text(args, "password", 1000)
    if not password:
        raise ValueError("No se recibió contraseña.")
    pool = 0
    classes: dict[str, bool] = {
        "lowercase": any(c.islower() for c in password),
        "uppercase": any(c.isupper() for c in password),
        "digits": any(c.isdigit() for c in password),
        "symbols": any(not c.isalnum() for c in password),
    }
    if classes["lowercase"]:
        pool += 26
    if classes["uppercase"]:
        pool += 26
    if classes["digits"]:
        pool += 10
    if classes["symbols"]:
        pool += 33
    entropy = len(password) * math.log2(pool) if pool else 0.0
    issues: list[str] = []
    if len(password) < 12:
        issues.append("Menos de 12 caracteres: alarga la contraseña.")
    if password.lower() in _COMMON_PASSWORDS:
        issues.append("Es una de las contraseñas más comunes: cámbiala por completo.")
    if not classes["uppercase"]:
        issues.append("Sin mayúsculas.")
    if not classes["digits"]:
        issues.append("Sin dígitos.")
    if not classes["symbols"]:
        issues.append("Sin símbolos.")
    if password.lower() == password[::-1].lower() and len(password) > 3:
        issues.append("Es un palíndromo: fácil de adivinar.")
    score = int(min(100, max(0, round(entropy * 1.2))))
    if password.lower() in _COMMON_PASSWORDS:
        score = min(score, 10)
    label = "muy débil" if score < 25 else "débil" if score < 45 else "media" if score < 65 else "fuerte" if score < 85 else "muy fuerte"
    return {"length": len(password), "classes": classes, "entropy_bits": _round(entropy, 1),
            "score_0_100": score, "label": label, "issues": issues}


def _parse_hex_color(value: str) -> tuple[int, int, int]:
    raw = value.strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", raw):
        raw = "".join(ch * 2 for ch in raw)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", raw):
        raise ValueError(f"Color hexadecimal no válido: {value!r}. Usa #rrggbb o #rgb.")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    rn, gn, bn = r / 255, g / 255, b / 255
    mx, mn = max(rn, gn, bn), min(rn, gn, bn)
    delta = mx - mn
    lightness = (mx + mn) / 2
    if delta == 0:
        return 0.0, 0.0, _round(lightness * 100, 1)
    saturation = delta / (1 - abs(2 * lightness - 1)) if lightness not in (0, 1) else 0
    if mx == rn:
        hue = 60 * (((gn - bn) / delta) % 6)
    elif mx == gn:
        hue = 60 * ((bn - rn) / delta + 2)
    else:
        hue = 60 * ((rn - gn) / delta + 4)
    return _round(hue % 360, 1), _round(saturation * 100, 1), _round(lightness * 100, 1)


def color_tools(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "convert").strip().lower()
    if mode == "convert":
        r, g, b = _parse_hex_color(_text(args, "hex", 16))
        hue, saturation, lightness = _rgb_to_hsl(r, g, b)
        return {"mode": mode, "hex": f"#{r:02x}{g:02x}{b:02x}", "rgb": [r, g, b],
                "hsl": [hue, saturation, lightness]}
    if mode in {"shade", "tint"}:
        r, g, b = _parse_hex_color(_text(args, "hex", 16))
        percent = max(0, min(_number(args, "percent"), 100)) / 100
        if mode == "shade":
            mixed = tuple(round(c * (1 - percent)) for c in (r, g, b))
        else:
            mixed = tuple(round(c + (255 - c) * percent) for c in (r, g, b))
        return {"mode": mode, "percent": _round(percent * 100, 1),
                "hex": "#%02x%02x%02x" % mixed, "rgb": list(mixed)}
    if mode == "mix":
        first = _parse_hex_color(_text(args, "hex_a", 16))
        second = _parse_hex_color(_text(args, "hex_b", 16))
        weight = max(0, min(_number(args, "weight", 0.5) if "weight" in args else 0.5, 1))
        mixed = tuple(round(a * (1 - weight) + b * weight) for a, b in zip(first, second))
        return {"mode": mode, "weight": weight, "hex": "#%02x%02x%02x" % mixed, "rgb": list(mixed)}
    if mode == "luminance":
        r, g, b = _parse_hex_color(_text(args, "hex", 16))

        def channel(c: int) -> float:
            c = c / 255
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

        luminance = 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
        contrast_white = (1.0 + 0.05) / (luminance + 0.05)
        contrast_black = (luminance + 0.05) / 0.05
        return {"mode": mode, "relative_luminance": _round(luminance, 4),
                "contrast_vs_white": _round(contrast_white, 2),
                "contrast_vs_black": _round(contrast_black, 2),
                "best_text": "#ffffff" if contrast_white >= contrast_black else "#000000"}
    raise ValueError("Modo no soportado: convert, shade, tint, mix, luminance.")


def _luhn_total(digits: str, double_even_from_right: bool) -> int:
    """Luhn sum over digits; doubles digits whose reversed index parity matches."""
    total = 0
    for index, ch in enumerate(reversed(digits)):
        value = int(ch)
        if (index % 2 == 0) == double_even_from_right:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total


def luhn_check(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode") or "validate").strip().lower()
    digits = re.sub(r"[\s-]", "", _text(args, "number", 64))
    if not digits.isdigit() or not digits:
        raise ValueError("El número debe contener solo dígitos (se admiten espacios y guiones).")
    if mode == "validate":
        # Complete number: double every second digit from the right (odd reversed indices).
        return {"mode": mode, "valid": _luhn_total(digits, False) % 10 == 0, "digits": len(digits)}
    if mode == "check_digit":
        # Payload only: its rightmost digit lands on an odd reversed index once
        # the check digit is appended, so double even reversed indices here.
        check = (10 - (_luhn_total(digits, True) % 10)) % 10
        return {"mode": mode, "payload": digits, "check_digit": check, "complete": digits + str(check)}
    raise ValueError("Modo no soportado: validate o check_digit.")


def isbn_tools(args: dict[str, Any]) -> dict[str, Any]:
    raw = re.sub(r"[-\s]", "", _text(args, "isbn", 32)).upper()
    mode = str(args.get("mode") or "validate").strip().lower()
    if mode == "validate":
        if len(raw) == 10:
            body, check = raw[:9], raw[9]
            if not body.isdigit() or not (check.isdigit() or check == "X"):
                raise ValueError("ISBN-10 no válido: los 9 primeros dígitos deben ser numéricos.")
            total = sum(int(d) * (10 - i) for i, d in enumerate(body))
            total += 10 if check == "X" else int(check)
            return {"mode": mode, "kind": "ISBN-10", "valid": total % 11 == 0,
                    "isbn13": "978" + body + str(_isbn13_check("978" + body))}
        if len(raw) == 13 and raw.isdigit():
            return {"mode": mode, "kind": "ISBN-13", "valid": _isbn13_check(raw[:12]) == int(raw[12])}
        raise ValueError("ISBN no válido: se esperaba ISBN-10 o ISBN-13.")
    if mode == "to13":
        if len(raw) != 10:
            raise ValueError("La conversión a ISBN-13 requiere un ISBN-10.")
        body = raw[:9]
        return {"mode": mode, "result": "978" + body + str(_isbn13_check("978" + body))}
    if mode == "to10":
        if len(raw) != 13 or not raw.startswith("978"):
            raise ValueError("La conversión a ISBN-10 requiere un ISBN-13 con prefijo 978.")
        body = raw[3:12]
        total = sum(int(d) * (10 - i) for i, d in enumerate(body))
        check = (11 - total % 11) % 11
        return {"mode": mode, "result": body + ("X" if check == 10 else str(check))}
    raise ValueError("Modo no soportado: validate, to13, to10.")


def _isbn13_check(first12: str) -> int:
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(first12))
    return (10 - total % 10) % 10


def _parse_cron_field(spec: str, low: int, high: int) -> set[int]:
    values: set[int] = set()
    for part in spec.split(","):
        step = 1
        base = part
        if "/" in part:
            base, step_raw = part.split("/", 1)
            try:
                step = int(step_raw)
            except ValueError:
                raise ValueError(f"Paso de cron no válido: {part!r}.") from None
            if step < 1:
                raise ValueError("El paso de cron debe ser positivo.")
        if base == "*":
            start, end = low, high
        elif "-" in base:
            bounds = base.split("-", 1)
            try:
                start, end = int(bounds[0]), int(bounds[1])
            except ValueError:
                raise ValueError(f"Rango de cron no válido: {part!r}.") from None
        else:
            try:
                start = end = int(base)
            except ValueError:
                raise ValueError(f"Valor de cron no válido: {part!r}.") from None
        if start < low or end > high or start > end:
            raise ValueError(f"Valor de cron fuera de rango ({low}-{high}): {part!r}.")
        values.update(range(start, end + 1, step))
    return values


def cron_next(args: dict[str, Any]) -> dict[str, Any]:
    expression = _text(args, "expression", 200).strip()
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError("La expresión cron debe tener 5 campos: minuto hora día mes día-semana.")
    minutes = _parse_cron_field(fields[0], 0, 59)
    hours = _parse_cron_field(fields[1], 0, 23)
    dom = _parse_cron_field(fields[2], 1, 31)
    months = _parse_cron_field(fields[3], 1, 12)
    dow_raw = _parse_cron_field(fields[4], 0, 7)
    dow = {0 if v == 7 else v for v in dow_raw}  # 0 y 7 = domingo
    dom_restricted = fields[2] != "*"
    dow_restricted = fields[4] != "*"
    count = max(1, min(_integer(args, "count", 5), 20))
    from_raw = args.get("from")
    if from_raw:
        try:
            cursor = datetime.fromisoformat(str(from_raw).strip())
        except ValueError:
            raise ValueError("«from» debe ser una fecha ISO (AAAA-MM-DDTHH:MM).") from None
    else:
        cursor = datetime.now().replace(second=0, microsecond=0)
    cursor += timedelta(minutes=1)
    results: list[str] = []
    limit = cursor + timedelta(days=366)
    while cursor <= limit and len(results) < count:
        cron_dow = (cursor.weekday() + 1) % 7  # lunes=1 … domingo=0
        dom_match = cursor.day in dom
        dow_match = cron_dow in dow
        if dom_restricted and dow_restricted:
            day_match = dom_match or dow_match
        else:
            day_match = dom_match and dow_match
        if (cursor.minute in minutes and cursor.hour in hours
                and cursor.month in months and day_match):
            results.append(cursor.isoformat(timespec="minutes"))
        cursor += timedelta(minutes=1)
    return {"expression": expression, "count": count, "next": results,
            "found": len(results), "timezone_note": "horario local del servidor"}


# ------------------------------------------------------ manifiesto de skills

# (id, nombre, categoría, descripción, ejemplo, ejecutor)
EXPANSION_SKILL_SPECS: tuple[tuple[str, str, str, str, dict[str, Any], Any], ...] = (
    ("text_transform", "Transformador de texto", "Texto",
     "Invierte, rota (ROT13/César), intercambia mayúsculas o quita acentos de un texto.",
     {"text": "Hola Mundo", "mode": "reverse"}, text_transform),
    ("morse_codec", "Codificador Morse", "Codificación",
     "Traduce texto a código Morse y viceversa (admite letras, números y puntuación básica).",
     {"text": "SOS JARVIS", "mode": "encode"}, morse_codec),
    ("roman_numerals", "Numerales romanos", "Texto",
     "Convierte entre números enteros (1–3999) y numerales romanos validados.",
     {"value": 2026, "mode": "to_roman"}, roman_numerals),
    ("number_to_words", "Número en palabras", "Texto",
     "Escribe un entero en palabras en español o inglés (hasta 999 millones).",
     {"value": 1234567, "language": "es"}, number_to_words),
    ("nato_phonetic", "Alfabeto fonético OTAN", "Texto",
     "Deletrea mensajes con el alfabeto fonético (Alfa, Bravo…) y lo revierte.",
     {"text": "JARVIS7", "mode": "encode"}, nato_phonetic),
    ("text_language_detect", "Detector de idioma", "Texto",
     "Identifica el idioma probable (es/en/pt/fr/de/it) por palabras frecuentes.",
     {"text": "El zorro marrón rápido salta sobre el perro perezoso"}, text_language_detect),
    ("sentence_stats", "Estadísticas de frases", "Texto",
     "Cuenta frases, palabras por frase, preguntas y exclamaciones; muestra la frase más larga.",
     {"text": "Hola mundo. ¿Cómo estás? ¡Muy bien, gracias!"}, sentence_stats),
    ("acronym_generator", "Generador de acrónimos", "Texto",
     "Forma el acrónimo de una frase y muestra qué palabra aporta cada letra.",
     {"text": "Organización Mundial de la Salud"}, acronym_generator),
    ("palindrome_anagram_check", "Palíndromos y anagramas", "Texto",
     "Comprueba si un texto es palíndromo o pangrama y si dos textos son anagramas.",
     {"text_a": "Dábale arroz a la zorra el abad"}, palindrome_anagram_check),
    ("lorem_generator", "Generador Lorem ipsum", "Texto",
     "Genera texto de relleno determinista (semilla) en párrafos y frases.",
     {"paragraphs": 2, "sentences_per_paragraph": 3, "seed": 7}, lorem_generator),
    ("hex_codec", "Códec hexadecimal", "Codificación",
     "Convierte texto UTF-8 a hexadecimal y viceversa, validando la entrada.",
     {"text": "Hola", "mode": "encode"}, hex_codec),
    ("url_codec", "Codificador URL", "Codificación",
     "Codifica/decodifica por ciento (percent-encoding) un texto o fragmento de URL.",
     {"text": "hola mundo & más", "mode": "encode"}, url_codec),
    ("html_entity_codec", "Escape de entidades HTML", "Codificación",
     "Escapa o desescapa entidades HTML (&<>'\") de un fragmento de texto.",
     {"text": "<b>Hola & adiós</b>", "mode": "escape"}, html_entity_codec),
    ("base32_codec", "Códec Base32", "Codificación",
     "Codifica/decodifica texto en Base32 (RFC 4648), tolerando saltos y relleno.",
     {"text": "Hola JARVIS", "mode": "encode"}, base32_codec),
    ("crc32_text", "Checksums CRC32/Adler32", "Codificación",
     "Calcula los checksums CRC32 y Adler32 de un texto en hexadecimal y decimal.",
     {"text": "JARVIS-H"}, crc32_text),
    ("list_stats", "Estadísticas de lista", "Datos",
     "Resumen numérico completo: media, mediana, moda, desviaciones, cuartiles y atípicos IQR.",
     {"values": [4, 8, 15, 16, 23, 42]}, list_stats),
    ("percentage_calc", "Calculadora de porcentajes", "Datos",
     "Porcentaje de un valor, cambio porcentual, margen comercial y participación.",
     {"mode": "change", "from": 80, "to": 100}, percentage_calc),
    ("number_format", "Formateador de números", "Datos",
     "Formatea con separadores de miles/decimales por locale (en-US, es-ES, de-DE, fr-FR).",
     {"value": 1234567.891, "decimals": 2, "locale": "es-ES"}, number_format),
    ("loan_schedule", "Simulador de préstamo", "Datos",
     "Cuota mensual, intereses totales y saldo tras N meses de un préstamo amortizable.",
     {"principal": 10000, "annual_rate_percent": 5.5, "months": 36, "balance_after_month": 12}, loan_schedule),
    ("bmi_calculator", "Calculadora IMC", "Datos",
     "Índice de masa corporal, categoría OMS y rango de peso saludable para la altura.",
     {"weight_kg": 72, "height_m": 1.78}, bmi_calculator),
    ("haversine_distance", "Distancia entre coordenadas", "Datos",
     "Distancia ortodrómica (Haversine) entre dos puntos lat/lon en km, millas o metros.",
     {"lat1": 40.4168, "lon1": -3.7038, "lat2": 41.3874, "lon2": 2.1686}, haversine_distance),
    ("dice_roll", "Tirada de dados", "Datos",
     "Resuelve notaciones NdS±M (2d6+3) con semillas reproducibles y límites posibles.",
     {"notation": "2d6+3", "seed": 11}, dice_roll),
    ("todo_scanner", "Escáner de TODOs", "Desarrollo",
     "Localiza TODO/FIXME/HACK/XXX/NOTE en código con números de línea y conteos.",
     {"code": "# TODO: revisar\nx = 1  # FIXME: borde"}, todo_scanner),
    ("import_analyzer", "Analizador de imports", "Desarrollo",
     "Extrae imports de Python o JavaScript y los clasifica en stdlib/externos/relativos.",
     {"code": "import os\nfrom typing import Any\nimport requests", "language": "python"}, import_analyzer),
    ("python_docstring_audit", "Auditoría de docstrings", "Desarrollo",
     "Lista funciones y clases públicas de Python sin docstring, con línea y cobertura.",
     {"code": "def ok():\n    \"\"\"Doc.\"\"\"\n\ndef sin_doc():\n    pass\n"}, python_docstring_audit),
    ("json_schema_validate", "Validador JSON Schema", "Desarrollo",
     "Valida datos contra un esquema (tipos, requeridos, rangos, patrones, enum, allOf/anyOf/oneOf).",
     {"instance": {"nombre": "Ana", "edad": 30},
      "schema": {"type": "object", "required": ["nombre"],
                 "properties": {"nombre": {"type": "string"}, "edad": {"type": "integer", "minimum": 0}}}}, json_schema_validate),
    ("semver_tools", "Herramientas SemVer", "Desarrollo",
     "Compara, ordena, analiza y sube versiones semánticas X.Y.Z con prerelease.",
     {"mode": "compare", "version_a": "1.2.3", "version_b": "1.2.10"}, semver_tools),
    ("json_flatten", "Aplana JSON", "Desarrollo",
     "Aplana un JSON anidado a rutas con puntos (y lo reconstruye con unflatten).",
     {"data": {"a": {"b": [1, 2]}}, "mode": "flatten"}, json_flatten),
    ("regex_tester", "Probador de regex", "Desarrollo",
     "Prueba una expresión regular sobre un texto y devuelve coincidencias con grupos.",
     {"pattern": r"(\w+)@(\w+)", "text": "escribe a ana@correo o luis@web"}, regex_tester),
    ("ip_info", "Analizador de IP", "Red",
     "Valida IPv4/IPv6 y describe alcance, clase, banderas y puntero inverso.",
     {"ip": "192.168.1.10"}, ip_info),
    ("cidr_info", "Calculadora CIDR", "Red",
     "Red, broadcast, máscara, hosts utilizables y primer/último utilizable de un CIDR.",
     {"cidr": "192.168.1.0/24"}, cidr_info),
    ("markdown_links", "Extractor de enlaces Markdown", "Documentos",
     "Extrae enlaces e imágenes Markdown y URLs sueltas de un texto, sin duplicar.",
     {"text": "Ver [docs](https://example.com/docs) y https://example.com"}, markdown_links),
    ("date_range_info", "Info de rango de fechas", "Fechas",
     "Días totales y laborables, semanas y meses completos entre dos fechas ISO.",
     {"start": "2026-01-01", "end": "2026-03-31"}, date_range_info),
    ("duration_format", "Conversor de duraciones", "Fechas",
     "Pasa segundos a formato humano (1h 30m) y analiza textos como 1h30m o 1:30:00.",
     {"seconds": 3661, "mode": "to_human"}, duration_format),
    ("age_calculator", "Calculadora de edad", "Fechas",
     "Edad exacta en años, meses y días entre el nacimiento y una fecha dada.",
     {"birthdate": "1990-05-20", "at": "2026-12-26"}, age_calculator),
    ("random_picker", "Elección aleatoria", "Utilidades",
     "Elige, muestrea o baraja elementos de una lista (con semilla reproducible).",
     {"items": ["Ana", "Luis", "María", "Jorge"], "mode": "pick", "seed": 3}, random_picker),
    ("password_strength", "Auditor de contraseñas", "Utilidades",
     "Estima entropía y puntuación de una contraseña y lista debilidades (nunca la devuelve).",
     {"password": "Caballo-Correo-7!Az"}, password_strength),
    ("color_tools", "Conversor de color", "Utilidades",
     "Convierte entre HEX/RGB/HSL, aclara/oscurece, mezcla y calcula luminancia y contraste.",
     {"hex": "#8e69d8", "mode": "convert"}, color_tools),
    ("luhn_check", "Validador Luhn", "Utilidades",
     "Valida dígitos con el algoritmo de Luhn y calcula el dígito de control de un payload.",
     {"number": "4539 1488 0343 6467", "mode": "validate"}, luhn_check),
    ("isbn_tools", "Validador ISBN", "Utilidades",
     "Valida ISBN-10/13 y convierte entre ambos formatos cuando es posible.",
     {"isbn": "978-3-16-148410-0", "mode": "validate"}, isbn_tools),
    ("cron_next", "Próximas ejecuciones cron", "Utilidades",
     "Calcula las próximas ejecuciones de una expresión cron de 5 campos.",
     {"expression": "0 9 * * 1-5", "count": 3, "from": "2026-12-26T10:00"}, cron_next),
)
