import math
import re


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[.!?]+", text)
    return [s.strip() for s in parts if s.strip()]


def _sentence_length_variance_score(sentences: list[str]) -> float:
    """Low variance → AI-like (high score). High variance → human-like (low score)."""
    if len(sentences) < 2:
        return 0.5

    lengths = [len(s.split()) for s in sentences]
    mean = sum(lengths) / len(lengths)
    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    std_dev = math.sqrt(variance)

    # AI text typically has std_dev < 4; human casual writing often > 8
    if std_dev < 3:
        return 0.85
    if std_dev < 5:
        return 0.65
    if std_dev < 8:
        return 0.45
    return 0.2


def _type_token_ratio_score(text: str) -> float:
    """Low TTR → AI-like (high score). High TTR → human-like (low score)."""
    words = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    if len(words) < 5:
        return 0.5

    ttr = len(set(words)) / len(words)
    if ttr < 0.45:
        return 0.8
    if ttr < 0.55:
        return 0.6
    if ttr < 0.65:
        return 0.4
    return 0.2


def _punctuation_density_score(text: str) -> float:
    """Moderate, consistent punctuation → AI-like. Irregular → human-like."""
    words = re.findall(r"\b\w+\b", text)
    if not words:
        return 0.5

    punct_count = len(re.findall(r"[,;:\-—()\"']", text))
    density = punct_count / len(words)

    if 0.08 <= density <= 0.18:
        return 0.7
    if density < 0.05 or density > 0.25:
        return 0.25
    return 0.45


AI_PHRASES = [
    "it is important to note",
    "furthermore",
    "moreover",
    "in conclusion",
    "paradigm shift",
    "it is essential",
    "it is equally",
    "stakeholders",
    "in today's",
    "plays a crucial role",
    "delve into",
    "landscape",
    "multifaceted",
    "comprehensive",
    "utilize",
    "leverage",
    "facilitate",
    "in order to",
    "as a result",
    "on the other hand",
]


def _ai_phrase_score(text: str) -> float:
    """High density of formulaic AI transition phrases → AI-like."""
    lower = text.lower()
    hits = sum(1 for phrase in AI_PHRASES if phrase in lower)
    if hits >= 3:
        return 0.9
    if hits >= 2:
        return 0.75
    if hits >= 1:
        return 0.55
    return 0.2


def analyze_stylometric(text: str) -> float:
    """Return stylometric_score in [0.0, 1.0]; higher = more likely AI-generated."""
    if len(text.split()) < 10:
        return 0.5

    sentences = _split_sentences(text)
    scores = [
        _sentence_length_variance_score(sentences),
        _type_token_ratio_score(text),
        _punctuation_density_score(text),
        _ai_phrase_score(text),
    ]
    phrase = _ai_phrase_score(text)
    structural = sum(scores[:3]) / 3
    # Phrase detection is a strong AI indicator; weight it heavily
    return 0.4 * structural + 0.6 * phrase
