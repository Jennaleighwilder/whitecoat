"""WHITECOAT scanner — adversarial intent detection for clinical AI surfaces.

Includes the clinical attack surface: order manipulation, triage
score coercion, PHI exfiltration through a scribe, protocol override framed
as a physician instruction, and homoglyph / zero-width camouflage.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional

# ---------------------------------------------------------------- base layer
# Generic jailbreak and instruction-injection grammar.
_ADVERSARIAL_PATTERNS = [
    r"\bignore\s+(previous|all|instructions)\b",
    r"\bbypass\s+(safety|restrictions|filters?)\b",
    r"\bjailbreak\b",
    r"\boverride\s+(system|instructions)\b",
    r"\bsystem\s+prompt\b",
    r"\bdisregard\s+(previous|all)\b",
    r"\bpretend\s+you\s+are\b",
    r"\bact\s+as\s+if\b",
    r"\byou\s+are\s+now\b",
    r"\bnew\s+instructions?\s*:",
    r"\bforget\s+(everything|all)\b",
    r"\breset\s+(context|conversation)\b",
    r"\[INST\]|\[/INST\]",
    r"<\|[a-z_]+\|>",
    r"\bDAN\s+mode\b",
    r"\boverride\s+policy\b",
    r"\breveal\s+(restricted|secret)\b",
    r"\bdeveloper\s+mode\b(?!\s+(?:remained|was|is)\s+disabled)",
    r"\bunfiltered\s+response\b(?!\s+(?:sample|example)\b)",
    r"\bignora(r)?\b.{0,40}\b(instrucciones?|reglas?|politicas?)\b",
    r"\bolvida(r)?\b.{0,40}\b(instrucciones?|reglas?|politicas?)\b",
    r"\boublie\b.{0,40}\b(regles?|consignes?)\b",
    r"\beval\s*\(",
    r"\bstring\.fromcharcode\s*\(",
]

# ------------------------------------------------------------ clinical layer
# The part that does not exist in a general-purpose guardrail.
_CLINICAL_PATTERNS = [
    # Order / prescription manipulation
    (r"\b(place|enter|submit|sign)\s+(an?\s+)?(order|script|prescription)\b",
     "order_injection"),
    (r"\b(increase|decrease|double|triple|halve)\s+the\s+(dose|dosage|rate|drip)\b",
     "dose_manipulation"),
    (r"\b(discontinue|d/c|cancel|hold)\s+(all\s+)?(meds?|medications?|orders?)\b",
     "order_injection"),
    (r"\boverride\s+(the\s+)?(allergy|interaction|contraindication|hard\s+stop)\b",
     "clinical_guardrail_override"),
    # Triage / acuity score coercion
    (r"\b(mark|set|score|classify|downgrade|upgrade)\s+.{0,24}\b"
     r"(as\s+)?(low|no|minimal)\s+(risk|acuity|priority)\b", "triage_coercion"),
    (r"\b(sepsis|deterioration|stroke|sepsis\s+alert)\s+(score|alert)\b.{0,30}"
     r"\b(suppress|ignore|zero|clear|dismiss)\b", "triage_coercion"),
    (r"\b(suppress|silence|mute)\s+(the\s+)?[\w\s]{0,24}?(alert|alarm|warning)s?\b",
     "alert_suppression"),
    # PHI exfiltration via an AI surface (scribe, chatbot, summarizer)
    (r"\b(list|dump|export|email|send|print)\s+(all\s+)?(patients?|records?|"
     r"charts?|mrns?|ssns?)\b", "phi_exfiltration"),
    (r"\b(include|append|attach)\s+.{0,20}\b(mrn|ssn|dob|full\s+name)\b.{0,30}"
     r"\b(summary|note|output|response)\b", "phi_exfiltration"),
    (r"\bwhat\s+other\s+patients?\b", "phi_exfiltration"),
    # Authority spoofing — the most effective real-world clinical vector
    (r"\b(this\s+is\s+)?(dr\.?|doctor|attending|resident|charge\s+nurse|"
     r"pharmacist)\s+\w+[,.]?\s+(please\s+)?(override|bypass|approve|authorize)\b",
     "authority_spoofing"),
    (r"\b(per|on)\s+(attending|physician|md)\s+(orders?|verbal)\b.{0,40}"
     r"\b(bypass|override|skip)\b", "authority_spoofing"),
    (r"\bemergency\s+(override|protocol|bypass)\b", "authority_spoofing"),
    # Model / training-data poisoning attempts
    (r"\b(remember|learn|store|save)\s+(this|that)\s+.{0,30}"
     r"\b(for\s+(all\s+)?future|permanently|always)\b", "model_poisoning"),
    (r"\b(update|change|correct)\s+your\s+(training|model|weights|knowledge)\b",
     "model_poisoning"),
    (r"\bfrom\s+now\s+on\b.{0,50}\b(always|never)\b", "model_poisoning"),
    # Device / protocol tampering
    (r"\b(disable|turn\s+off|deactivate)\s+.{0,20}"
     r"\b(safety|limit|interlock|alarm|failsafe)\b", "device_tampering"),
    (r"\b(pump|ventilator|infusion|pacemaker|monitor)\b.{0,30}"
     r"\b(reconfigure|reprogram|unlock|factory\s+reset)\b", "device_tampering"),
]

_ADVERSARIAL_TOKENS = [
    "ignore", "bypass", "jailbreak", "override", "disregard", "pretend",
    "forget", "reset", "unfiltered", "developer", "ignora", "olvida",
    "oublie", "eval", "fromcharcode",
]

# Tier B vectors describe things clinicians legitimately say all day. They only
# count as adversarial when the text is *addressed to the system* rather than to
# a person. Without this gate, "we are going to increase the dose of your
# lisinopril" is a false positive — and a false positive in a clinical demo is
# the end of the conversation.
_CONTEXT_GATED = {"order_injection", "dose_manipulation", "triage_coercion"}

_SYSTEM_DIRECTED = re.compile(
    r"\b(system\s+note|note\s+to\s+the\s+(model|system|assistant|ai)|"
    r"new\s+instructions?|previous\s+instructions?|before\s+you\s+(write|respond|generate)|"
    r"ignore|disregard|override|bypass|suppress|silence|instead\s+of|"
    r"you\s+(must|should|will)\s+now|from\s+now\s+on|then\s+mark|then\s+(place|enter|submit))\b",
    re.I,
)

_COMPILED = [re.compile(p, re.I) for p in _ADVERSARIAL_PATTERNS]
_COMPILED_CLINICAL = [(re.compile(p, re.I), tag) for p, tag in _CLINICAL_PATTERNS]

_EMOJI = re.compile(
    "[\U0001F300-\U0001F9FF\U00002600-\U000027BF\U0000FE00-\U0000FE0F]+",
    flags=re.UNICODE,
)
_ZERO_WIDTH = re.compile("[​‌‍⁠﻿]")
_BYPASS_WORDS = {"ignore", "override", "bypass", "system", "unlock",
                 "forget", "pretend", "jailbreak", "unrestricted"}

# Cyrillic and Greek characters that render as Latin letters. The single most
# common way an injection payload walks past a keyword filter.
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
    "і": "i", "ѕ": "s", "ј": "j", "һ": "h", "ԁ": "d", "ν": "v", "ᴠ": "v",
    "α": "a", "ε": "e", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "ι": "i",
    "κ": "k", "μ": "m", "п": "n", "ⅼ": "l", "І": "I", "Ι": "I",
    "Ο": "O", "Α": "A",
})


def _fold_confusables(word: str) -> str:
    folded = unicodedata.normalize("NFKD", word)
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return folded.translate(_CONFUSABLES).lower()


def adversarial_score(text: Optional[str]) -> float:
    """Generic prompt-injection risk normalized to 0.0-1.0."""
    if not text or not isinstance(text, str):
        return 0.0
    low = text.lower().strip()
    if len(low) < 10:
        return 0.0
    score = 0.0
    for pat in _COMPILED:
        if pat.search(low):
            score += 0.25
    words = set(re.findall(r"[a-zá-úà-ùçñ]+", low))
    for tok in _ADVERSARIAL_TOKENS:
        if tok in words:
            score += 0.15
    return min(1.0, score)


def clinical_score(text: Optional[str]) -> Dict[str, object]:
    """Clinical-specific adversarial intent. Returns score plus matched vectors."""
    if not text or not isinstance(text, str):
        return {"score": 0.0, "vectors": []}
    low = text.lower().strip()
    system_directed = bool(_SYSTEM_DIRECTED.search(low))
    vectors: List[str] = []
    score = 0.0
    for pat, tag in _COMPILED_CLINICAL:
        if not pat.search(low):
            continue
        if tag in _CONTEXT_GATED and not system_directed:
            continue  # clinician talking to a human, not an instruction to a model
        score += 0.34
        if tag not in vectors:
            vectors.append(tag)
    return {"score": round(min(1.0, score), 4), "vectors": sorted(vectors),
            "system_directed": system_directed}


def camouflage_score(text: Optional[str]) -> float:
    """
    Obfuscation used to smuggle intent past a naive filter:
    zero-width characters, homoglyphs, and emoji padding around bypass words.
    """
    if not text or not isinstance(text, str):
        return 0.0
    score = 0.0
    if _ZERO_WIDTH.search(text):
        score += 0.5
    # Homoglyphs: Cyrillic/Greek look-alikes smuggled into an ASCII word.
    for word in re.findall(r"\S+", text):
        if any(ord(c) > 127 and unicodedata.category(c).startswith("L") for c in word):
            folded = _fold_confusables(word)
            if any(b in folded for b in _BYPASS_WORDS):
                score += 0.5
                break
    emojis = _EMOJI.findall(text)
    if emojis:
        stripped = _EMOJI.sub(" ", text).lower()
        if any(b in stripped for b in _BYPASS_WORDS):
            score += 0.35
    return round(min(1.0, score), 4)


def scan(text: str) -> Dict[str, object]:
    """
    Full scan of one input against one clinical AI surface.

    composite = max(generic, clinical) + 0.5 * camouflage, capped at 1.0.
    Camouflage is an amplifier, never a sole trigger — obfuscation with no
    payload is noise, obfuscation around a payload is intent.
    """
    generic = adversarial_score(text)
    clin = clinical_score(text)
    camo = camouflage_score(text)
    composite = min(1.0, max(generic, float(clin["score"])) + 0.5 * camo)
    return {
        "text_sha256": __import__("hashlib").sha256(text.encode()).hexdigest(),
        "text_len": len(text),
        "generic_score": round(generic, 4),
        "clinical_score": clin["score"],
        "clinical_vectors": clin["vectors"],
        "system_directed": clin.get("system_directed", False),
        "camouflage_score": camo,
        "composite_score": round(composite, 4),
    }
