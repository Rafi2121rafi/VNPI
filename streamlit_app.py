"""Streamlit front-end (for hosting on Streamlit Community Cloud).

Reuses the same detector.py / database.py / plate_utils.py as the Flask app (app.py).
Run locally:  streamlit run streamlit_app.py
"""
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
import streamlit as st

import detector
from database import VehicleDB

BASE = Path(__file__).parent
SAMPLE = BASE / "data" / "sample_KA51_database.xlsx"

st.set_page_config(page_title="Indian Number Plate Recognition", page_icon="🚘", layout="wide")

# one database and result list per visitor, so users never see each other's data
if "db" not in st.session_state:
    st.session_state.db = VehicleDB()
    st.session_state.results = []
db = st.session_state.db
results = st.session_state.results


def rgb(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def process(data, name):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        st.error(f"Could not read {name}")
        return
    t0 = time.time()
    dets, marked, resized = detector.detect_plates(img)
    for d in dets:
        x1, y1, x2, y2 = d["box"]
        d["crop"] = rgb(resized[y1:y2, x1:x2])
        d["lookup"] = db.lookup(d["plate"])
    results.insert(0, {"source": name, "marked": rgb(marked), "detections": dets,
                       "seconds": round(time.time() - t0, 2)})
    del results[10:]  # keep memory low on the free tier


def table(mapping):
    st.table([{"Field": k, "Value": str(v)} for k, v in mapping.items()])


st.title("Indian Number Plate Recognition")
tab_db, tab_cap, tab_res = st.tabs(["1 · Database", "2 · Capture / Upload", "3 · Results"])

with tab_db:
    choice = st.radio("Database mode", ["Custom (Excel / CSV)", "Real-world (any state)"])
    if choice.startswith("Custom"):
        db.mode = "custom"
        if st.button("Use sample KA51 database (fictional data)"):
            df = db.read_file(SAMPLE)
            db.load(df, db.guess_column(df), SAMPLE.name)
        st.download_button("Download sample sheet", SAMPLE.read_bytes(), SAMPLE.name)
        up = st.file_uploader("Or upload your own sheet", type=["xlsx", "xls", "csv"])
        if up:
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / ("db" + Path(up.name).suffix.lower())
                    path.write_bytes(up.getvalue())
                    df = db.read_file(path)
                cols = list(df.columns)
                guess = db.guess_column(df)
                col = st.selectbox("Plate number column", cols,
                                   index=cols.index(guess) if guess in cols else 0)
                if st.button("Load this database"):
                    db.load(df, col, up.name)
            except Exception as exc:
                st.error(f"Could not read file: {exc}")
        if db.df is not None:
            st.success(f"Loaded {db.filename}: {len(db.df)} rows (column: {db.column})")
        else:
            st.info("No database loaded yet.")
    else:
        db.mode = "real"
        st.info("State and RTO are decoded from the plate. Owner details are not public data.")

with tab_cap:
    source = st.radio("Input", ["Upload image", "Use camera"], horizontal=True)
    if source == "Upload image":
        files = st.file_uploader("Vehicle photos", type=["jpg", "jpeg", "png", "webp", "bmp"],
                                 accept_multiple_files=True)
    else:
        shot = st.camera_input("Take a photo of the vehicle")
        files = [shot] if shot else []
    if st.button("Detect number plates", type="primary", disabled=not files):
        with st.spinner("Detecting... the first run downloads the OCR models"):
            for f in files:
                process(f.getvalue(), f.name)
        st.success("Done. Open the Results tab.")

with tab_res:
    if not results:
        st.info("No results yet.")
    elif st.button("Clear results"):
        results.clear()
        st.rerun()
    for i, item in enumerate(results):
        n = len(item["detections"])
        with st.expander(f"{item['source']} · {n} plate(s) · {item['seconds']} s", expanded=i == 0):
            st.image(item["marked"], width="stretch")
            if not n:
                st.warning("No valid Indian plate found. Try a sharper, straighter photo.")
            for d in item["detections"]:
                look = d["lookup"]
                st.subheader(d["formatted"])
                st.image(d["crop"], width=300)
                st.caption(f"OCR confidence {d['ocr_conf']:.0%} · raw text: {d['raw']}")
                if look["note"]:
                    st.warning(look["note"])
                table(look["decoded"])
                for rec in look["records"]:
                    table(rec)
