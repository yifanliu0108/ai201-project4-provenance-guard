# Provenance Guard — Planning Spec

## Detection Signals

### Signal 1: LLM Classification (Groq — llama-3.3-70b-versatile)

**What it measures:** Semantic and stylistic coherence — whether the text reads as naturally human-authored or exhibits patterns typical of AI-generated prose (formulaic transitions, balanced structure, generic phrasing).

**Output:** A float `llm_score` in `[0.0, 1.0]` where higher values mean more likely AI-generated. The model is prompted to return a JSON object with `score` and `reasoning`.

**Why it differs between human and AI:** LLMs tend to produce grammatically polished, evenly structured text with predictable transition phrases ("Furthermore," "It is important to note"). Human writing is messier — idiosyncratic phrasing, uneven rhythm, personal voice.

**Blind spots:** Cannot reliably distinguish lightly edited AI output from original human writing. May false-positive on non-native speakers or formal academic prose that mimics AI's polished style.

### Signal 2: Stylometric Heuristics (Pure Python)

**What it measures:** Structural statistical properties of the text:
1. **Sentence length variance** — AI text tends toward uniform sentence lengths; human writing varies more.
2. **Type-token ratio (TTR)** — vocabulary diversity; AI often reuses common words.
3. **Punctuation density** — ratio of punctuation marks to words; AI tends toward moderate, consistent punctuation.

**Output:** A float `stylometric_score` in `[0.0, 1.0]` where higher values mean more likely AI-generated. Each sub-metric is normalized to `[0, 1]` and averaged.

**Why it differs between human and AI:** AI generation produces statistically smoother text — lower variance, moderate vocabulary diversity, consistent punctuation patterns. Human writing, especially casual or emotional text, shows higher variance and irregularity.

**Blind spots:** Formal human writing (academic papers, legal text) may score as AI-like due to uniform structure. Poetry with repetition and simple vocabulary may also trigger false positives.

### Combining Signals

```
base_score = 0.55 * llm_score + 0.45 * stylometric_score
```

If signals disagree significantly (`|llm_score - stylometric_score| > 0.35`), the combined score is pulled toward the uncertain middle band (0.45–0.55) to avoid high-confidence false positives when one signal alone would over-flag content.

Final `confidence` is clamped to `[0.0, 1.0]`.

---

## Uncertainty Representation

**What does 0.6 mean?** A score of 0.6 means "moderately likely AI-generated, but not conclusive." The system leans toward AI but acknowledges the signals may not fully agree. This maps to the **uncertain** label band.

**Thresholds:**

| Range | Attribution | Label variant |
|-------|-------------|---------------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.35 – 0.74 | `uncertain` | Uncertain |
| ≤ 0.34 | `likely_human` | High-confidence human |

**False-positive asymmetry:** When the LLM score is high (≥ 0.7) but stylometric score is low (≤ 0.4), the disagreement dampening rule prevents the combined score from reaching the high-confidence AI threshold (0.75). This keeps borderline human writing out of the harshest label category.

---

## Transparency Label Design

### High-confidence AI (confidence ≥ 0.75)

> **Likely AI-generated** — Our analysis found strong patterns consistent with AI-written text (confidence: {score}%). This label is shown to help readers understand how the content was likely produced. Creators can appeal if they believe this is incorrect.

### Uncertain (0.35 ≤ confidence ≤ 0.74)

> **Attribution unclear** — Our signals did not fully agree on how this content was produced (confidence: {score}%). It may be human-written, AI-assisted, or AI-generated. We recommend treating this as unverified. Creators can submit an appeal for human review.

### High-confidence human (confidence ≤ 0.34)

> **Likely human-written** — This content shows patterns typical of human-authored writing (confidence: {score}%). No strong AI-generation signals were detected. This is an automated assessment, not a guarantee of authorship.

---

## Appeals Workflow

**Who can appeal:** Any creator who received a classification they disagree with, identified by `content_id` from their `/submit` response.

**Required input:** `content_id` and `creator_reasoning` (free-text explanation of why they believe the classification is wrong).

**System actions on appeal:**
1. Look up the original classification entry by `content_id`.
2. Update the content's `status` from `"classified"` to `"under_review"`.
3. Append `appeal_reasoning` and `appeal_timestamp` to the audit log entry.
4. Return confirmation with updated status.

**Reviewer queue view:** A human reviewer opening the appeal queue would see: original text, original attribution, confidence score, both signal scores, creator's reasoning, and timestamp of the appeal.

---

## Anticipated Edge Cases

