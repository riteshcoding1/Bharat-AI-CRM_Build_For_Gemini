"""A confirmation is an exact utterance, never an AI interpretation of intent."""
import re
import unicodedata

ACCEPTED = frozenset({
    "सही है", "सही हैं", "ठीक है", "मंजूर है", "मंज़ूर है", "स्वीकार है",
    "sahi hai", "sahi hain", "theek hai", "thik hai", "manzoor hai", "manjur hai",
    "approve", "approved", "approve it", "accept", "accepted", "i approve",
})
PUNCT = re.compile(r"[.!?,।…;:]+$")

CASH_ACCEPTED = frozenset({
    "cash received", "cash mil gaya", "cash mil gaye", "nakad mil gaya", "nakad mil gaye",
    "कैश मिल गया", "कैश मिल गए", "नकद मिल गया", "नकद मिल गए", "नकद पैसे मिल गए",
})

def matches(value: str, accepted: frozenset[str]) -> bool:
    if not isinstance(value, str) or len(value)>120:
        return False
    text = " ".join(unicodedata.normalize("NFKC", value).casefold().strip().split())
    # Do not extract affirmative words from a correction, question, or longer sentence.
    if "?" in text or "¿" in text:
        return False
    return PUNCT.sub("",text).strip() in accepted

def is_voice_approval(value: str) -> bool:
    return matches(value, ACCEPTED)

def is_cash_voice_approval(value: str) -> bool:
    return matches(value, CASH_ACCEPTED)
