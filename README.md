# VIGIL-GATE: Real-World Vehicle Detection & Number Plate Authorization System

A real-time Automated Number Plate Recognition (ANPR) and gate access control system built with **YOLOv8**, **EasyOCR**, **OpenCV**, **FastAPI**, and **React**.

---

## 🏗️ Architecture: How It Works

![VIGIL-GATE architecture](docs/architecture.svg)

1. **Video in.** Frames come from an RTSP camera, a webcam, an uploaded video or the built-in demo feed.
2. **Find the vehicle.** YOLOv8 (`yolov8n.pt`) detects cars, bikes, trucks and buses, and the tracker gives each one a `track_id` so it is followed across frames.
3. **Find the plate.** The trained plate detector (`backend/models/plate_best.pt`) crops the number plate, with a contour search as fallback. Blurry or low-contrast crops are dropped.
4. **Read the plate.** The crop is cleaned up (CLAHE, deskew, upscale) and read by EasyOCR. Readings from several frames are combined character by character, then normalized to Indian formats (`MH 12 AB 1234`, `22 BH 1234 AA`).
5. **Decide.** The plate is matched against the whitelist. **AUTHORIZED** opens the barrier, **UNKNOWN** raises an alert, and **LOW CONFIDENCE** waits for a guard.
6. **Record and show.** Every event is saved to SQLite with a snapshot and pushed over WebSocket to the React dashboard, which also shows the live video.

---

## 🚀 Key Features

1. **Multi-Source Video Ingestion**:
   - Ingests from IP CCTV Cameras (RTSP), Webcams, uploaded video recordings, or the built-in demo feed (built from the real sample photos).
2. **Deep Learning Vehicle & License Plate Detection**:
   - **YOLOv8** vehicle detection (Cars, SUVs, Motorcycles, Trucks, Buses) with Centroid & IoU Multi-Object Tracking (`track_id`).
   - Morphological & gradient-based Plate Localization with Region of Interest (ROI) extraction.
3. **Plate Quality Check**:
   - Automatic Laplacian variance sharpness filter, contrast inspection, and aspect ratio validation to discard blurry or unusable frames.
4. **Computer Vision Preprocessing & OCR**:
   - CLAHE contrast enhancement, bilateral denoising, affine deskewing (angle correction), and Otsu binarization.
   - Deep Learning OCR engine with alphanumeric allowlists.
5. **Multi-Frame Temporal Voting**:
   - Aggregates readings across multiple consecutive frames for approaching vehicles.
   - Positional character frequency and confidence voting eliminate single-frame misreads.
6. **Indian Registration Format Normalization**:
   - Standard formats (`MH 12 AB 1234`, `DL 01 C 4321`, `KA 03 MG 4567`).
   - Bharat Series (`22 BH 1234 AA`).
   - Character disambiguation (automatically corrects contextual confusion such as `O` vs `0`, `I` vs `1`, `B` vs `8`, `Z` vs `2`).
7. **Organization Authorization Decision Engine**:
   - Matches detected plates against the database whitelist with exact and Levenshtein fuzzy distance tolerance.
   - Categorizes access into:
     - 🟢 **AUTHORIZED**: Auto-opens physical barrier arm, logs timestamped entry.
     - 🔴 **UNKNOWN / ALERT**: Sounds security alert tone, flashes red badge, requires guard review.
     - 🟡 **LOW CONFIDENCE**: Flags for manual guard verification.
8. **Login & Security**:
   - Every API call, the live video, snapshots and the WebSocket require a signed-in operator (admin or guard).
   - Uploads are size- and type-checked and stored under server-chosen names; RTSP/file sources are validated.
9. **Pluggable Barrier Driver**:
   - Simulated barrier out of the box; switch to a network relay board with one setting (see "Connecting a real barrier").
10. **Modern Dark-Mode Security Operations Center (SOC) Dashboard**:
   - Live CCTV feed with bounding boxes and dynamic plate tags.
   - Animated 3D/CSS physical barrier gate simulation (Open / Closed states).
   - Real-time detection card stream with cropped plate thumbnails.
   - Full Whitelist Directory CRUD management (Add, Edit, Delete, Toggle Active/Suspended).
   - Searchable Audit & History Logs with one-click **CSV Export**.
   - Analytics Panel with Department breakdowns and traffic metrics.

