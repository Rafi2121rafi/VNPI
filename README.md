# Indian Number Plate Recognition (VS Code · runs on localhost)

## Online version (Streamlit)
`streamlit_app.py` is the hosted front-end. Run it with `streamlit run streamlit_app.py`, or deploy this repo on
https://share.streamlit.io with `streamlit_app.py` as the main file. `app.py` is the local Flask version.
To use YOLO weights locally, install `requirements-local.txt`.

Detects the number plate in a photo or camera frame, **marks it in green**, reads it, and shows
owner / vehicle details from your database. Three tabs:

| Tab | What it does |
|---|---|
| **1 · Database** | Choose **Custom (Excel/CSV)** or **Real-world (any state)**. Upload your sheet (e.g. all `KA 51 XXXX` vehicles), pick the plate column, load. |
| **2 · Capture / Upload** | Choose **Upload image** (drag & drop, multiple files) or **Use camera**. Detection runs on each image. |
| **3 · Results** | Gallery of processed images (green box + plate text). **Click one** to open details: plate, state / RTO, owner name, vehicle info, plate crop. |

## How detection works (advanced pipeline)
1. **YOLO plate detector** (`models/plate.pt`, Ultralytics YOLOv8/11) finds the plate box.
2. **EasyOCR** reads the crop (handles 2-row scooter plates).
3. **Indian-plate validator**: fixes O/0, I/1, S/5, B/8 by position, checks state code
   (`KA`, `MH`, `DL`… and BH-series), formats as `KA 51 AB 1234`.
4. Database match: exact, else "approximate" if one character differs (flagged for you to verify).

If `models/plate.pt` is missing, the app still works using EasyOCR's text detector, and as a last
resort OpenCV + Tesseract. The status bar (top right) tells you which is active.

## Setup in VS Code
1. Install **Python 3.10 or 3.11** and VS Code (+ Python extension). Unzip, then **File → Open Folder**.
2. Terminal → New Terminal:
   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python app.py
   ```
   (Linux/macOS: `python3 -m venv .venv && source .venv/bin/activate`.) Or just double-click
   `run_windows.bat` / run `./run_linux_mac.sh`.
   If PowerShell blocks activation: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
3. Open **http://127.0.0.1:5000** (opens automatically). First run downloads EasyOCR models (internet needed once).
   Camera works on `localhost` after you allow permission.

### Get the YOLO plate model (recommended)
Download any YOLO **license-plate detection** weights (a `.pt` trained on number plates - search
"license plate detection yolov8" on Hugging Face / Roboflow Universe, ideally with Indian plates) and save as:
```
models/plate.pt
```
Restart the app; the status bar will show **YOLO plate model**. You can also fine-tune your own on Indian plates with `yolo train`.

## Database modes
### Custom database (Excel / CSV)
Any columns work; only the plate column is required. Auto-detected by header (Registration Number,
Vehicle No, Plate…). A sample with **fictional** KA51 data is in `data/sample_KA51_database.xlsx`
(button "Use sample KA51 database"). Replace with your own authorised records. Every column of the
matching row is shown in the details view.

### Real-world (any state)
Works for plates from **any Indian state**: state and RTO are decoded offline from the plate
(`data/rto_codes.csv` - add more RTO codes as needed).

**Important:** owner name and make/model are *not* encoded in a plate and there is no free public
database of them - they are held by the transport authorities (VAHAN) and are personal data.
So this mode returns owner/vehicle details only if you connect a **licensed / authorised provider**:

```powershell
$env:VEHICLE_API_URL = "https://your-provider.example/rc?number={plate}"
$env:VEHICLE_API_KEY = "your-key"
$env:VEHICLE_API_KEY_HEADER = "Authorization"   # optional, default Authorization
python app.py
```
`{plate}` is replaced with e.g. `KA51AB1234`. The JSON response is flattened and shown in the details view.
Check your provider's terms and Indian data-protection rules before using it.

## Project layout
```
app.py            Flask server + API          detector.py   YOLO / EasyOCR / OpenCV pipeline
database.py       Excel DB + provider hook    plate_utils.py  validate, correct, decode
templates/ static/  the 3-tab UI              data/  sample DB + RTO table
models/           put plate.pt here           make_sample_db.py  regenerates the sample Excel
```

## Tips & limits
- Best results: front/rear view, plate fully visible, sharp, not extremely angled.
- OCR can misread; always verify "Approximate match" results visually.
- Details are only as good as your database. Keep the app local (it binds to 127.0.0.1) and don't share personal data.
