"""Cargador y consultas sobre la base de conocimiento local (v61).

Todo es determinista y offline: normalización sin acentos para
casar consultas, búsquedas exactas para países/elementos/planetas y
relevancia léxica (solape de palabras) sobre los hechos. El contador
de sílabas es una heurística del español (diptongos e hiatos), no una
autoridad fonética.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent


def normalize_key(text: str) -> str:
    """Minúsculas sin diacríticos y espacios colapsados, para comparar."""
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", plain.lower()).strip(" ¿¡?.!,;:")


@lru_cache(maxsize=None)
def _load(name: str) -> Any:
    with (_DIR / name).open(encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ países
@lru_cache(maxsize=None)
def countries() -> tuple[dict[str, Any], ...]:
    return tuple(_load("countries.json"))


@lru_cache(maxsize=None)
def _country_index() -> dict[str, dict[str, Any]]:
    return {normalize_key(c["name"]): c for c in countries()}


def find_country(query: str) -> dict[str, Any] | None:
    return _country_index().get(normalize_key(query))


# ---------------------------------------------------------------- elementos
@lru_cache(maxsize=None)
def elements() -> tuple[dict[str, Any], ...]:
    return tuple(_load("elements.json"))


def element_by_symbol(symbol: str) -> dict[str, Any] | None:
    wanted = str(symbol or "").strip()
    for el in elements():
        if el["symbol"].lower() == wanted.lower():
            return el
    return None


def element_by_name(name: str) -> dict[str, Any] | None:
    wanted = normalize_key(name)
    for el in elements():
        if normalize_key(el["name"]) == wanted:
            return el
    return None


def element_by_number(number: int) -> dict[str, Any] | None:
    for el in elements():
        if el["n"] == number:
            return el
    return None


# ----------------------------------------------------------------- planetas
@lru_cache(maxsize=None)
def planets() -> tuple[dict[str, Any], ...]:
    return tuple(_load("planets.json"))


def find_planet(query: str) -> dict[str, Any] | None:
    wanted = normalize_key(query)
    for pl in planets():
        if normalize_key(pl["name"]) == wanted:
            return pl
    return None


def planet_by_order(order: int) -> dict[str, Any] | None:
    for pl in planets():
        if pl["order"] == order:
            return pl
    return None


# ---------------------------------------------------------------- sinónimos
@lru_cache(maxsize=None)
def synonym_index() -> dict[str, dict[str, Any]]:
    raw = _load("synonyms.json")
    return {normalize_key(word): entry for word, entry in raw.items()}


def find_synonyms(word: str) -> tuple[str, dict[str, Any]] | None:
    key = normalize_key(word)
    entry = synonym_index().get(key)
    if entry is None:
        return None
    return key, entry


# ------------------------------------------------------------------- eventos
@lru_cache(maxsize=None)
def events() -> tuple[dict[str, Any], ...]:
    return tuple(_load("events.json"))


def events_by_year(year: int) -> list[dict[str, Any]]:
    return [e for e in events() if e["year"] == year]


def search_events(term: str) -> list[dict[str, Any]]:
    needle = normalize_key(term)
    if len(needle) < 3:
        return []
    return [e for e in events() if needle in normalize_key(e["event"])]


# --------------------------------------------------------------------- hechos
@lru_cache(maxsize=None)
def facts() -> tuple[dict[str, Any], ...]:
    return tuple(_load("facts.json"))


_STOP = frozenset({
    "de", "del", "la", "el", "los", "las", "un", "una", "en", "y", "a",
    "con", "por", "para", "sobre", "algo", "que", "sabes", "cuentame",
    "dime", "hablame", "informame", "quiero", "saber", "mas", "muy",
})


def _content_words(text: str) -> set[str]:
    words = set(re.findall(r"[a-záéíóúüñ0-9]+", normalize_key(text)))
    return {w for w in words if len(w) > 2 and w not in _STOP}


def search_facts(query: str) -> dict[str, Any] | None:
    """Mejor hecho por solape léxico; exige una coincidencia temática."""
    qwords = _content_words(query)
    if not qwords:
        return None
    qnorm = normalize_key(query)
    best: dict[str, Any] | None = None
    best_score = 0
    for fact in facts():
        score = 0
        for topic in fact.get("topics", []):
            tnorm = normalize_key(topic)
            if tnorm and tnorm in qnorm:
                score += 3 + len(tnorm.split())
        score += len(qwords & _content_words(fact.get("text", "")))
        score += len(qwords & set().union(*(_content_words(t) for t in fact.get("topics", [])))) \
            if fact.get("topics") else 0
        if score > best_score:
            best_score = score
            best = fact
    return best if best_score >= 3 else None


def vocabulary() -> tuple[str, ...]:
    """Vocabulario integrado (para rimas): sinónimos + palabras de hechos."""
    words: set[str] = set()
    for entry in synonym_index().values():
        words.update(entry.get("syn", []))
        words.update(entry.get("ant", []))
    words.update(synonym_index().keys())
    for fact in facts():
        words.update(_content_words(fact.get("text", "")))
    return tuple(sorted(w for w in words if len(w) >= 3))


# ------------------------------------------------------------- sílabas (es)
_STRONG = frozenset("aeoáéó")
_ACCENTED_WEAK = frozenset("íú")
_VOWELS = frozenset("aeiouáéíóúü")


def _is_hiatus(first: str, second: str) -> bool:
    """True si dos vocales vecinas forman sílabas distintas (hiato)."""
    if first in _ACCENTED_WEAK or second in _ACCENTED_WEAK:
        return True
    return first in _STRONG and second in _STRONG


def count_syllables(word: str) -> int:
    """Heurística de sílabas en español: grupos vocálicos con diptongo/hiato.

    La «u» muda de «que/gue» ante e/i no suena y se retira del cómputo.
    Es una estimación razonable, no una medición fonética.
    """
    cleaned = re.sub(r"[^a-záéíóúüñ]", "", str(word or "").lower())
    if not cleaned:
        return 0
    cleaned = re.sub(r"qu(?=[ei])", "q", cleaned)
    cleaned = re.sub(r"gu(?=[eiáéíóú])", "g", cleaned)
    total = 0
    prev_vowel: str | None = None
    for ch in cleaned:
        if ch in _VOWELS:
            if prev_vowel is None:
                total += 1
            elif _is_hiatus(prev_vowel, ch):
                total += 1
            prev_vowel = ch
        else:
            prev_vowel = None
    return total
