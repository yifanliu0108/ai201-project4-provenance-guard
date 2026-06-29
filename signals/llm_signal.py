import json
import os
import re

from groq import Groq

MODEL = "llama-3.3-70b-versatile"

PROMPT = """You are an expert at distinguishing AI-generated text from human-written text.

Analyze the following text and assess how likely it is to be AI-generated.

Respond with ONLY a JSON object in this exact format:
{{"score": <float between 0.0 and 1.0>, "reasoning": "<one sentence explanation>"}}

Where score means:
- 0.0 = almost certainly human-written
- 1.0 = almost certainly AI-generated
- 0.5 = genuinely uncertain

Text to analyze:
---
{text}
---"""


def analyze_llm(text: str) -> float:
    """Return llm_score in [0.0, 1.0]; higher = more likely AI-generated."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": PROMPT.format(text=text[:4000])}],
        temperature=0.1,
        max_tokens=150,
    )

    raw = response.choices[0].message.content.strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return 0.5

    try:
        data = json.loads(match.group())
        score = float(data["score"])
        return max(0.0, min(1.0, score))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return 0.5
