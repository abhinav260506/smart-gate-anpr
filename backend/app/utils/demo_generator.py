import cv2
import numpy as np
import os
from datetime import datetime
from app.config import DEMO_DIR, SAMPLE_DIR

def draw_indian_plate(img, x, y, w, h, plate_text):
    """Draws a realistic Indian High Security Registration Plate (HSRP)."""
    # White background plate with thin black border
    cv2.rectangle(img, (x, y), (x + w, y + h), (245, 245, 245), -1)
    cv2.rectangle(img, (x, y), (x + w, y + h), (20, 20, 20), 2)

    # Blue strip on the left with 'IND'
    blue_w = max(int(w * 0.12), 8)
    cv2.rectangle(img, (x, y), (x + blue_w, y + h), (180, 50, 20), -1) # BGR blue
    cv2.putText(img, "IND", (x + 2, y + int(h * 0.65)), cv2.FONT_HERSHEY_SIMPLEX, max(0.2, h * 0.015), (255, 255, 255), 1)

    # Plate text in bold black font
    font_scale = h * 0.022
    thickness = max(1, int(h * 0.06))
    text_x = x + blue_w + int(w * 0.06)
    text_y = y + int(h * 0.72)
    cv2.putText(img, plate_text, (text_x, text_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (10, 10, 10), thickness, cv2.LINE_AA)

def draw_car(frame, x, y, scale, car_color, plate_text):
    """Draws a vehicle approaching camera with front perspective."""
    w = int(280 * scale)
    h = int(170 * scale)

    # Shadow
    cv2.ellipse(frame, (x + w // 2, y + h + int(10 * scale)), (int(w * 0.6), int(15 * scale)), 0, 0, 360, (20, 20, 20), -1)

    # Main Vehicle Body (lower chassis)
    body_y = y + int(h * 0.35)
    body_h = int(h * 0.55)
    cv2.rectangle(frame, (x, body_y), (x + w, body_y + body_h), car_color, -1)
    # Beveled body corners
    cv2.circle(frame, (x + 15, body_y + 15), 15, car_color, -1)
    cv2.circle(frame, (x + w - 15, body_y + 15), 15, car_color, -1)

    # Cabin & Windshield (upper body)
    cabin_x1 = x + int(w * 0.15)
    cabin_x2 = x + int(w * 0.85)
    cabin_y1 = y
    cabin_y2 = body_y
    pts = np.array([[cabin_x1, cabin_y2], [cabin_x1 + int(w * 0.08), cabin_y1],
                    [cabin_x2 - int(w * 0.08), cabin_y1], [cabin_x2, cabin_y2]], np.int32)
    cv2.fillPoly(frame, [pts], (car_color[0] // 2, car_color[1] // 2, car_color[2] // 2))

    # Windshield Glass (dark tinted with slight reflection)
    windshield_pts = np.array([[cabin_x1 + int(w * 0.04), cabin_y2 - 2],
                               [cabin_x1 + int(w * 0.10), cabin_y1 + 6],
                               [cabin_x2 - int(w * 0.10), cabin_y1 + 6],
                               [cabin_x2 - int(w * 0.04), cabin_y2 - 2]], np.int32)
    cv2.fillPoly(frame, [windshield_pts], (60, 50, 40))

    # Radiator Grille
    grille_x = x + int(w * 0.22)
    grille_w = int(w * 0.56)
    grille_y = body_y + int(body_h * 0.20)
    grille_h = int(body_h * 0.35)
    cv2.rectangle(frame, (grille_x, grille_y), (grille_x + grille_w, grille_y + grille_h), (25, 25, 25), -1)

    # Headlights
    hl_w = int(w * 0.14)
    hl_h = int(body_h * 0.28)
    cv2.rectangle(frame, (x + int(w * 0.05), grille_y), (x + int(w * 0.05) + hl_w, grille_y + hl_h), (200, 240, 255), -1)
    cv2.rectangle(frame, (x + w - int(w * 0.05) - hl_w, grille_y), (x + w - int(w * 0.05), grille_y + hl_h), (200, 240, 255), -1)

    # License Plate Mount & Plate
    plate_w = int(w * 0.45)
    plate_h = int(plate_w * 0.28)
    plate_x = x + (w - plate_w) // 2
    plate_y = body_y + int(body_h * 0.62)
    draw_indian_plate(frame, plate_x, plate_y, plate_w, plate_h, plate_text)

    # Wheels
    wheel_w = int(w * 0.12)
    wheel_h = int(h * 0.22)
    cv2.rectangle(frame, (x + int(w * 0.03), y + h - wheel_h // 2), (x + int(w * 0.03) + wheel_w, y + h + wheel_h // 2), (15, 15, 15), -1)
    cv2.rectangle(frame, (x + w - int(w * 0.03) - wheel_w, y + h - wheel_h // 2), (x + w - int(w * 0.03), y + h + wheel_h // 2), (15, 15, 15), -1)


# Sample photos used for the demo feed, with the point the "camera" zooms towards
# (roughly the number plate, in source-image pixels). Unknown files zoom to the centre.
DEMO_SAMPLES = [
    ("sample_sedan_MH12AB1234.jpg", (697, 598)),
    ("sample_visitor_UP16Z9876.jpg", (754, 549)),
    ("sample_suv_22BH1234AA.jpg", (639, 505)),
]


def _zoom_frame(img: np.ndarray, focus: tuple, zoom: float, out_w: int, out_h: int) -> np.ndarray:
    """Crops a window of size (W/zoom, H/zoom) drifting toward `focus` and resizes it to the output."""
    h, w = img.shape[:2]
    cw, ch = w / zoom, h / zoom
    # Window centre moves from the image centre to the focus point as zoom increases
    t = (zoom - 1.0) / max(zoom, 1e-6)
    cx = (w / 2) * (1 - t) + focus[0] * t
    cy = (h / 2) * (1 - t) + focus[1] * t
    x1 = int(min(max(cx - cw / 2, 0), w - cw))
    y1 = int(min(max(cy - ch / 2, 0), h - ch))
    crop = img[y1:y1 + int(ch), x1:x1 + int(cw)]
    return cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_AREA)


def generate_cctv_simulation_video(output_filename: str = "gate_demo_samples.mp4", seconds_per_vehicle: float = 5.0,
                                   fps: int = 20, width: int = 1280, height: int = 720) -> str:
    """
    Builds the "AI Simulation" demo feed from the real sample photos in static/samples:
    each vehicle is shown with a slow zoom (as if driving up to the camera), followed by a
    short black gap so the tracker sees it leave before the next one arrives.

    The earlier cartoon-drawn video looked nothing like a real car, so the YOLO vehicle
    detector never fired on it. The drawing helpers above are kept because the synthetic
    training-data scripts in data/ still use them.
    """
    output_path = DEMO_DIR / output_filename
    if output_path.exists() and output_path.stat().st_size > 100000:
        return str(output_path)

    frames_per_vehicle = int(seconds_per_vehicle * fps)
    gap_frames = int(2.0 * fps)  # long enough for the tracker to drop the previous vehicle
    tmp_path = output_path.with_suffix(".tmp.mp4")
    out = cv2.VideoWriter(str(tmp_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    written = 0
    try:
        for name, focus in DEMO_SAMPLES:
            img = cv2.imread(str(SAMPLE_DIR / name))
            if img is None:
                continue
            for i in range(frames_per_vehicle):
                zoom = 1.0 + 0.55 * (i / max(frames_per_vehicle - 1, 1))
                frame = _zoom_frame(img, focus, zoom, width, height)
                cv2.rectangle(frame, (0, 0), (width, 34), (0, 0, 0), -1)
                cv2.circle(frame, (16, 17), 6, (0, 0, 255), -1)
                cv2.putText(frame, "GATE 01 - MAIN ENTRY  [DEMO FEED]", (30, 24),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (10, 255, 10), 2)
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cv2.putText(frame, ts, (440, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
                out.write(frame)
                written += 1
            black = np.zeros((height, width, 3), dtype=np.uint8)
            for _ in range(gap_frames):
                out.write(black)
    finally:
        out.release()

    if written == 0:
        tmp_path.unlink(missing_ok=True)
        raise FileNotFoundError(f"No demo sample photos found in {SAMPLE_DIR}")
    tmp_path.replace(output_path)
    return str(output_path)
