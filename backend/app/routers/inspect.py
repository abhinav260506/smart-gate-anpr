import cv2
import numpy as np
import base64
from typing import Optional
from starlette.concurrency import run_in_threadpool
from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session
from app.config import DEFAULT_GATE_ID, SAMPLE_DIR, MAX_IMAGE_UPLOAD_MB, ALLOWED_IMAGE_EXTENSIONS
from app.utils.uploads import checked_extension, read_upload_limited
from app.database.connection import get_db
from app.database.models import GateEvent
from app.core.detector import detector
from app.core.quality import evaluate_plate_quality
from app.core.ocr_engine import ocr_engine
from app.core.normalizer import validate_and_normalize_plate
from app.core.authorization import evaluate_authorization
from app.utils.storage import save_snapshot
from app.core.ingestion import pipeline

import logging
plate_log = logging.getLogger("anpr.plate")

router = APIRouter(prefix="/api/inspect", tags=["Image Inspector"])

@router.get("/samples")
def get_sample_images():
    """Returns pre-loaded photorealistic vehicle inspection samples."""
    return [
        {
            "id": "sample_sedan",
            "title": "White Sedan (MH 12 AB 1234)",
            "category": "Authorized Staff - Engineering",
            "image_url": "/static/samples/sample_sedan_MH12AB1234.jpg",
            "expected_status": "AUTHORIZED"
        },
        {
            "id": "sample_visitor",
            "title": "Red Hatchback (UP 16 Z 9876)",
            "category": "Unregistered Visitor / Alert",
            "image_url": "/static/samples/sample_visitor_UP16Z9876.jpg",
            "expected_status": "UNKNOWN"
        },
        {
            "id": "sample_suv",
            "title": "Black SUV (22 BH 1234 AA)",
            "category": "Authorized Board / Defense Series",
            "image_url": "/static/samples/sample_suv_22BH1234AA.jpg",
            "expected_status": "AUTHORIZED"
        }
    ]