---


## 📂 Project Layout

```
vehicle_detection/
├── backend/
│   ├── .env.example                  # All settings (copy to .env)
│   ├── app/
│   │   ├── config.py                 # Reads settings from .env / environment
│   │   ├── main.py                   # FastAPI app, WebSocket, protected snapshots
│   │   ├── core/
│   │   │   ├── ingestion.py          # Video pipeline & MJPEG streamer
│   │   │   ├── detector.py           # YOLO vehicle detection + plate localization
│   │   │   ├── tracker.py            # IoU / Kalman multi-object tracker
│   │   │   ├── quality.py            # Sharpness & contrast filter
│   │   │   ├── preprocessor.py       # CLAHE, deskew, plate rectification, upscaling
│   │   │   ├── ocr_engine.py         # EasyOCR multi-variant reading with agreement voting
│   │   │   ├── temporal_voting.py    # Multi-frame character voting
│   │   │   ├── normalizer.py         # Indian plate formats & RTO state codes
│   │   │   ├── authorization.py      # Fail-safe whitelist decision engine
│   │   │   ├── gate_driver.py        # Barrier drivers (simulated / http_relay)
│   │   │   └── security.py           # Password hashing, sessions, auth dependency
│   │   ├── database/                 # SQLAlchemy models (Vehicle, GateEvent, User) & seed data
│   │   ├── routers/                  # auth, vehicles, events, stream, stats, inspect, visitors
│   │   └── utils/                    # snapshot storage, upload checks, demo video builder
│   ├── models/plate_best.pt          # Trained number-plate detector (YOLOv8)
│   ├── yolov8n.pt                    # Stock YOLOv8 vehicle detector
│   ├── static/samples/               # Sample car photos (also used for the demo feed)
│   ├── tests/                        # pytest suite
│   ├── requirements.txt
│   └── run.py
├── frontend/                         # React + Vite dashboard
│   ├── .env.example                  # VITE_API_BASE_URL (optional)
│   └── src/ (App.jsx, components/, services/api.js)
└── docs/architecture.svg             # Architecture diagram
```

---

## ⚡ Install & Run (Windows, macOS, Linux)

Requirements: **Python 3.10+** and **Node.js 18+**.

### 1. Get the code

```bash
git clone https://github.com/abhinav260506/smart-gate-anpr.git
cd smart-gate-anpr
```

### 2. Backend

```bash
cd backend
python -m venv venv
# Windows:  venv\Scripts\activate
# macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt

# Settings (optional but recommended): copy the example and set an admin password
copy .env.example .env        # Windows
# cp .env.example .env        # macOS/Linux
#   then edit .env and set ADMIN_PASSWORD=<your password>

python run.py
```

