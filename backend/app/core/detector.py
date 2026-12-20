import logging
import os
import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
from app.config import (
    VEHICLE_MODEL_PATH,
    PLATE_MODEL_PATH,
    VEHICLE_DETECTION_CONFIDENCE,
    PLATE_DETECTION_CONFIDENCE,
)

logger = logging.getLogger(__name__)

# Class names (lower-case) that count as a vehicle in any YOLO model
_VEHICLE_NAME_MAP = {
    "car": "Car",
    "motorcycle": "Motorcycle",
    "motorbike": "Motorcycle",
    "bus": "Bus",
    "truck": "Truck",
    "vehicle": "Vehicle",
}
_PLATE_NAMES = {"license_plate", "licence_plate", "number_plate", "plate", "license-plate", "licenseplate"}


def _load_yolo(path: str, purpose: str):
    """Loads YOLO weights from a path. Returns None (and logs why) on failure."""
    from ultralytics import YOLO
    target = path
    if not os.path.exists(path):
        # Stock model names (e.g. yolov8n.pt) can be auto-downloaded by ultralytics
        base = os.path.basename(path)
        if base.startswith("yolo") and base.endswith(".pt"):
            target = base
        else:
            raise FileNotFoundError(f"{purpose} weights not found: {path}")
    logger.info(f"Loading {purpose} model: {target}")
    return YOLO(target)


def _class_ids_by_name(model, wanted: Dict[str, str]) -> Dict[int, str]:
    names = getattr(model, "names", {}) or {}
    if isinstance(names, list):
        names = dict(enumerate(names))
    return {int(i): wanted[str(n).lower()] for i, n in names.items() if str(n).lower() in wanted}


