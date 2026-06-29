LLM_WEIGHT = 0.55
STYLOMETRIC_WEIGHT = 0.45
DISAGREEMENT_THRESHOLD = 0.35

AI_THRESHOLD = 0.75
HUMAN_THRESHOLD = 0.34


def combine_scores(llm_score: float, stylometric_score: float) -> tuple[float, str]:
    """
    Combine signal scores into a confidence score and attribution label.
    Returns (confidence, attribution) where confidence is in [0, 1]
    and attribution is one of: likely_ai, uncertain, likely_human.
    """
    base = LLM_WEIGHT * llm_score + STYLOMETRIC_WEIGHT * stylometric_score

    disagreement = abs(llm_score - stylometric_score)
    if disagreement > DISAGREEMENT_THRESHOLD:
        # Pull toward uncertain middle when signals conflict
        if llm_score >= 0.7 and stylometric_score <= 0.4:
            base = min(base, 0.74)
        else:
            base = 0.45 + (base - 0.5) * 0.4

    confidence = max(0.0, min(1.0, round(base, 3)))

    if confidence >= AI_THRESHOLD:
        attribution = "likely_ai"
    elif confidence <= HUMAN_THRESHOLD:
        attribution = "likely_human"
    else:
        attribution = "uncertain"

    return confidence, attribution