The API starts at `http://localhost:8000` (interactive docs at `/docs`).
The first start downloads the EasyOCR models (~100 MB) and creates the admin account.
If you did not set `ADMIN_PASSWORD`, a random password is printed **once** in the server log.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` and sign in with the admin account.
Add more operator accounts (e.g. one per guard) with `POST /api/auth/users` from `/docs` while signed in as admin.

### 4. Tests

```bash
cd backend
python -m pytest
```

The tests use a temporary database, so they never touch your real data or admin account.

---

## 🧪 Video Sources

From the toolbar on the **Live Monitor** tab:
1. **AI Simulation (demo)**: plays a feed built from the three sample photos. You should see one
   **AUTHORIZED** car (barrier opens), one **UNKNOWN** visitor (alert), and one **LOW CONFIDENCE**
   car sent to manual review. The video is generated on first use in `backend/static/demo/`.
2. **Webcam**: your USB or laptop camera.
3. **IP Camera**: any RTSP stream, e.g. `rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101`.
   Local-network cameras need `RTSP_ALLOW_LOCAL=true` (already set in `.env.example`).
4. **Upload**: `.mp4 .avi .mov .mkv .webm`, up to `MAX_VIDEO_UPLOAD_MB` (200 MB by default).
5. **Manual Open / Close**: overrides the barrier at any time.

Detection runs on the CPU at roughly 1 frame per second, so uploaded videos play slower than real time.
A CUDA GPU (PyTorch with CUDA) speeds this up a lot.

---

## ⚙️ Configuration

All settings live in `backend/.env` (see `backend/.env.example` for the full list with comments).
The most useful ones:

| Setting | Default | What it does |
|---|---|---|
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | `admin` / random | First admin account (created on first start) |
| `VEHICLE_MODEL_PATH` | `yolov8n.pt` | YOLO weights for vehicles |
| `PLATE_MODEL_PATH` | empty (`models/plate_best.pt` in example) | Trained plate detector (class `license_plate`); used before the OCR/contour heuristics |
| `AUTO_OPEN_MIN_CONFIDENCE` | `0.75` | OCR confidence a whitelisted plate needs to open the gate with no guard |
| `GATE_DRIVER` | `simulated` | `simulated` or `http_relay` |
| `RTSP_ALLOW_LOCAL` | `false` (`true` in example) | Allow cameras on 192.168.x.x / 10.x.x.x |
| `MIN_VEHICLE_WIDTH_RATIO`, `DETECTION_ZONE_MIN_BOTTOM` | `0.10`, `0.45` | Ignore distant / background vehicles in live video |
| `CORS_ALLOWED_ORIGINS` | localhost:5173 | Dashboard addresses allowed to call the API |

The dashboard finds the API on the same host at port 8000. To point it elsewhere, create
`frontend/.env` with `VITE_API_BASE_URL=http://<server-ip>:8000` and add the dashboard's address to
`CORS_ALLOWED_ORIGINS`.

### Tuning the confidence cutoff

`AUTO_OPEN_MIN_CONFIDENCE` trades convenience for safety:
- **Higher** (e.g. 0.85): fewer misreads open the gate, but more residents wait for a guard.
- **Lower** (e.g. 0.65): more cars pass automatically, but a misread plate that happens to match a
  whitelisted one is more likely to open the gate.

Fuzzy (near-miss) matches never open the gate automatically, whatever this value is.
Tune it on footage from your own camera: check the audit log for misreads and rejected residents
before lowering it.

---

## 🧠 Plate Detector Model

The repo ships a trained YOLOv8 plate detector at `backend/models/plate_best.pt`, and
`.env.example` already points `PLATE_MODEL_PATH` at it. To use your own model, train a YOLOv8 model
with a `license_plate` class on real labelled plate images (for example an Indian number-plate
dataset from Roboflow Universe or Kaggle), copy its `best.pt` into `backend/models/`, and set
`PLATE_MODEL_PATH` in `backend/.env`. Leave `PLATE_MODEL_PATH` empty to fall back to the
OCR/contour plate search.

---

## 🚧 Connecting a Real Barrier

Out of the box the barrier is **simulated**: it only moves on the dashboard. To drive a real boom
barrier you need:

1. **A boom barrier with a dry-contact "OPEN" input.** Almost all barrier controllers have one (it is
   where a push button, remote receiver or loop detector connects). The barrier's own controller and
   safety sensors (photo-eye / loop) handle closing safely after the car passes.
2. **A network relay** wired across that OPEN input: an ESP32/ESP8266 relay board flashed with
   Tasmota or ESPHome, or a Shelly 1 / Sonoff relay. Use a **dry-contact** relay and follow the barrier
   manual; get an electrician to wire anything mains-powered.
3. **Point the backend at it** in `backend/.env`:

```
GATE_DRIVER=http_relay
# Tasmota example: pulse relay 1 for one second
GATE_RELAY_OPEN_URL=http://192.168.1.50/cm?cmnd=Backlog%20Power1%20ON%3BDelay%2010%3BPower1%20OFF
# Only if your barrier needs an explicit close command:
# GATE_RELAY_CLOSE_URL=http://192.168.1.50/...
```

If the relay does not answer, the dashboard keeps the barrier shown as CLOSED and the manual
override reports the error, so a failed command never looks like an open gate.
Other hardware (USB relay, Raspberry Pi GPIO, PLC) can be added by subclassing `GateDriver` in
`backend/app/core/gate_driver.py`.

Also put the camera where it sees plates head-on: 2 MP or better, 3 to 8 m from the stop line,
with IR for night use. A dedicated ANPR camera with a fast shutter reads plates far better than a
general CCTV dome.
