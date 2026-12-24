"""Custom Excel/CSV database + optional licensed real-world provider."""
import json
import os
import re
import urllib.request
from pathlib import Path

import pandas as pd

from plate_utils import decode_plate, edit_distance_le1, normalize

PLATE_HINTS = ["registration", "regno", "vehiclenumber", "vehicleno", "numberplate",
               "licenseplate", "licenceplate", "platenumber", "plateno", "vehno"]


class VehicleDB:
    def __init__(self):
        self.mode = None            # "custom" | "real"
        self.df = None
        self.column = None
        self.filename = None
        self.index = {}

    # ---------- custom Excel / CSV ----------
    def read_file(self, path):
        ext = Path(path).suffix.lower()
        if ext in (".xlsx", ".xlsm", ".xls"):
            df = pd.read_excel(path, dtype=str)
        elif ext == ".csv":
            try:
                df = pd.read_csv(path, dtype=str)
            except UnicodeDecodeError:
                df = pd.read_csv(path, dtype=str, encoding="latin-1")
        else:
            raise ValueError("Unsupported file type. Use .xlsx, .xls or .csv")
        df.columns = [str(c).strip() for c in df.columns]
        df = df.fillna("")
        if df.empty:
            raise ValueError("The sheet has no data rows.")
        return df

    @staticmethod
    def guess_column(df):
        for col in df.columns:
            tok = re.sub(r"[^a-z]", "", col.lower())
            if any(h in tok for h in PLATE_HINTS):
                return col
        best, best_n = None, 0          # fall back: column that looks most like plates
        for col in df.columns:
            n = sum(bool(re.match(r"^[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{1,4}$", normalize(v)))
                    for v in df[col].head(200))
            if n > best_n:
                best, best_n = col, n
        return best

    def load(self, df, column, filename):
        if column not in df.columns:
            raise ValueError(f"Column '{column}' not found.")
        self.df, self.column, self.filename = df, column, filename
        self.index = {}
        for _, row in df.iterrows():
            key = normalize(row[column])
            if key:
                self.index.setdefault(key, []).append(row.to_dict())

    # ---------- lookup ----------
    def lookup(self, plate):
        """Returns dict(status, details, decoded, note)."""
        plate = normalize(plate)
        out = {"decoded": decode_plate(plate), "records": [], "match": "none", "note": ""}
        if self.mode == "custom":
            if plate in self.index:
                out["records"], out["match"] = self.index[plate], "exact"
            else:
                for key, rows in self.index.items():
                    if edit_distance_le1(plate, key):
                        out["records"], out["match"] = rows, "approximate"
                        out["note"] = (f"No exact match. Closest database plate is {key} "
                                       "(1 character differs - likely an OCR slip). Verify visually.")
                        break
            if not out["records"] and not out["note"]:
                out["note"] = "Plate not found in your uploaded database."
        elif self.mode == "real":
            rec, note = self._real_lookup(plate)
            if rec:
                out["records"], out["match"] = [rec], "api"
            out["note"] = note
        return out

    # ---------- real-world mode ----------
    @staticmethod
    def real_configured():
        return bool(os.environ.get("VEHICLE_API_URL"))

    def _real_lookup(self, plate):
        url = os.environ.get("VEHICLE_API_URL")
        if not url:
            return None, ("Real-world mode: state and RTO were decoded from the plate. Owner / vehicle "
                          "details are not public data - connect a licensed provider (see README, "
                          "VEHICLE_API_URL) or use a Custom Excel database.")
        try:
            req = urllib.request.Request(url.replace("{plate}", plate))
            key = os.environ.get("VEHICLE_API_KEY")
            if key:
                req.add_header(os.environ.get("VEHICLE_API_KEY_HEADER", "Authorization"), key)
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            flat = {}
            def walk(d, prefix=""):
                for k, v in d.items():
                    if isinstance(v, dict):
                        walk(v, f"{prefix}{k}.")
                    elif v not in (None, ""):
                        flat[f"{prefix}{k}"] = str(v)
            walk(data if isinstance(data, dict) else {"result": data})
            return flat, "Details returned by your configured provider."
        except Exception as exc:
            return None, f"Provider lookup failed: {exc}"