1. **Formal academic prose by a human expert** — Stylometric heuristics may score high (uniform sentence length, low variance, consistent punctuation) while the LLM may also flag polished structure. Combined score may land in uncertain or even likely-AI territory despite being human-written. Mitigation: disagreement dampening and the appeals workflow.

2. **Poetry with heavy repetition and simple vocabulary** — Low type-token ratio and uniform line lengths mimic AI statistical patterns. The stylometric signal may false-positive even when the LLM correctly identifies poetic intent. Mitigation: uncertain band and appeals.

3. **Lightly edited AI output** — A human who lightly edits ChatGPT output may pass the LLM signal but still show AI-like stylometrics. Score should land in the uncertain band rather than high-confidence AI.

4. **Very short text (< 50 words)** — Insufficient data for reliable stylometric analysis. The system still runs but scores may be less meaningful; stylometric sub-metrics default toward neutral (0.5).

---

## Architecture

When a creator submits text via `POST /submit`, the Flask API validates the request, runs Signal 1 (Groq LLM) and Signal 2 (stylometric heuristics) in sequence, combines scores into a confidence value, maps that to an attribution label and transparency text, writes a structured entry to the SQLite audit log, and returns the full result. When a creator disputes a classification via `POST /appeal`, the system looks up the original entry, updates its status to `under_review`, logs the appeal reasoning alongside the original decision, and returns confirmation.

```
SUBMISSION FLOW
===============

Client                Flask API           Signal 1 (LLM)      Signal 2 (Stylometric)
  |                       |                     |                      |
  |-- POST /submit ------>|                     |                      |
  |   {text, creator_id}  |                     |                      |
  |                       |-- raw text -------->|                      |
  |                       |<-- llm_score -------|                      |
  |                       |-- raw text ------------------------------->|
  |                       |<-- stylometric_score ---------------------|
  |                       |                     |                      |
  |                       |  Confidence Scorer (combines scores)       |
  |                       |  Label Generator (maps score → label text) |
  |                       |  Audit Log (SQLite — writes entry)         |
  |                       |                     |                      |
  |<-- JSON response -----|                     |                      |
  |   {content_id,        |                     |                      |
  |    attribution,       |                     |                      |
  |    confidence, label} |                     |                      |

APPEAL FLOW
===========

Client                Flask API           Content Store       Audit Log
  |                       |                     |                  |
  |-- POST /appeal ------>|                     |                  |
  |   {content_id,        |                     |                  |
  |    creator_reasoning} |                     |                  |
  |                       |-- lookup content -->|                  |
  |                       |-- update status --->|                  |
  |                       |   "under_review"    |                  |
  |                       |-- log appeal ----------------------->|
  |<-- confirmation ------|                     |                  |
```

### API Surface

| Endpoint | Method | Input | Output |
|----------|--------|-------|--------|
| `/submit` | POST | `{text, creator_id}` | `{content_id, attribution, confidence, label, llm_score, stylometric_score, status}` |
| `/appeal` | POST | `{content_id, creator_reasoning}` | `{content_id, status, message}` |
| `/log` | GET | — | `{entries: [...]}` |

---

## AI Tool Plan

### M3 — Submission endpoint + first signal

**Spec sections provided:** Detection Signals (Signal 1) + Architecture diagram.

**Request:** Generate Flask app skeleton with `POST /submit`, Groq LLM signal function returning `llm_score`, SQLite audit log helper, and `GET /log`. Placeholder confidence and label for now.

**Verification:** Test `/submit` with curl; confirm JSON response has `content_id`, `attribution`, `confidence`, `label`. Confirm `/log` returns structured entries with `llm_score` and timestamp.

### M4 — Second signal + confidence scoring

**Spec sections provided:** Detection Signals (Signal 2) + Uncertainty Representation + Architecture diagram.

**Request:** Generate stylometric signal function and confidence scoring logic matching the weighted combination and disagreement dampening rules. Wire both signals into `/submit`.

**Verification:** Submit the 4 test inputs from the project spec. Confirm clearly-AI text scores ≥ 0.75, clearly-human scores ≤ 0.35, borderline cases land in uncertain band. Check audit log records both signal scores.

### M5 — Production layer

**Spec sections provided:** Transparency Label Design + Appeals Workflow + Architecture diagram.

**Request:** Generate label generation function mapping scores to the three exact label variants, `POST /appeal` endpoint, and Flask-Limiter on `/submit` (10/minute, 100/day).

**Verification:** Confirm all three label variants are reachable. Submit an appeal and verify status changes to `under_review` in `/log`. Run 12 rapid requests and confirm 429 responses after the 10th.
