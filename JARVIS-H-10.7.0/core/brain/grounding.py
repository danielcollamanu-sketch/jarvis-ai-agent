"""Deterministic grounding audit (advisory): sources, numbers, certainty.

Complements core.brain.verification.ResponseVerifier instead of replacing
it: the verifier checks output contracts and tool-claim traceability,
while this audit applies the Claude-guide lesson about hallucinations —
answers that assert figures/dates with total certainty but no verifiable
source deserve a visible "weak grounding" note, and qualified answers
("no pude verificarlo", "es una estimación") are downgraded to ok.

It counts sources; it never claims to fact-check the truth of a statement
(`fact_checking` stays False, on purpose). Advisory only: it does not
trigger reviews, repairs, or block answers.
"""
from __future__ import annotations

import re
from typing import Any

_CITATION = re.compile(
    r"https?://\S+|www\.\S+|doi:\s*\S+|\[[^\]]+\]\(https?://|【[^】]+】|"
    r"\[FUENTE[^\]]*\]|\bseg[uú]n (?:el|la|los|las|nuestro|tu) "
    r"(?:documento|archivo|fuente|informe|biblioteca)\b", re.I)
_NUMBER = re.compile(
    r"(?<![\w.])\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?\s*(?:%|por ciento)?(?![\w])")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_CERTAINTY = (
    "sin duda alguna", "sin ninguna duda", "con total certeza", "definitivamente",
    "es un hecho que", "absolutamente cierto", "garantizado", "100% seguro",
    "cien por cien seguro", "totalmente seguro de que",
)
_QUALIFIED = re.compile(
    r"\b(no pude verificar\w*|no tengo (?:una )?fuente|sin fuente verificable|"
    r"es una estimaci[oó]n|seg[uú]n estimaciones|no est[aá] confirmado|"
    r"puede variar|aproximadamente|no dispongo de (?:una )?fuente)\b", re.I)
_REQUESTED_CITATIONS = re.compile(
    r"\b(cita fuentes|cita las fuentes|incluye referencias|incluye bibliograf[ií]a|"
    r"con fuentes|referencias bibliogr[aá]ficas|con citas)\b", re.I)

_RESEARCH_DOMAINS = {"research", "investigacion"}
_DATA_DOMAINS = {"research", "investigacion", "data"}


def grounding_audit(message: str, answer: str, *, domain: str = "",
                    category: str = "") -> dict[str, Any]:
    text = str(answer or "")
    lowered = text.lower()
    citations = len(_CITATION.findall(text))
    numeric_claims = len(_NUMBER.findall(text))
    year_mentions = len(set(_YEAR.findall(text)))
    certainty_flags = [phrase for phrase in _CERTAINTY if phrase in lowered]
    qualified = bool(_QUALIFIED.search(text))
    requested = bool(_REQUESTED_CITATIONS.search(str(message or "")))
    domain_key = (domain or category or "").strip().lower()

    issues: list[str] = []
    if citations == 0 and not qualified:
        if domain_key in _RESEARCH_DOMAINS and (numeric_claims >= 1 or year_mentions >= 1):
            issues.append("afirmaciones_con_datos_sin_fuentes")
        elif domain_key in _DATA_DOMAINS and numeric_claims >= 3:
            issues.append("cifras_sin_fuente")
        if requested:
            issues.append("citas_solicitadas_ausentes")
    if certainty_flags and citations == 0 and not qualified and numeric_claims >= 2:
        issues.append("certeza_absoluta_sin_respaldo")

    suggestions: list[str] = []
    if issues:
        suggestions.append(
            "Añade la fuente (URL o documento local) de cada cifra o afirmación "
            "importante, o indica explícitamente que no pudiste verificarla.")
    if certainty_flags:
        suggestions.append(
            "Modera las expresiones de certeza absoluta («sin duda», «definitivamente») "
            "si no hay evidencia citada que las sostenga.")

    return {
        "verdict": "review" if issues else "ok",
        "issues": list(dict.fromkeys(issues)),
        "suggestions": suggestions,
        "citation_count": citations,
        "numeric_claim_count": numeric_claims,
        "year_mention_count": year_mentions,
        "certainty_flags": certainty_flags,
        "qualified": qualified,
        "requested_citations": requested,
        "audit_type": "deterministic_grounding_audit",
        "fact_checking": False,
    }
