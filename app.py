import time
import uuid
import webbrowser
from pathlib import Path
from threading import Timer

import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request, send_from_directory

import detector
from database import VehicleDB

BASE = Path(__file__).parent
UPLOADS, PROCESSED = BASE / "uploads", BASE / "static" / "processed"
for d in (UPLOADS, PROCESSED):
    d.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
db = VehicleDB()
pending_df = {"df": None, "name": None}
results = []          # newest first


def err(msg, code=400):
    return jsonify({"ok": False, "error": msg}), code


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/status")
def status():
    return jsonify({
        "mode": db.mode, "file": db.filename, "rows": len(db.df) if db.df is not None else 0,
        "column": db.column, "real_api": db.real_configured(),
        "yolo": (BASE / "models" / "plate.pt").exists(), "results": len(results),
    })


@app.post("/api/db/mode")
def set_mode():
    mode = (request.json or {}).get("mode")
    if mode not in ("custom", "real"):
        return err("mode must be 'custom' or 'real'")
    db.mode = mode
    return jsonify({"ok": True, "mode": mode, "real_api": db.real_configured()})


@app.post("/api/db/upload")
def db_upload():
    f = request.files.get("file")
    if not f or not f.filename:
        return err("Choose an Excel / CSV file first.")
    path = UPLOADS / f"db_{uuid.uuid4().hex}{Path(f.filename).suffix.lower()}"
    f.save(path)
    try:
        df = db.read_file(path)
    except Exception as exc:
        return err(f"Could not read file: {exc}")
    pending_df.update(df=df, name=f.filename)
    return jsonify({"ok": True, "columns": list(df.columns), "guess": db.guess_column(df),
                    "rows": len(df), "preview": df.head(8).values.tolist()})


@app.post("/api/db/load")
def db_load():
    if pending_df["df"] is None:
        return err("Upload a file first.")
    try:
        db.load(pending_df["df"], (request.json or {}).get("column"), pending_df["name"])
    except Exception as exc:
        return err(str(exc))
    db.mode = "custom"
    return jsonify({"ok": True, "rows": len(db.df), "plates": len(db.index)})


@app.post("/api/db/use-sample")
def db_sample():
    p = BASE / "data" / "sample_KA51_database.xlsx"
    if not p.exists():
        return err("Run make_sample_db.py first.")
    df = db.read_file(p)
    db.load(df, db.guess_column(df), p.name)
    db.mode = "custom"
    return jsonify({"ok": True, "rows": len(df)})


@app.get("/api/db/sample-file")
def sample_file():
    return send_from_directory(BASE / "data", "sample_KA51_database.xlsx", as_attachment=True)


@app.post("/api/detect")
def detect():
    if db.mode is None:
        return err("Pick a database mode in the Database tab first (Custom Excel or Real-world).", 409)
    f = request.files.get("image")
    if not f:
        return err("No image received.")
    arr = np.frombuffer(f.read(), np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return err("Could not read that image.")
    t0 = time.time()
    dets, annotated, resized = detector.detect_plates(img)
    rid = uuid.uuid4().hex[:10]
    cv2.imwrite(str(PROCESSED / f"{rid}_original.jpg"), resized, [cv2.IMWRITE_JPEG_QUALITY, 92])
    cv2.imwrite(str(PROCESSED / f"{rid}_marked.jpg"), annotated, [cv2.IMWRITE_JPEG_QUALITY, 92])
    for d in dets:
        d["lookup"] = db.lookup(d["plate"])
        x1, y1, x2, y2 = d["box"]
        cv2.imwrite(str(PROCESSED / f"{rid}_{d['plate']}_crop.jpg"), resized[y1:y2, x1:x2])
    item = {"id": rid, "time": time.strftime("%H:%M:%S"), "source": f.filename or "camera",
            "marked": f"/static/processed/{rid}_marked.jpg",
            "original": f"/static/processed/{rid}_original.jpg",
            "detections": dets, "seconds": round(time.time() - t0, 2),
            "mode": db.mode, "engine": dict(detector.engine_info)}
    for d in dets:
        d["crop"] = f"/static/processed/{rid}_{d['plate']}_crop.jpg"
    results.insert(0, item)
    return jsonify({"ok": True, "result": item})


@app.get("/api/results")
def list_results():
    return jsonify(results)


@app.delete("/api/results")
def clear_results():
    results.clear()
    return jsonify({"ok": True})


if __name__ == "__main__":
    url = "http://127.0.0.1:5000"
    Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"\n  Open {url}\n")
    app.run(host="127.0.0.1", port=5000, debug=False)
