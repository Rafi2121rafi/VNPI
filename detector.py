"""Plate detection pipeline.

1. YOLO plate detector (models/plate.pt)  -> crop -> OCR      [advanced]
2. EasyOCR text detector (no YOLO weights) -> plate regex     [advanced fallback]
3. OpenCV contours + Tesseract                                 [last-resort fallback]
"""
import re
from pathlib import Path

import cv2
import numpy as np

from plate_utils import correct_plate, format_plate, is_valid, normalize

BASE = Path(__file__).parent
YOLO_WEIGHTS = BASE / "models" / "plate.pt"
ALLOW = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
GREEN = (0, 220, 0)

_yolo = _easy = None
_yolo_tried = _easy_tried = False
engine_info = {"detector": "?", "ocr": "?"}


def get_yolo():
    global _yolo, _yolo_tried
    if not _yolo_tried:
        _yolo_tried = True
        if YOLO_WEIGHTS.exists():
            try:
                from ultralytics import YOLO
                _yolo = YOLO(str(YOLO_WEIGHTS))
            except Exception as exc:
                print("[detector] YOLO unavailable:", exc)
    return _yolo


def get_easy():
    global _easy, _easy_tried
    if not _easy_tried:
        _easy_tried = True
        try:
            import easyocr
            _easy = easyocr.Reader(["en"], gpu=False)
        except Exception as exc:
            print("[detector] EasyOCR unavailable:", exc)
    return _easy


def _prep_variants(gray):
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) if gray.shape[1] < 400 else gray
    clahe = cv2.createCLAHE(2.0, (8, 8)).apply(gray)
    _, otsu = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return [gray, clahe, otsu, 255 - otsu]


def ocr_crop(crop_bgr):
    """OCR a plate crop. Returns (raw_text, confidence)."""
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    best = ("", 0.0)
    reader = get_easy()
    if reader is not None:
        engine_info["ocr"] = "EasyOCR"
        for v in _prep_variants(gray)[:2]:
            segs = reader.readtext(v, detail=1, allowlist=ALLOW)
            if not segs:
                continue
            # sort top->bottom, then left->right: handles 2-row scooter plates
            segs.sort(key=lambda s: (round(np.mean([p[1] for p in s[0]]) / max(8, v.shape[0] / 3)),
                                     np.mean([p[0] for p in s[0]])))
            text = "".join(s[1] for s in segs)
            conf = float(np.mean([s[2] for s in segs]))
            if correct_plate(text) and conf >= best[1] or (not best[0] and text):
                best = (text, conf)
            if correct_plate(text) and conf > 0.5:
                break
        return best
    try:
        import pytesseract
        engine_info["ocr"] = "Tesseract"
        for v in _prep_variants(gray):
            for psm in (7, 6):
                cfg = f"--psm {psm} -c tessedit_char_whitelist={ALLOW}"
                d = pytesseract.image_to_data(v, config=cfg, output_type=pytesseract.Output.DICT)
                words = [(w, float(c)) for w, c in zip(d["text"], d["conf"]) if w.strip() and float(c) > 0]
                if not words:
                    continue
                text = "".join(w for w, _ in words)
                conf = float(np.mean([c for _, c in words])) / 100
                if correct_plate(text):
                    return text, conf
                if conf > best[1]:
                    best = (text, conf)
    except Exception as exc:
        print("[detector] Tesseract unavailable:", exc)
    return best


def _pad(box, shape, p=0.06):
    x1, y1, x2, y2 = box
    h, w = shape[:2]
    dx, dy = (x2 - x1) * p, (y2 - y1) * p * 2
    return (max(0, int(x1 - dx)), max(0, int(y1 - dy)), min(w, int(x2 + dx)), min(h, int(y2 + dy)))


def boxes_yolo(img):
    model = get_yolo()
    if model is None:
        return None
    engine_info["detector"] = "YOLO (models/plate.pt)"
    res = model.predict(img, conf=0.25, verbose=False)[0]
    return [(tuple(map(int, b.xyxy[0].tolist())), float(b.conf[0])) for b in res.boxes]


def boxes_contour(img):
    """Classic CV plate localisation: edges -> rectangular contours with plate aspect ratio."""
    engine_info["detector"] = "OpenCV contours (fallback)"
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    scale = 1000 / max(gray.shape) if max(gray.shape) > 1000 else 1.0
    g = cv2.resize(gray, None, fx=scale, fy=scale) if scale != 1 else gray
    blur = cv2.bilateralFilter(g, 11, 17, 17)
    edges = cv2.Canny(blur, 30, 200)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (17, 3)))
    cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    out, area_img = [], g.shape[0] * g.shape[1]
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        ar = w / float(h or 1)
        if 0.001 * area_img < w * h < 0.3 * area_img and (1.8 < ar < 6.5 or 1.0 < ar < 1.8 and w * h > 0.01 * area_img):
            out.append(((int(x / scale), int(y / scale), int((x + w) / scale), int((y + h) / scale)), 0.3))
    out.sort(key=lambda b: -(b[0][2] - b[0][0]) * (b[0][3] - b[0][1]))
    return out[:8]


def boxes_text(img):
    """EasyOCR text-region detector (CRAFT) used when no YOLO weights are present."""
    reader = get_easy()
    if reader is None:
        return None
    engine_info["detector"] = "EasyOCR text detector (add models/plate.pt for YOLO)"
    horiz, free = reader.detect(img, text_threshold=0.5, low_text=0.3)
    boxes = []
    for x1, x2, y1, y2 in (horiz[0] if horiz else []):
        if (x2 - x1) > 40 and (y2 - y1) > 12:
            boxes.append(((int(x1), int(y1), int(x2), int(y2)), 0.3))
    return boxes


def detect_plates(img_bgr):
    """Returns (list of detections, annotated BGR image)."""
    h, w = img_bgr.shape[:2]
    if max(h, w) > 1600:
        s = 1600 / max(h, w)
        img_bgr = cv2.resize(img_bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)

    proposals = boxes_yolo(img_bgr)
    if not proposals:
        proposals = boxes_text(img_bgr) or boxes_contour(img_bgr)

    dets, seen = [], set()
    for box, dconf in proposals:
        x1, y1, x2, y2 = _pad(box, img_bgr.shape)
        crop = img_bgr[y1:y2, x1:x2]
        if crop.size == 0:
            continue
        raw, oconf = ocr_crop(crop)
        plate = correct_plate(raw)
        if not plate or plate in seen:
            continue
        seen.add(plate)
        dets.append({"plate": plate, "formatted": format_plate(plate), "raw": raw,
                     "box": [x1, y1, x2, y2], "det_conf": round(dconf, 3),
                     "ocr_conf": round(float(oconf), 3), "valid": is_valid(plate)})

    annotated = img_bgr.copy()
    thick = max(2, int(round(max(annotated.shape[:2]) / 350)))
    for d in dets:
        x1, y1, x2, y2 = d["box"]
        cv2.rectangle(annotated, (x1, y1), (x2, y2), GREEN, thick)
        label = d["formatted"]
        fs = max(0.6, thick * 0.3)
        (tw, th), bl = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, fs, thick)
        ty = y1 - 6 if y1 - th - 12 > 0 else y2 + th + 10
        cv2.rectangle(annotated, (x1, ty - th - 6), (x1 + tw + 8, ty + bl), GREEN, -1)
        cv2.putText(annotated, label, (x1 + 4, ty - 2), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 0, 0), thick)
    return dets, annotated, img_bgr