@router.post("/image")
async def inspect_single_image(
    file: UploadFile = File(None),
    image_path: str = Form(None),
    db: Session = Depends(get_db)
):
    """
    Direct single-image inspection endpoint:
    Upload ANY real car photo or select a server sample path -> Detects Vehicle & Plate -> Crops -> Preprocesses -> Runs OCR ->
    Normalizes Indian Plate Format -> Matches Whitelist -> Returns visual annotated result.
    """
    if file is not None and file.filename:
        checked_extension(file.filename, ALLOWED_IMAGE_EXTENSIONS)
        contents = await read_upload_limited(file, MAX_IMAGE_UPLOAD_MB)
        nparr = np.frombuffer(contents, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    elif image_path:
        # Only the bundled sample photos may be referenced by path
        name = image_path.replace("\\", "/").rstrip("/").split("/")[-1]
        local_file = (SAMPLE_DIR / name).resolve()
        if local_file.parent != SAMPLE_DIR.resolve() or not local_file.is_file():
            raise HTTPException(status_code=404, detail=f"Sample image not found: {name}")
        frame = cv2.imread(str(local_file))
    else:
        raise HTTPException(status_code=400, detail="Please upload an image file or specify an image_path.")

    if frame is None or frame.size == 0:
        raise HTTPException(status_code=400, detail="Invalid image file format.")

    # YOLO + OCR take seconds on CPU: run them in a worker thread so the server
    # keeps answering other requests meanwhile.
    return await run_in_threadpool(_inspect_frame, frame, db)


def _inspect_frame(frame, db: Session):
    h, w = frame.shape[:2]
    annotated = frame.copy()

    # 1. Detect vehicles
    detections = detector.detect_vehicles(frame)
    
    # If no vehicle found by YOLO, treat entire image as vehicle bounding box
    if not detections:
        detections = [{"bbox": (0, 0, w, h), "class_name": "Vehicle", "confidence": 0.75}]

    results = []

    for det in detections:
        v_bbox = det["bbox"]
        vx1, vy1, vx2, vy2 = v_bbox
        cls_name = det["class_name"]

        # 2. Localize plate
        plate_bbox = detector.detect_plate_in_vehicle(frame, v_bbox, ocr_engine_instance=ocr_engine)
        
        detected_text = ""
        ocr_confidence = 0.0
        norm_result = {}
        auth_result = {
            "status": "UNKNOWN",
            "action": "DENIED",
            "reason": "No readable number plate found",
            "vehicle": None
        }
        plate_snap_url = ""

        plate_log.info(f"[photo] {cls_name} at {v_bbox} (conf {det.get('confidence', 0):.2f})")
        if not plate_bbox:
            plate_log.info("[photo]   no plate found")
        if plate_bbox:
            px1, py1, px2, py2 = plate_bbox
            plate_crop = frame[py1:py2, px1:px2]
            plate_log.info(f"[photo]   plate found via {detector.last_plate_source}, crop {px2 - px1}x{py2 - py1}px")

            if plate_crop.size > 0:
                plate_snap_url = save_snapshot(plate_crop, prefix="inspect_plate")
                
                # 3-4. Multi-variant preprocessing + OCR on the colour crop
                ocr_data = ocr_engine.recognize_plate_multi_variant(plate_crop)
                raw_text, ocr_conf = ocr_data["raw_ocr"], ocr_data["confidence"]

                detected_text = raw_text
                ocr_confidence = ocr_conf
                plate_log.info(f"[photo]   OCR read '{raw_text}' (conf {ocr_conf:.2f}, "
                               f"{ocr_data.get('preprocessing_method', '?')})")

                # 5. Normalization
                if detected_text:
                    norm_result = validate_and_normalize_plate(detected_text)
                    normalized_plate = norm_result["normalized"]

                    # 6. Authorization
                    auth_result = evaluate_authorization(normalized_plate, ocr_confidence, db)
                    plate_log.info(f"[photo]   normalized to '{norm_result.get('formatted') or normalized_plate}' "
                                   f"({norm_result.get('state_name') or 'unknown state'})")
                    plate_log.info(f"[photo]   DECISION {auth_result['status']} / {auth_result['action']} "
                                   f"({auth_result.get('reason', '')})")

                    # Draw plate box
                    cv2.rectangle(annotated, (px1, py1), (px2, py2), (0, 255, 255), 2)

        # Draw vehicle box & label
        box_color = (0, 220, 50) if auth_result["status"] == "AUTHORIZED" else (0, 0, 230)
        if auth_result["status"] == "LOW_CONFIDENCE":
            box_color = (0, 180, 255)

        cv2.rectangle(annotated, (vx1, vy1), (vx2, vy2), box_color, 3)

        label_plate = norm_result.get("formatted") or detected_text or "NO PLATE"
        label_text = f"{auth_result['status']}: {label_plate}"
        cv2.rectangle(annotated, (vx1, max(0, vy1 - 28)), (vx1 + len(label_text) * 12, vy1), box_color, -1)
        cv2.putText(annotated, label_text, (vx1 + 5, max(18, vy1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

        # Fetch previous entry/exit movement logs for this vehicle using indexed SQL
        previous_events = []
        if detected_text:
            import re
            from sqlalchemy import or_
            clean_search = re.sub(r"[^A-Z0-9]", "", norm_result.get("normalized", detected_text).upper())
            past_events = db.query(GateEvent).filter(
                or_(
                    GateEvent.normalized_plate == clean_search,
                    GateEvent.plate_number == clean_search
                )
            ).order_by(GateEvent.timestamp.desc()).limit(15).all()
            previous_events = [e.to_dict() for e in past_events]

        # Save annotated image and log event
        annotated_snap_url = save_snapshot(annotated, prefix="inspect_annotated")
        vehicle_crop = frame[vy1:vy2, vx1:vx2]
        veh_snap_url = save_snapshot(vehicle_crop, prefix="inspect_veh")

        if detected_text:
            event = GateEvent(
                gate_id=DEFAULT_GATE_ID,
                plate_number=detected_text,
                normalized_plate=norm_result.get("normalized", detected_text),
                confidence_score=ocr_confidence,
                vehicle_type=cls_name,
                event_source="INSPECTION",
                authorization_status=auth_result["status"],
                gate_action=auth_result["action"],
                vehicle_snapshot_url=veh_snap_url,
                plate_crop_url=plate_snap_url
            )
            db.add(event)
            db.commit()
            db.refresh(event)

            # NOTE: Image inspection does NOT physically trigger barrier gate open
            gate_info = pipeline.get_gate_state()

            pipeline.broadcast_event({
                "type": "NEW_GATE_EVENT",
                "event": event.to_dict(),
                "auth_info": auth_result,
                "gate_status": gate_info["status"],
                "gate_open_until": gate_info["gate_open_until"]
            })

        results.append({
            "vehicle_class": cls_name,
            "vehicle_bbox": v_bbox,
            "plate_bbox": plate_bbox,
            "raw_text": detected_text,
            "normalized_plate": norm_result.get("normalized", detected_text),
            "formatted_plate": norm_result.get("formatted", detected_text),
            "state_name": norm_result.get("state_name", "Unknown"),
            "series_type": norm_result.get("series_type", "UNKNOWN"),
            "confidence": round(ocr_confidence, 3),
            "authorization": auth_result,
            "annotated_image_url": annotated_snap_url,
            "plate_crop_url": plate_snap_url,
            "previous_events": previous_events
        })

    return {
        "success": True,
        "vehicles_detected": len(results),
        "primary_result": results[0] if results else None,
        "all_results": results
    }
