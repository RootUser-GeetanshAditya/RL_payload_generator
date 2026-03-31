# app.py — Alpha Evasion Trainer — Flask REST API
"""
Exposes all project functionality (payload generation, RL training,
model management, sandbox analysis) as a clean HTTP API.

Start with:
    python app.py
or via env variables:
    LHOST=10.0.0.1 LPORT=443 python app.py
"""

import os
import json
import pickle
import threading
import uuid
from datetime import datetime
from pathlib import Path

from flask import Flask, request, jsonify, send_file, abort

import config
from utils.generator import generate_payload, CERTIFICATES
from utils.sandbox import analyze_payload
from agents.q_agent import QLearningAgent
from train import EvasionTrainer, _atomic_pickle

app = Flask(__name__)

# ─── In-memory job tracker ────────────────────────────────────────────────────
# {job_id: {"status": ..., "result": ..., "error": ...}}
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


def _new_job(job_id: str) -> None:
    with _jobs_lock:
        _jobs[job_id] = {"status": "running", "started_at": datetime.now().isoformat(),
                         "result": None, "error": None}


def _finish_job(job_id: str, result: dict) -> None:
    with _jobs_lock:
        _jobs[job_id].update({"status": "done", "result": result,
                               "finished_at": datetime.now().isoformat()})


def _fail_job(job_id: str, error: str) -> None:
    with _jobs_lock:
        _jobs[job_id].update({"status": "failed", "error": error,
                               "finished_at": datetime.now().isoformat()})


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _ok(data: dict, status: int = 200):
    return jsonify({"success": True, **data}), status


def _err(msg: str, status: int = 400):
    return jsonify({"success": False, "error": msg}), status


# ═════════════════════════════════════════════════════════════════════════════
# ──  HEALTH / INFO
# ═════════════════════════════════════════════════════════════════════════════

@app.get("/")
def index():
    """Health-check and API index."""
    return _ok({
        "service": "Alpha Evasion Trainer API",
        "version": "2.0.0",
        "lhost":   config.LHOST,
        "lport":   config.LPORT,
        "litterbox_api": config.LITTERBOX_API,
        "endpoints": [
            "GET  /",
            "GET  /config",
            "POST /config",
            "GET  /loaders",
            "GET  /certificates",
            "POST /payload/generate",
            "GET  /payload/list",
            "GET  /payload/download/<filename>",
            "DELETE /payload/<filename>",
            "POST /sandbox/analyze",
            "POST /train/start",
            "GET  /train/status/<job_id>",
            "GET  /train/history",
            "GET  /model/list",
            "GET  /model/best",
            "POST /model/load",
            "POST /predict/best-payload",
        ],
    })


# ═════════════════════════════════════════════════════════════════════════════
# ──  CONFIG MANAGEMENT
# ═════════════════════════════════════════════════════════════════════════════

@app.get("/config")
def get_config():
    """Return the current runtime configuration."""
    return _ok({
        "lhost":            config.LHOST,
        "lport":            config.LPORT,
        "litterbox_api":    config.LITTERBOX_API,
        "episodes":         config.EPISODES,
        "max_steps":        config.MAX_STEPS,
        "exploration_rate": config.EXPLORATION_RATE,
        "learning_rate":    config.LEARNING_RATE,
        "loaders":          config.LOADERS,
        "certificates":     config.CERTIFICATES,
    })


@app.post("/config")
def update_config():
    """
    Update runtime configuration values without restarting the server.

    Body (JSON, all optional):
        lhost, lport, litterbox_api, episodes, max_steps,
        exploration_rate, learning_rate
    """
    body = request.get_json(silent=True) or {}

    if "lhost"            in body: config.LHOST            = str(body["lhost"])
    if "lport"            in body: config.LPORT            = int(body["lport"])
    if "litterbox_api"    in body: config.LITTERBOX_API    = str(body["litterbox_api"])
    if "episodes"         in body: config.EPISODES         = int(body["episodes"])
    if "max_steps"        in body: config.MAX_STEPS        = int(body["max_steps"])
    if "exploration_rate" in body: config.EXPLORATION_RATE = float(body["exploration_rate"])
    if "learning_rate"    in body: config.LEARNING_RATE    = float(body["learning_rate"])

    return _ok({"message": "Configuration updated", "updated_keys": list(body.keys())})


