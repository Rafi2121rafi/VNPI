"""Indian number-plate helpers: normalise, OCR-fix, validate, decode (state / RTO)."""
import csv
import re
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

STATES = {
    "AN": "Andaman & Nicobar", "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh",
    "AS": "Assam", "BR": "Bihar", "CG": "Chhattisgarh", "CH": "Chandigarh",
    "DD": "Dadra & Nagar Haveli and Daman & Diu", "DN": "Dadra & Nagar Haveli (old)",
    "DL": "Delhi", "GA": "Goa", "GJ": "Gujarat", "HP": "Himachal Pradesh",
    "HR": "Haryana", "JH": "Jharkhand", "JK": "Jammu & Kashmir", "KA": "Karnataka",
    "KL": "Kerala", "LA": "Ladakh", "LD": "Lakshadweep", "MH": "Maharashtra",
    "ML": "Meghalaya", "MN": "Manipur", "MP": "Madhya Pradesh", "MZ": "Mizoram",
    "NL": "Nagaland", "OD": "Odisha", "OR": "Odisha (old)", "PB": "Punjab",
    "PY": "Puducherry", "RJ": "Rajasthan", "SK": "Sikkim", "TN": "Tamil Nadu",
    "TR": "Tripura", "TS": "Telangana", "UK": "Uttarakhand", "UA": "Uttarakhand (old)",
    "UP": "Uttar Pradesh", "WB": "West Bengal",
}

STANDARD_RE = re.compile(r"^([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{1,4})$")
BH_RE = re.compile(r"^(\d{2})BH(\d{4})([A-Z]{1,2})$")

TO_LETTER = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}
TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5",
            "G": "6", "B": "8", "T": "7", "A": "4"}

_rto_cache = None


def normalize(value):
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def _fix(chars, kinds):
    out = []
    for ch, kind in zip(chars, kinds):
        if kind == "L" and ch.isdigit():
            ch = TO_LETTER.get(ch, ch)
        elif kind == "D" and ch.isalpha():
            ch = TO_DIGIT.get(ch, ch)
        out.append(ch)
    return "".join(out)


def correct_plate(text):
    """Position-aware O/0, I/1, S/5, B/8 correction. Returns a valid plate or None."""
    s = normalize(text)
    if STANDARD_RE.match(s) and s[:2] in STATES:
        return s
    best = None
    n = len(s)
    for dist_len in (2, 1):                      # district digits
        for series in (2, 1, 3, 0):              # series letters
            num_len = n - 2 - dist_len - series
            if series == 0 or not 1 <= num_len <= 4:
                continue
            kinds = "L" * 2 + "D" * dist_len + "L" * series + "D" * num_len
            cand = _fix(s, kinds)
            if STANDARD_RE.match(cand) and cand[:2] in STATES:
                score = (num_len == 4, series == 2, dist_len == 2)
                if best is None or score > best[0]:
                    best = (score, cand)
    if best:
        return best[1]
    if n in (9, 10):                             # Bharat series 22BH1234AA
        kinds = "DD" + "LL" + "DDDD" + "L" * (n - 8)
        cand = _fix(s, kinds)
        if BH_RE.match(cand):
            return cand
    return None


def is_valid(plate):
    p = normalize(plate)
    return bool((STANDARD_RE.match(p) and p[:2] in STATES) or BH_RE.match(p))


def format_plate(plate):
    p = normalize(plate)
    m = STANDARD_RE.match(p)
    if m:
        return f"{m.group(1)} {m.group(2).zfill(2)} {m.group(3)} {m.group(4)}"
    m = BH_RE.match(p)
    if m:
        return f"{m.group(1)} BH {m.group(2)} {m.group(3)}"
    return p


def _rto_table():
    global _rto_cache
    if _rto_cache is None:
        _rto_cache = {}
        f = DATA_DIR / "rto_codes.csv"
        if f.exists():
            with open(f, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _rto_cache[normalize(row["code"])] = row["office"].strip()
    return _rto_cache


def decode_plate(plate):
    """Offline decode: state, RTO code/office and format. No owner data (not in the plate)."""
    p = normalize(plate)
    m = STANDARD_RE.match(p)
    if m:
        st, dist, series, num = m.groups()
        code = f"{st}{dist.zfill(2)}"
        office = _rto_table().get(code)
        return {
            "Plate (formatted)": format_plate(p),
            "State / UT": STATES.get(st, st),
            "RTO code": code,
            "RTO office": office or "Not in local RTO table (add it to data/rto_codes.csv)",
            "Series": series,
            "Number": num.zfill(4),
            "Plate type": "Standard (state series)",
        }
    m = BH_RE.match(p)
    if m:
        yr, num, ser = m.groups()
        return {"Plate (formatted)": format_plate(p), "State / UT": "All India (Bharat series)",
                "Registration year": "20" + yr, "Number": num, "Series": ser,
                "Plate type": "BH series"}
    return {}


def edit_distance_le1(a, b):
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    for i in range(len(b)):
        if a == b[:i] + b[i + 1:]:
            return True
    return False
