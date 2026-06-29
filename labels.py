AI_THRESHOLD = 0.75
HUMAN_THRESHOLD = 0.34


def generate_label(confidence: float, attribution: str) -> str:
    pct = int(round(confidence * 100))

    if attribution == "likely_ai":
        return (
            f"**Likely AI-generated** — Our analysis found strong patterns consistent "
            f"with AI-written text (confidence: {pct}%). This label is shown to help "
            f"readers understand how the content was likely produced. Creators can appeal "
            f"if they believe this is incorrect."
        )

    if attribution == "likely_human":
        return (
            f"**Likely human-written** — This content shows patterns typical of "
            f"human-authored writing (confidence: {pct}%). No strong AI-generation "
            f"signals were detected. This is an automated assessment, not a guarantee "
            f"of authorship."
        )

    return (
        f"**Attribution unclear** — Our signals did not fully agree on how this content "
        f"was produced (confidence: {pct}%). It may be human-written, AI-assisted, or "
        f"AI-generated. We recommend treating this as unverified. Creators can submit "
        f"an appeal for human review."
    )
