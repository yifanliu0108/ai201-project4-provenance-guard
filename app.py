import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import audit_log
from labels import generate_label
from scoring import combine_scores
from signals.llm_signal import analyze_llm
from signals.stylometric_signal import analyze_stylometric

load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

audit_log.init_db()


@app.route("/")
def index():
    return jsonify({
        "service": "Provenance Guard API",
        "endpoints": {
            "POST /submit": "Submit text for attribution analysis",
            "POST /appeal": "Contest a classification",
            "GET /log": "View audit log entries",
        },
    })


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    creator_id = data.get("creator_id", "").strip()

    if not text:
        return jsonify({"error": "text is required"}), 400
    if not creator_id:
        return jsonify({"error": "creator_id is required"}), 400

    content_id = str(uuid.uuid4())

    llm_score = analyze_llm(text)
    stylometric_score = analyze_stylometric(text)
    confidence, attribution = combine_scores(llm_score, stylometric_score)
    label = generate_label(confidence, attribution)

    audit_log.write_submission(
        content_id=content_id,
        creator_id=creator_id,
        attribution=attribution,
        confidence=confidence,
        llm_score=llm_score,
        stylometric_score=stylometric_score,
        text=text,
    )

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label,
        "llm_score": llm_score,
        "stylometric_score": stylometric_score,
        "status": "classified",
    })


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = data.get("content_id", "").strip()
    creator_reasoning = data.get("creator_reasoning", "").strip()

    if not content_id:
        return jsonify({"error": "content_id is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning is required"}), 400

    entry = audit_log.update_appeal(content_id, creator_reasoning)
    if not entry:
        return jsonify({"error": "content_id not found"}), 404

    return jsonify({
        "content_id": content_id,
        "status": "under_review",
        "message": "Appeal received. Your content is now under human review.",
    })


@app.route("/log", methods=["GET"])
def log():
    return jsonify({"entries": audit_log.get_log()})


if __name__ == "__main__":
    app.run(debug=True, port=5001)