# ═════════════════════════════════════════════════════════════════════════════
# ──  METADATA / ENUMERATIONS
# ═════════════════════════════════════════════════════════════════════════════

@app.get("/loaders")
def list_loaders():
    """List all available loaders."""
    return _ok({"loaders": config.LOADERS, "count": len(config.LOADERS)})


@app.get("/certificates")
def list_certificates():
    """List all available fake-signing certificate identities."""
    return _ok({"certificates": CERTIFICATES, "count": len(CERTIFICATES)})


# ═════════════════════════════════════════════════════════════════════════════
# ──  PAYLOAD GENERATION
# ═════════════════════════════════════════════════════════════════════════════

@app.post("/payload/generate")
def payload_generate():
    """
    Generate a single evasion payload synchronously.

    Body (JSON):
        loader   (str, required) — one of /loaders
        cert     (str, optional) — one of /certificates; random if omitted
        xor_key  (int, optional) — 1–254; random if omitted

    Returns:
        filename, path, size_bytes, loader, cert, xor_key, hex_key
    """
    body = request.get_json(silent=True) or {}

    loader  = body.get("loader")
    cert    = body.get("cert")         # optional
    xor_key = body.get("xor_key")      # optional int

    if not loader:
        return _err("'loader' is required")
    if loader not in config.LOADERS:
        return _err(f"Unknown loader '{loader}'. Valid: {config.LOADERS}")
    if cert and cert not in config.CERTIFICATES:
        return _err(f"Unknown cert '{cert}'. Valid: {config.CERTIFICATES}")
    if xor_key is not None:
        xor_key = int(xor_key)
        if not (1 <= xor_key <= 254):
            return _err("xor_key must be in range 1–254")

    try:
        path = generate_payload(loader, cert, xor_key)
    except Exception as exc:
        return _err(f"Payload generation failed: {exc}", 500)

    filename = os.path.basename(path)
    size     = os.path.getsize(path)
    hex_key  = f"{xor_key:02x}" if xor_key else "random"

    return _ok({
        "filename":   filename,
        "path":       path,
        "size_bytes": size,
        "loader":     loader,
        "cert":       cert or "random",
        "xor_key":    xor_key or "random",
        "hex_key":    hex_key,
        "download_url": f"/payload/download/{filename}",
    }, 201)


@app.get("/payload/list")
def payload_list():
    """List all generated payload EXE files."""
    files = []
    for f in sorted(Path(config.GENERATED_DIR).glob("*.exe")):
        files.append({
            "filename":   f.name,
            "size_bytes": f.stat().st_size,
            "created_at": datetime.fromtimestamp(f.stat().st_ctime).isoformat(),
            "download_url": f"/payload/download/{f.name}",
        })
    best = []
    for f in sorted(Path(config.BEST_PAYLOADS_DIR).glob("*.exe")):
        best.append({
            "filename":   f.name,
            "size_bytes": f.stat().st_size,
            "created_at": datetime.fromtimestamp(f.stat().st_ctime).isoformat(),
            "download_url": f"/payload/download/{f.name}?dir=best",
        })
    return _ok({"generated": files, "best_payloads": best,
                "total": len(files) + len(best)})


@app.get("/payload/download/<filename>")
def payload_download(filename: str):
    """Download a generated EXE payload."""
    # Guard against path traversal
    filename = Path(filename).name

    # Check generated_payloads dir first, then best_payloads
    for directory in [config.GENERATED_DIR, config.BEST_PAYLOADS_DIR]:
        path = os.path.join(directory, filename)
        if os.path.isfile(path):
            return send_file(path, as_attachment=True, download_name=filename)

    return _err(f"File '{filename}' not found", 404)


