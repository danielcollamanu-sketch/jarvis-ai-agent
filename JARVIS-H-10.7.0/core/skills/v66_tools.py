"""v66: conversiones finas y documentos.

Cuatro habilidades nuevas sin solape con el catálogo previo:

- `color_palette`: paleta armónica completa (complementario, análogos,
  tríada, tonos y matices) desde un color base. `color_tools` convierte
  y mezcla; esto compone el conjunto listo para diseño.
- `base_convert`: cambio de base 2–36 con precisión arbitraria (los
  codecs binario/hex existentes solo cubren esas bases concretas).
- `url_query_build`: construye una URL con parámetros de consulta
  codificados RFC 3986 (url_codec/url_inspector no componen direcciones).
- `markdown_toc`: tabla de contenidos enlazada con anclas estilo GitHub
  (markdown_outline extrae la estructura; esto emite el índice listo
  para pegar).
"""
from __future__ import annotations

import colorsys
import re
from typing import Any
from urllib.parse import quote, urlencode


class SkillError(ValueError):
    """Error de validación de los argumentos de una skill v66."""


def _req_str(args: dict[str, Any], key: str, *, limit: int = 200_000) -> str:
    raw = args.get(key)
    if raw is None or str(raw).strip() == "":
        raise SkillError(f"Falta el parámetro obligatorio «{key}».")
    text = str(raw)
    if len(text) > limit:
        raise SkillError(f"«{key}» supera el tamaño máximo ({limit} caracteres).")
    return text.strip()


def _opt_int(args: dict[str, Any], key: str, default: int, lo: int, hi: int) -> int:
    raw = args.get(key)
    if raw is None:
        return default
    try:
        value = int(float(str(raw).replace(",", ".")))
    except (TypeError, ValueError):
        raise SkillError(f"«{key}» debe ser un número entero.") from None
    return max(lo, min(hi, value))


# --------------------------------------------------------------------------
# color_palette
# --------------------------------------------------------------------------

def _parse_color(raw: str) -> tuple[float, float, float]:
    """Acepta #rgb/#rrggbb, rgb(r, g, b) y hsl(h, s%, l%). Devuelve RGB 0–1."""
    text = raw.strip().lower()
    if text.startswith("#"):
        digits = text[1:]
        if len(digits) == 3 and all(c in "0123456789abcdef" for c in digits):
            digits = "".join(c * 2 for c in digits)
        if len(digits) == 6 and all(c in "0123456789abcdef" for c in digits):
            return tuple(int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]
        raise SkillError(f"Color hexadecimal no válido: {raw!r} (usa #rgb o #rrggbb).")
    match = re.fullmatch(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*[\d.]+)?\s*\)", text)
    if match:
        rgb = tuple(max(0, min(255, int(match.group(i)))) / 255 for i in (1, 2, 3))
        return rgb  # type: ignore[return-value]
    match = re.fullmatch(r"hsla?\(\s*([\d.]+)\s*,\s*([\d.]+)%\s*,\s*([\d.]+)%\s*(?:,\s*[\d.]+)?\s*\)", text)
    if match:
        return colorsys.hls_to_rgb(
            (float(match.group(1)) % 360) / 360.0,
            max(0.0, min(100.0, float(match.group(3)))) / 100.0,
            max(0.0, min(100.0, float(match.group(2)))) / 100.0,
        )
    raise SkillError(f"Color no reconocido: {raw!r} (usa #rrggbb, rgb(...) o hsl(...)).")