class VehicleAndPlateDetector:
    """
    Detector handling:
    1. Vehicle Detection using YOLO (VEHICLE_MODEL_PATH, stock yolov8n.pt by default)
    2. License Plate Localization within detected vehicle Regions of Interest (ROI),
       using a trained plate model (PLATE_MODEL_PATH) when configured, then OCR text
       search, contour heuristics, and finally a geometric estimate.
    """
    def __init__(self, vehicle_model_path: Optional[str] = None, plate_model_path: Optional[str] = None):
        self.vehicle_model_path = vehicle_model_path or VEHICLE_MODEL_PATH
        self.plate_model_path = plate_model_path if plate_model_path is not None else PLATE_MODEL_PATH
        self._yolo_model = None
        self._tried_yolo = False
        self._vehicle_classes: Dict[int, str] = {}
        self._plate_model = None
        self._tried_plate = False
        self._plate_classes: set = set()

    def _get_yolo_model(self):
        if not self._tried_yolo:
            self._tried_yolo = True
            try:
                model = _load_yolo(self.vehicle_model_path, "vehicle detector")
                classes = _class_ids_by_name(model, _VEHICLE_NAME_MAP)
                if not classes:
                    raise ValueError(f"model has no vehicle classes (names: {model.names})")
                self._vehicle_classes = classes
                self._yolo_model = model
                logger.info(f"Vehicle detector ready ({len(classes)} vehicle classes).")
            except Exception as e:
                logger.warning(f"Could not load vehicle YOLO model: {e}. Fallback detector active.")
                self._yolo_model = None
        return self._yolo_model

    def _get_plate_model(self):
        if not self._tried_plate:
            self._tried_plate = True
            if self.plate_model_path:
                try:
                    model = _load_yolo(self.plate_model_path, "plate detector")
                    ids = set(_class_ids_by_name(model, {n: n for n in _PLATE_NAMES}).keys())
                    if not ids:
                        raise ValueError(f"model has no license_plate class (names: {model.names})")
                    self._plate_classes = ids
                    self._plate_model = model
                except Exception as e:
                    logger.warning(f"Could not load plate model: {e}. Using heuristic plate localization.")
                    self._plate_model = None
        return self._plate_model

    def detect_vehicles(self, frame: np.ndarray, conf_threshold: Optional[float] = None) -> List[Dict]:
        """
        Detects vehicles in frame. Returns list of dicts:
        [{ 'bbox': (x1, y1, x2, y2), 'class_name': str, 'confidence': float }]
        """
        if frame is None or frame.size == 0:
            return []

        if conf_threshold is None:
            conf_threshold = VEHICLE_DETECTION_CONFIDENCE
        h, w = frame.shape[:2]
        model = self._get_yolo_model()

        if model is not None:
            try:
                # Run YOLO inference
                results = model(frame, verbose=False, conf=conf_threshold)
                detections = []
                for r in results:
                    boxes = r.boxes
                    for box in boxes:
                        cls_id = int(box.cls[0].item())
                        if cls_id in self._vehicle_classes:
                            conf = float(box.conf[0].item())
                            xyxy = box.xyxy[0].cpu().numpy().astype(int)
                            x1, y1, x2, y2 = max(0, xyxy[0]), max(0, xyxy[1]), min(w, xyxy[2]), min(h, xyxy[3])
                            # Filter tiny boxes
                            if (x2 - x1) >= 40 and (y2 - y1) >= 40:
                                detections.append({
                                    "bbox": (int(x1), int(y1), int(x2), int(y2)),
                                    "class_name": self._vehicle_classes.get(cls_id, "Vehicle"),
                                    "confidence": round(conf, 3)
                                })
                return detections
            except Exception as e:
                logger.error(f"YOLO inference error: {e}")

        # Fallback heuristic vehicle detector (contour & aspect ratio based)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (7, 7), 0)
        edged = cv2.Canny(blur, 50, 150)
        contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        fallback_detections = []
        for c in contours:
            x, y, cw, ch = cv2.boundingRect(c)
            # Vehicles typically occupy significant width and height
            if cw > w * 0.2 and ch > h * 0.15 and (cw / float(ch)) > 0.8:
                fallback_detections.append({
                    "bbox": (x, y, x + cw, y + ch),
                    "class_name": "Car",
                    "confidence": 0.70
                })
        return fallback_detections

    def detect_plate_in_vehicle(
        self,
        frame: np.ndarray,
        vehicle_bbox: Tuple[int, int, int, int],
        ocr_engine_instance: Optional[Any] = None
    ) -> Optional[Tuple[int, int, int, int]]:
        """
        Localizes the license plate inside the vehicle bounding box.
        Strategy:
          1. Run EasyOCR on the lower 65% of the vehicle ROI to directly find text regions
             that match Indian plate patterns.
          2. If that fails, use morphological contour detection as fallback.
          3. If still nothing, estimate plate location from vehicle dimensions.
        Returns plate coordinates in full-frame reference: (px1, py1, px2, py2)
        """
        self.last_plate_source = None
        vx1, vy1, vx2, vy2 = vehicle_bbox
        vh = vy2 - vy1
        vw = vx2 - vx1

        # ROI = lower 65% of vehicle (where plate is always located)
        roi_y1 = vy1 + int(vh * 0.35)
        roi_y2 = vy2
        roi_x1 = max(0, vx1 - int(vw * 0.05))
        roi_x2 = min(frame.shape[1], vx2 + int(vw * 0.05))

        roi = frame[roi_y1:roi_y2, roi_x1:roi_x2]
        if roi.size == 0:
            return None

        # --- Strategy 0: trained plate detector (PLATE_MODEL_PATH) on the whole vehicle box ---
        plate_model = self._get_plate_model()
        if plate_model is not None:
            try:
                vroi = frame[max(0, vy1):vy2, max(0, vx1):vx2]
                if vroi.size > 0:
                    res = plate_model(vroi, verbose=False, conf=PLATE_DETECTION_CONFIDENCE)[0]
                    best, best_conf = None, 0.0
                    for box in res.boxes:
                        if int(box.cls[0].item()) not in self._plate_classes:
                            continue
                        c = float(box.conf[0].item())
                        if c > best_conf:
                            best_conf = c
                            best = box.xyxy[0].cpu().numpy().astype(int)
                    if best is not None:
                        # Small margin so OCR does not clip edge characters
                        # (detector boxes tend to hug the last character, so pad a bit more)
                        mx = max(4, int((best[2] - best[0]) * 0.10))
                        my = max(3, int((best[3] - best[1]) * 0.15))
                        px1 = max(0, vx1 + int(best[0]) - mx)
                        py1 = max(0, vy1 + int(best[1]) - my)
                        px2 = min(frame.shape[1], vx1 + int(best[2]) + mx)
                        py2 = min(frame.shape[0], vy1 + int(best[3]) + my)
                        if px2 - px1 >= 20 and py2 - py1 >= 8:
                            self.last_plate_source = f"trained model (conf {best_conf:.2f})"
                            return (px1, py1, px2, py2)
            except Exception as e:
                logger.debug(f"Plate model inference failed: {e}")

        # --- Strategy 1: EasyOCR text detection on the lower vehicle ROI ---
        try:
            import re
            active_engine = ocr_engine_instance
            if active_engine is None:
                try:
                    from app.core.ocr_engine import ocr_engine
                    active_engine = ocr_engine
                except ImportError:
                    active_engine = None

            reader = active_engine._get_easyocr_reader() if active_engine else None
            if reader is not None:
                results = reader.readtext(
                    roi,
                    allowlist="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ -",
                    paragraph=False,
                    decoder="greedy",
                    min_size=10,
                    text_threshold=0.4,
                    low_text=0.3
                )
                # Plate-like pattern: 4-12 alphanumeric chars
                plate_pattern = re.compile(r'^[A-Z0-9 -]{4,14}$')
                best = None
                best_area = 0
                for (bbox_pts, text, conf) in results:
                    clean = re.sub(r'[^A-Z0-9]', '', text.upper())
                    # Only the *location* is used here (the plate is re-read later with
                    # better preprocessing), so a low recognition confidence is fine as long
                    # as the box is text-like and plate-shaped (the recognised text itself is
                    # unreliable at this stage, so its confidence is ignored).
                    if len(clean) >= 4:
                        # Get bounding box in ROI space
                        xs = [int(p[0]) for p in bbox_pts]
                        ys = [int(p[1]) for p in bbox_pts]
                        bx1, by1 = min(xs), min(ys)
                        bx2, by2 = max(xs), max(ys)
                        area = (bx2 - bx1) * (by2 - by1)
                        if (by2 - by1) <= 0 or (bx2 - bx1) / float(by2 - by1) < 1.8:
                            continue
                        if area > best_area:
                            best_area = area
                            best = (bx1, by1, bx2, by2)
                if best:
                    # Add padding around detected text box
                    pad_x, pad_y = 8, 6
                    px1 = max(0, roi_x1 + best[0] - pad_x)
                    py1 = max(0, roi_y1 + best[1] - pad_y)
                    px2 = min(frame.shape[1], roi_x1 + best[2] + pad_x)
                    py2 = min(frame.shape[0], roi_y1 + best[3] + pad_y)
                    # Only accept if the crop is large enough to be meaningful
                    if (px2 - px1) >= 50 and (py2 - py1) >= 12:
                        self.last_plate_source = "EasyOCR text search"
                        return (px1, py1, px2, py2)
        except Exception as e:
            logger.debug(f"EasyOCR plate search failed: {e}")

        # --- Strategy 2: Morphological contour detection ---
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (13, 5))
        tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel)

        grad_x = cv2.Sobel(tophat, ddepth=cv2.CV_32F, dx=1, dy=0, ksize=-1)
        grad_x = np.absolute(grad_x)
        (minVal, maxVal) = (np.min(grad_x), np.max(grad_x))
        if maxVal - minVal > 0:
            grad_x = (255 * ((grad_x - minVal) / (maxVal - minVal))).astype("uint8")
        else:
            grad_x = grad_x.astype("uint8")

        grad_x = cv2.GaussianBlur(grad_x, (5, 5), 0)
        close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (21, 7))
        closed = cv2.morphologyEx(grad_x, cv2.MORPH_CLOSE, close_kernel)
        _, thresh = cv2.threshold(closed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        contours, _ = cv2.findContours(thresh.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates = []

        roi_h, roi_w = roi.shape[:2]
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            if h == 0:
                continue
            aspect_ratio = w / float(h)
            area = w * h
            # Indian plates: aspect 2.0-6.0, minimum area & minimum 25% of ROI width
            if 1.8 <= aspect_ratio <= 6.5 and (w > roi_w * 0.15) and (area > 800) and w >= 60:
                candidates.append((x, y, w, h, area))

        if candidates:
            candidates.sort(key=lambda item: item[4], reverse=True)
            bx, by, bw, bh, _ = candidates[0]
            px1 = roi_x1 + bx
            py1 = roi_y1 + by
            px2 = px1 + bw
            py2 = py1 + bh
            if (px2 - px1) >= 50:
                self.last_plate_source = "contour heuristic"
                return (px1, py1, px2, py2)

        # --- Strategy 3: Geometric estimate (lower center of vehicle) ---
        plate_w = int(vw * 0.38)
        plate_h = max(int(plate_w / 4.5), 24)
        center_x = vx1 + (vw // 2)
        plate_y = vy1 + int(vh * 0.75)
        px1 = max(0, center_x - (plate_w // 2))
        px2 = min(frame.shape[1], px1 + plate_w)
        py1 = max(0, plate_y)
        py2 = min(frame.shape[0], py1 + plate_h)
        self.last_plate_source = "geometric guess"
        return (px1, py1, px2, py2)

# Global detector instance
detector = VehicleAndPlateDetector()