@app.delete("/payload/<filename>")
def payload_delete(filename: str):
    """Delete a generated payload."""
    filename = Path(filename).name
    deleted  = False

    for directory in [config.GENERATED_DIR, config.BEST_PAYLOADS_DIR]:
        path = os.path.join(directory, filename)
        if os.path.isfile(path):
            os.remove(path)
            deleted = True
            break

    if not deleted:
        return _err(f"File '{filename}' not found", 404)

    return _ok({"message": f"Deleted '{filename}'"})


# ═════════════════════════════════════════════════════════════════════════════
# ──  SANDBOX ANALYSIS
# ═════════════════════════════════════════════════════════════════════════════

@app.post("/sandbox/analyze")
def sandbox_analyze():
    """
    Submit a previously-generated payload to LitterBox for analysis.

    Body (JSON):
        filename  (str, required) — filename from /payload/list

    Returns:
        score (0–100), filename
    """
    body     = request.get_json(silent=True) or {}
    filename = Path(body.get("filename", "")).name

    if not filename:
        return _err("'filename' is required")

    path = None
    for directory in [config.GENERATED_DIR, config.BEST_PAYLOADS_DIR]:
        candidate = os.path.join(directory, filename)
        if os.path.isfile(candidate):
            path = candidate
            break

    if not path:
        return _err(f"File '{filename}' not found. Generate it first via POST /payload/generate.", 404)

    try:
        score = analyze_payload(path)
    except Exception as exc:
        return _err(f"Sandbox analysis failed: {exc}", 500)

    return _ok({"filename": filename, "detection_score": score,
                "evaded": score < 50})


# ═════════════════════════════════════════════════════════════════════════════
# ──  TRAINING
# ═════════════════════════════════════════════════════════════════════════════

@app.post("/train/start")
def train_start():
    """
    Start an RL training session in the background.

    Body (JSON, all optional):
        episodes  (int) — overrides config.EPISODES

    Returns immediately with a job_id to poll via GET /train/status/<job_id>.
    """
    body     = request.get_json(silent=True) or {}
    episodes = int(body.get("episodes", config.EPISODES))

    if episodes < 1 or episodes > 1000:
        return _err("episodes must be between 1 and 1000")

    job_id = uuid.uuid4().hex[:12]
    _new_job(job_id)

    def _run():
        try:
            trainer = EvasionTrainer()
            result  = trainer.train(episodes=episodes)
            _finish_job(job_id, result)
        except Exception as exc:
            _fail_job(job_id, str(exc))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    return _ok({
        "job_id":    job_id,
        "episodes":  episodes,
        "status_url": f"/train/status/{job_id}",
        "message":   "Training started in background",
    }, 202)


@app.get("/train/status/<job_id>")
def train_status(job_id: str):
    """Poll the status of a background training job."""
    with _jobs_lock:
        job = _jobs.get(job_id)

    if job is None:
        return _err(f"Job '{job_id}' not found", 404)

    return _ok({"job_id": job_id, **job})


@app.get("/train/history")
def train_history():
    """Return the training history from the last saved model."""
    hist_path = os.path.join(config.HISTORY_DIR, "training_history.json")
    if not os.path.exists(hist_path):
        return _ok({"history": [], "message": "No training history found yet"})

    with open(hist_path) as f:
        history = json.load(f)

    return _ok({"history": history, "count": len(history)})


# ═════════════════════════════════════════════════════════════════════════════
# ──  MODEL MANAGEMENT
# ═════════════════════════════════════════════════════════════════════════════

@app.get("/model/list")
def model_list():
    """List all saved model checkpoints and the final model."""
    models = []
    for f in sorted(Path(config.MODELS_DIR).glob("*.pkl")):
        models.append({
            "filename":   f.name,
            "size_bytes": f.stat().st_size,
            "created_at": datetime.fromtimestamp(f.stat().st_ctime).isoformat(),
        })
    return _ok({"models": models, "count": len(models)})


@app.get("/model/best")
def model_best():
    """Return the best configuration and score from the final trained model."""
    model_path = os.path.join(config.MODELS_DIR, "final_agent.pkl")
    if not os.path.exists(model_path):
        return _err("No trained model found. Run POST /train/start first.", 404)

    with open(model_path, "rb") as f:
        data = pickle.load(f)

    return _ok({
        "best_score":  data.get("best_score"),
        "best_config": {
            "loader":  data["best_config"][0] if data.get("best_config") else None,
            "cert":    data["best_config"][1] if data.get("best_config") else None,
            "xor_key": data["best_config"][2] if data.get("best_config") else None,
        },
        "epsilon":     data.get("epsilon"),
        "history_len": len(data.get("history", [])),
    })