def _color_entry(rgb: tuple[float, float, float]) -> dict[str, Any]:
    r, g, b = (max(0.0, min(1.0, float(c))) for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return {
        "hex": "#{:02X}{:02X}{:02X}".format(round(r * 255), round(g * 255), round(b * 255)),
        "rgb": [round(r * 255), round(g * 255), round(b * 255)],
        "hsl": [round(h * 360), round(s * 100), round(l * 100)],
    }


def color_palette(args: dict[str, Any]) -> dict[str, Any]:
    """Paleta armónica completa desde un color base."""
    rgb = _parse_color(_req_str(args, "color", limit=64))
    steps = _opt_int(args, "steps", 5, 2, 9)
    h, l, s = colorsys.rgb_to_hls(*rgb)

    def shifted(delta_h: float = 0.0, lightness: float | None = None) -> dict[str, Any]:
        return _color_entry(colorsys.hls_to_rgb(
            (h + delta_h) % 1.0, l if lightness is None else lightness, s))

    shades = []
    tints = []
    for i in range(1, steps + 1):
        frac = i / (steps + 1)
        shades.append(shifted(lightness=l * (1 - frac) + 0.0 * frac))
        tints.append(shifted(lightness=l + (1 - l) * frac))
    return {
        "base": _color_entry(rgb),
        "complementary": shifted(0.5),
        "analogous": [shifted(-1 / 12), shifted(1 / 12)],
        "triadic": [shifted(-1 / 3), shifted(1 / 3)],
        "shades": shades,
        "tints": tints,
        "note": "shades oscurecen hacia negro y tints aclaran hacia blanco, manteniendo tono y saturación.",
    }


# --------------------------------------------------------------------------
# base_convert
# --------------------------------------------------------------------------

_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def base_convert(args: dict[str, Any]) -> dict[str, Any]:
    """Convierte un entero (arbitrariamente grande) entre bases 2–36."""
    raw = _req_str(args, "value", limit=5000).replace(" ", "").replace("_", "")
    from_base = _opt_int(args, "from_base", _opt_int(args, "from", 10, 2, 36), 2, 36) \
        if args.get("from_base") is None and args.get("from") is not None else \
        _opt_int(args, "from_base", 10, 2, 36)
    to_base = _opt_int(args, "to_base", _opt_int(args, "to", 10, 2, 36), 2, 36) \
        if args.get("to_base") is None and args.get("to") is not None else \
        _opt_int(args, "to_base", 10, 2, 36)
    sign = ""
    digits_text = raw
    if digits_text[:1] in ("+", "-"):
        sign, digits_text = digits_text[0], digits_text[1:]
    if not digits_text:
        raise SkillError("«value» debe contener al menos un dígito.")
    lowered = digits_text.lower()
    for ch in lowered:
        if ch not in _DIGITS[:from_base]:
            raise SkillError(f"El dígito {ch!r} no es válido en base {from_base}.")
    magnitude = int(lowered, from_base)
    if magnitude == 0:
        rendered = "0"
        sign = ""
    else:
        out_digits = []
        n = magnitude
        while n:
            n, rem = divmod(n, to_base)
            out_digits.append(_DIGITS[rem])
        rendered = "".join(reversed(out_digits))
    normalized = ("-" if sign == "-" and magnitude else "") + lowered.lstrip("0") or "0"
    if magnitude == 0:
        normalized = "0"
    result = ("-" if sign == "-" and magnitude else "") + rendered
    return {
        "value_in": normalized,
        "result": result,
        "from_base": from_base,
        "to_base": to_base,
    }


# --------------------------------------------------------------------------
# url_query_build
# --------------------------------------------------------------------------

def _strict_quote(value: str, safe: str = "", encoding=None, errors=None) -> str:
    # urlencode invoca quote_via con (valor, safe, encoding, errors);
    # forzamos safe="" para codificar también '/' y demás en los valores.
    return quote(value, safe="", encoding=encoding, errors=errors)


def url_query_build(args: dict[str, Any]) -> dict[str, Any]:
    """Añade parámetros de consulta codificados (RFC 3986) a una URL base."""
    base = _req_str(args, "base", limit=4000)
    params = args.get("params", {})
    pairs: list[tuple[str, str]] = []
    if isinstance(params, dict):
        iterable = list(params.items())
    elif isinstance(params, (list, tuple)):
        iterable = []
        for item in params:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                iterable.append((item[0], item[1]))
            elif isinstance(item, dict) and "key" in item:
                iterable.append((item.get("key"), item.get("value", "")))
            else:
                raise SkillError("«params» como lista debe contener pares [clave, valor] o {key, value}.")
    else:
        raise SkillError("«params» debe ser un objeto o una lista de pares.")
    for key, value in iterable:
        if value is None:
            continue
        if isinstance(value, bool):
            rendered = "true" if value else "false"
        elif isinstance(value, (list, tuple)):
            for sub in value:
                if sub is not None:
                    pairs.append((str(key), str(sub)))
            continue
        else:
            rendered = str(value)
        pairs.append((str(key), rendered))
    query = urlencode(pairs, doseq=True, quote_via=_strict_quote)
    if not query:
        return {"url": base, "query": "", "parameters": 0}
    fragment = ""
    main = base
    if "#" in main:
        main, frag = main.split("#", 1)
        fragment = "#" + frag
    if main.endswith("?") or main.endswith("&"):
        joined = main + query
    elif "?" in main:
        joined = main + "&" + query
    else:
        joined = main + "?" + query
    return {"url": joined + fragment, "query": query, "parameters": len(pairs)}


# --------------------------------------------------------------------------
# markdown_toc
# --------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def _plain_heading_text(raw: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", raw)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"~~(.*?)~~", r"\1", text)
    text = re.sub(r"(?<![\w])[*_]([^*_]*?)[*_](?![\w])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _github_anchor(text: str, seen: dict[str, int]) -> str:
    slug = text.lower()
    slug = re.sub(r"[^\w\s-]", "", slug, flags=re.UNICODE)
    slug = slug.replace(" ", "-")
    count = seen.get(slug, 0)
    seen[slug] = count + 1
    return slug if count == 0 else f"{slug}-{count}"


def markdown_toc(args: dict[str, Any]) -> dict[str, Any]:
    """Tabla de contenidos enlazada desde los encabezados Markdown."""
    text = _req_str(args, "text", limit=200_000)
    min_level = _opt_int(args, "min_level", 1, 1, 6)
    max_level = _opt_int(args, "max_level", 6, 1, 6)
    if max_level < min_level:
        raise SkillError("«max_level» no puede ser menor que «min_level».")
    ordered = bool(args.get("ordered", False))
    headings: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    in_fence = False
    for line in text.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(line)
        if not match:
            continue
        level = len(match.group(1))
        if level < min_level or level > max_level:
            continue
        display = _plain_heading_text(match.group(2))
        if not display:
            continue
        headings.append({"level": level, "text": display, "anchor": _github_anchor(display, seen)})
    lines = []
    for idx, head in enumerate(headings, 1):
        indent = "  " * (head["level"] - min_level)
        marker = f"{idx}." if ordered else "-"
        lines.append(f"{indent}{marker} [{head['text']}](#{head['anchor']})")
    return {"toc": "\n".join(lines), "heading_count": len(headings), "headings": headings}


# --------------------------------------------------------------------------
# Especificaciones (id, nombre, categoría, descripción, hint, ejecutor)
# --------------------------------------------------------------------------
# OJO con el ranking: las descripciones comparten tokens con la consulta;
# se evitan a propósito «recientes»/«revisar» (secuestran promociones de
# search/audit en test_80) y se include el vocabulario distintivo.

V66_SKILL_SPECS = [
    ("color_palette", "Paleta de colores armónica", "Utilidades",
     "Genera una paleta armónica desde un color base: complementario, análogos, tríada, tonos y matices en HEX, RGB y HSL.",
     {"color": "#8e69d8"}, color_palette),
    ("base_convert", "Cambio de base numérica", "Codificación",
     "Convierte un entero grande entre bases de la 2 a la 36 (binario, octal, hexadecimal o cualquier otra) con precisión arbitraria.",
     {"value": "255", "from_base": 10, "to_base": 16}, base_convert),
    ("url_query_build", "URL con parámetros de consulta", "Red",
     "Construye una URL añadiendo parámetros de consulta codificados RFC 3986 a una dirección base, conservando el fragmento si lo hay.",
     {"base": "https://example.com/items", "params": {"q": "hola mundo", "page": 2}}, url_query_build),
    ("markdown_toc", "Índice de contenidos Markdown", "Documentos",
     "Genera el índice enlazado de un documento Markdown desde sus encabezados, con anclas compatibles con GitHub.",
     {"text": "# Título\n## Sección uno\nContenido"}, markdown_toc),
]
