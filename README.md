# Provenance Guard

A backend API that classifies text submissions as likely human-written, likely AI-generated, or uncertain — with confidence scoring, transparency labels, appeals, rate limiting, and structured audit logging.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the repo root (never commit it):

```
GROQ_API_KEY=your_key_here
```

Run the server:

```bash
python app.py
```

The server runs on **http://localhost:5001** (port 5000 is reserved by macOS AirPlay Receiver).

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/submit` | POST | Submit text for attribution analysis |
| `/appeal` | POST | Contest a classification |
| `/log` | GET | View structured audit log entries |

### Example: Submit content

```bash
curl -s -X POST http://localhost:5001/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your text here...", "creator_id": "user-123"}' | python3 -m json.tool
```

### Example: Submit an appeal

```bash
curl -s -X POST http://localhost:5001/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "PASTE-CONTENT-ID", "creator_reasoning": "I wrote this myself..."}' | python3 -m json.tool
```

---

## Architecture Overview

When a creator submits text via `POST /submit`, the request flows through these components in order:

1. **Flask API** validates the JSON body (`text`, `creator_id`) and applies rate limiting.
2. **Signal 1 — LLM Classifier (Groq)** sends the text to `llama-3.3-70b-versatile` and returns an `llm_score` (0–1, higher = more likely AI).
3. **Signal 2 — Stylometric Heuristics** computes structural metrics (sentence length variance, type-token ratio, punctuation density, AI phrase density) and returns a `stylometric_score`.
4. **Confidence Scorer** combines both signals with weighted averaging and disagreement dampening when signals conflict.
5. **Label Generator** maps the confidence score to one of three transparency label texts.
6. **Audit Log (SQLite)** writes a structured entry with all scores, attribution, and timestamp.
7. **JSON Response** returns `content_id`, `attribution`, `confidence`, `label`, and individual signal scores.

For appeals, `POST /appeal` looks up the original entry by `content_id`, updates status to `under_review`, logs the creator's reasoning, and returns confirmation.

See `planning.md` for the full architecture diagram.

---

## Detection Signals

### Signal 1: LLM Classification (Groq)

**What it measures:** Semantic and stylistic coherence — whether the prose reads naturally human or exhibits AI patterns like formulaic transitions, balanced structure, and generic phrasing.

**Why I chose it:** LLMs are good at holistic semantic assessment. They catch polished, evenly structured text that "sounds like AI" even when individual statistics look normal.

**What it misses:** Lightly edited AI output where a human changed enough surface details to pass semantic review. Also struggles with very short texts and domain-specific jargon.

### Signal 2: Stylometric Heuristics (Pure Python)

**What it measures:** Four structural properties:
- Sentence length variance (AI → uniform; human → irregular)
- Type-token ratio / vocabulary diversity (AI → moderate reuse)
- Punctuation density (AI → consistent moderate density)
- AI phrase density (formulaic transitions like "Furthermore," "paradigm shift," "stakeholders")

**Why I chose it:** Structural signals are genuinely independent from semantic analysis. A text can read naturally to an LLM but still show statistical uniformity typical of generation.

**What it misses:** Formal human writing (academic papers, legal briefs) that mimics AI's polished uniformity. Poetry with repetition and simple vocabulary also triggers false positives on TTR and variance metrics.

---

## Confidence Scoring

Both signals produce a score in `[0.0, 1.0]` where higher = more likely AI-generated.

**Combination formula:**

```
base_score = 0.55 × llm_score + 0.45 × stylometric_score
```

**Disagreement dampening:** When signals differ by more than 0.35, the score is pulled toward the uncertain middle band. If the LLM flags high AI (≥ 0.7) but stylometrics say human (≤ 0.4), the combined score is capped at 0.74 — preventing high-confidence false positives on human writing that merely looks formal.

**Thresholds:**

| Confidence | Attribution | Label |
|------------|-------------|-------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.35 – 0.74 | `uncertain` | Uncertain |
| ≤ 0.34 | `likely_human` | High-confidence human |

**Validation:** I tested four deliberately chosen inputs spanning the confidence range. Scores vary meaningfully — not a constant or binary flip at 0.5.

### Example submissions

**High-confidence AI (confidence: 0.773)**

Text: *"In today's rapidly evolving digital landscape, artificial intelligence plays a crucial role... Furthermore, it is essential to delve into the multifaceted implications..."*

```
llm_score: 0.8, stylometric_score: 0.74 → confidence: 0.773 → likely_ai
```

**High-confidence human (confidence: 0.245)**

Text: *"ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it..."*

```
llm_score: 0.2, stylometric_score: 0.3 → confidence: 0.245 → likely_human
```

---

## Transparency Label

The label returned by `/submit` changes based on confidence score. Exact text for each variant:

### High-confidence AI (confidence ≥ 0.75)

> **Likely AI-generated** — Our analysis found strong patterns consistent with AI-written text (confidence: {score}%). This label is shown to help readers understand how the content was likely produced. Creators can appeal if they believe this is incorrect.

### Uncertain (0.35 ≤ confidence ≤ 0.74)

> **Attribution unclear** — Our signals did not fully agree on how this content was produced (confidence: {score}%). It may be human-written, AI-assisted, or AI-generated. We recommend treating this as unverified. Creators can submit an appeal for human review.

### High-confidence human (confidence ≤ 0.34)

> **Likely human-written** — This content shows patterns typical of human-authored writing (confidence: {score}%). No strong AI-generation signals were detected. This is an automated assessment, not a guarantee of authorship.

---

## Rate Limiting

The `/submit` endpoint is limited to **10 requests per minute** and **100 requests per day** per IP address.

**Reasoning:** A typical writer submits a few pieces per session — maybe 2–5 drafts in an hour while editing. Ten per minute allows rapid iteration during editing without blocking legitimate use. One hundred per day covers heavy users while preventing scripted flooding of the detection pipeline (which calls a paid LLM API per request). The daily cap is the primary abuse defense; the per-minute cap catches burst automation.

**Evidence (12 rapid requests — first 10 succeed, then 429):**

```
200
200
200
200
200
200
200
200
200
429
429
429
```

---

## Audit Log

Every submission and appeal is stored in SQLite. Retrieve entries via `GET /log`.

**Sample entries:**

```json
{
  "content_id": "a7210875-bd44-4984-8424-f60b5429329f",
  "creator_id": "test-ai-heavy",
  "timestamp": "2026-06-29T17:24:57.031808+00:00",
  "attribution": "likely_ai",
  "confidence": 0.773,
  "llm_score": 0.8,
  "stylometric_score": 0.74,
  "status": "classified",
  "text_preview": "In todays rapidly evolving digital landscape..."
}
```

```json
{
  "content_id": "d6bfb74b-2b33-49b2-a2fe-cd8b22427cb8",
  "creator_id": "test-human",
  "timestamp": "2026-06-29T17:23:56.508204+00:00",
  "attribution": "likely_human",
  "confidence": 0.245,
  "llm_score": 0.2,
  "stylometric_score": 0.3,
  "status": "under_review",
  "appeal_reasoning": "I wrote this myself from personal experience. I am a non-native English speaker and my writing style may appear more formal than typical.",
  "appeal_timestamp": "2026-06-29T17:23:59.204559+00:00",
  "text_preview": "ok so i finally tried that new ramen place downtown..."
}
```

```json
{
  "content_id": "0ec40785-4794-4b5c-bcd5-7a0a7f4c69b8",
  "creator_id": "test-formal",
  "timestamp": "2026-06-29T17:23:57.826241+00:00",
  "attribution": "uncertain",
  "confidence": 0.52,
  "llm_score": 0.7,
  "stylometric_score": 0.3,
  "status": "classified",
  "text_preview": "The relationship between monetary policy and asset price inflation..."
}
```

---

## Known Limitations

**Formal academic prose by human experts** is the most likely misclassification scenario. A human economist writing about monetary policy produces uniform sentence lengths, moderate vocabulary diversity, and consistent punctuation — exactly the statistical profile stylometric heuristics associate with AI. The LLM may also flag the polished, impersonal tone. Combined, this pushes borderline formal human writing into the "uncertain" or even "likely AI" band despite being original work. The disagreement dampening and appeals workflow exist specifically to handle this case.

---

## Spec Reflection

**How the spec helped:** The spec's emphasis on designing confidence thresholds *before* implementing scoring forced me to think about what 0.6 means to a user, not just as a number. That led directly to the three-band label system and the disagreement dampening rule — without the spec's false-positive hint, I would have defaulted to a simple weighted average that over-flagged formal human writing.

**Where implementation diverged:** I added an AI phrase density sub-metric to the stylometric signal beyond the three statistical metrics in my original planning doc. During testing, clearly AI-generated text with formulaic transitions scored too low on pure statistics because formal AI prose has decent vocabulary diversity. Adding phrase detection made the two signals more complementary and improved separation between clearly AI and clearly human inputs.

---

## AI Usage

**Instance 1 — Flask app scaffolding (Milestone 3):** I directed Cursor to generate the Flask app skeleton, Groq LLM signal function, and SQLite audit log based on my `planning.md` detection signals section and architecture diagram. The generated code used `.format()` on a prompt string containing JSON curly braces, causing a `KeyError` at runtime. I fixed this by escaping the braces (`{{` / `}}`) in the prompt template.

**Instance 2 — Stylometric tuning (Milestone 4):** I asked Cursor to implement the stylometric signal and confidence scoring. The initial version averaged all sub-metrics equally, which caused clearly AI text to land in the "uncertain" band because formal AI prose scored low on variance despite high LLM scores. I revised the weighting to give AI phrase detection 60% weight within the stylometric score and added disagreement dampening to cap high-confidence AI labels when signals conflict.

---

## Project Structure

```
├── app.py                  # Flask routes and orchestration
├── audit_log.py            # SQLite audit log
├── scoring.py              # Confidence score combination
├── labels.py               # Transparency label generation
├── signals/
│   ├── llm_signal.py       # Groq LLM classifier
│   └── stylometric_signal.py  # Structural heuristics
├── planning.md             # Architecture spec (written before code)
├── requirements.txt
└── README.md
```