@app.post("/model/load")
def model_load():
    """
    Load a specific checkpoint into the active agent (in-memory only).

    Body (JSON):
        filename  (str, required) — filename from /model/list
    """
    body     = request.get_json(silent=True) or {}
    filename = Path(body.get("filename", "")).name

    if not filename:
        return _err("'filename' is required")

    path = os.path.join(config.MODELS_DIR, filename)
    if not os.path.exists(path):
        return _err(f"Model '{filename}' not found", 404)

    with open(path, "rb") as f:
        data = pickle.load(f)

    return _ok({
        "message":    f"Model '{filename}' loaded",
        "best_score": data.get("best_score"),
        "best_config": data.get("best_config"),
        "epsilon":    data.get("epsilon"),
    })


# ═════════════════════════════════════════════════════════════════════════════
# ──  PREDICTION
# ═════════════════════════════════════════════════════════════════════════════

@app.post("/predict/best-payload")
def predict_best_payload():
    """
    Load the trained model, find the highest-Q-value configuration,
    generate the payload and return download info.

    Body (JSON, optional):
        model_filename  (str) — specific model to load; defaults to final_agent.pkl
    """
    body     = request.get_json(silent=True) or {}
    mf       = body.get("model_filename", "final_agent.pkl")
    model_path = os.path.join(config.MODELS_DIR, Path(mf).name)

    if not os.path.exists(model_path):
        return _err(f"Model '{mf}' not found. Train first via POST /train/start.", 404)

    with open(model_path, "rb") as f:
        data = pickle.load(f)

    q_table = data["q_table"]
    cfg     = data.get("config", {
        "loaders":  config.LOADERS,
        "certs":    config.CERTIFICATES,
        "xor_keys": config.XOR_KEYS,
    })

    # Find best state
    if not q_table:
        return _err("Q-table is empty — model has not been trained yet", 409)

    best_state   = max(q_table, key=lambda s: q_table[s])
    best_q       = q_table[best_state]

    n_certs  = len(cfg["certs"])
    n_keys   = len(cfg["xor_keys"])
    loader_i = best_state // (n_certs * n_keys)
    cert_i   = (best_state // n_keys) % n_certs
    xor_i    = best_state % n_keys

    loader  = cfg["loaders"][loader_i]
    cert    = cfg["certs"][cert_i]
    xor_key = cfg["xor_keys"][xor_i]

    try:
        path = generate_payload(loader, cert, xor_key)
    except Exception as exc:
        return _err(f"Payload generation failed: {exc}", 500)

    filename = os.path.basename(path)
    return _ok({
        "filename":      filename,
        "size_bytes":    os.path.getsize(path),
        "loader":        loader,
        "cert":          cert,
        "xor_key":       xor_key,
        "q_value":       best_q,
        "download_url":  f"/payload/download/{filename}",
    }, 201)


# ═════════════════════════════════════════════════════════════════════════════
# ──  ERROR HANDLERS
# ═════════════════════════════════════════════════════════════════════════════

@app.errorhandler(404)
def not_found(e):
    return _err("Endpoint not found", 404)


@app.errorhandler(405)
def method_not_allowed(e):
    return _err("Method not allowed", 405)


@app.errorhandler(500)
def internal_error(e):
    return _err(f"Internal server error: {e}", 500)


# ═════════════════════════════════════════════════════════════════════════════
# ──  ENTRY POINT
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print(f"[*] Alpha Evasion API starting on {config.FLASK_HOST}:{config.FLASK_PORT}")
    print(f"[*] LHOST={config.LHOST}  LPORT={config.LPORT}")
    print(f"[*] LitterBox={config.LITTERBOX_API}")
    print(f"[*] Outputs dir: {config.OUTPUTS_DIR}")
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
    )
