import cv2
import time
import asyncio
import threading
import logging
import numpy as np
from typing import Optional, Dict, Any, List
from app.config import (
    DEFAULT_GATE_ID,
    AUTO_OPEN_GATE,
    GATE_OPEN_DURATION_SECONDS,
    MIN_VEHICLE_WIDTH_RATIO,
    DETECTION_ZONE_MIN_BOTTOM,
)
from app.database.connection import SessionLocal
from app.database.models import GateEvent
from app.core.detector import detector
from app.core.tracker import VehicleTracker
from app.core.quality import evaluate_plate_quality
from app.core.preprocessor import preprocess_plate_image
from app.core.ocr_engine import ocr_engine
from app.core.normalizer import validate_and_normalize_plate
from app.core.temporal_voting import TemporalAggregator
from app.core.authorization import evaluate_authorization
from app.utils.storage import save_snapshot
from app.utils.demo_generator import generate_cctv_simulation_video
from app.core.gate_driver import build_gate_driver, GateDriver, GateDriverError

logger = logging.getLogger(__name__)
plate_log = logging.getLogger("anpr.plate")  # step-by-step plate evaluation trace

class VideoIngestionPipeline:
    """
    Main Video Ingestion and Real-Time ANPR Pipeline:
    - Reads video frames from RTSP / WebCam / File / Synthetic Simulation
    - Detects & tracks vehicles
    - Performs plate localization & quality filtering
    - Runs OCR and temporal voting
    - Evaluates authorization against organization whitelist
    - Pushes events to WebSocket clients & saves audit history
    - Yields MJPEG video stream with visual bounding box annotations
    """
    def __init__(self):
        self.source_type = "demo" # demo | webcam | file | rtsp
        self.source_uri = ""
        self.is_running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._gate_lock = threading.Lock()
        
        self.current_frame_jpeg: Optional[bytes] = None
        self.gate_status = "CLOSED" # OPEN | CLOSED
        self.gate_open_until = 0.0
        
        self.active_websockets = set()
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        
        # Pipeline components
        self.tracker = VehicleTracker()
        self.temporal_aggregator = TemporalAggregator()
        self.logged_track_ids = set() # Avoid logging duplicate events for same vehicle pass
        self.track_decisions: Dict[int, str] = {}  # track_id -> authorization status (for box colour)

        # Barrier hardware abstraction (simulated unless GATE_DRIVER says otherwise)
        try:
            self.gate_driver: GateDriver = build_gate_driver()
        except Exception as e:
            logger.error(f"Gate driver setup failed ({e}); falling back to simulated gate.")
            self.gate_driver = build_gate_driver("simulated")
        self.last_gate_error: Optional[str] = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop

    def register_websocket(self, ws):
        self.active_websockets.add(ws)

    def unregister_websocket(self, ws):
        self.active_websockets.discard(ws)

    def get_gate_state(self) -> Dict[str, Any]:
        with self._gate_lock:
            return {
                "status": self.gate_status,
                "gate_open_until": self.gate_open_until
            }

    def broadcast_event(self, event_data: Dict[str, Any]):
        """Dispatches real-time event to all connected dashboard websockets."""
        if not self.active_websockets or not self.loop:
            return

        async def _send():
            dead_sockets = set()
            for ws in list(self.active_websockets):
                try:
                    await ws.send_json(event_data)
                except Exception:
                    dead_sockets.add(ws)
            for ws in dead_sockets:
                self.active_websockets.discard(ws)

        try:
            asyncio.run_coroutine_threadsafe(_send(), self.loop)
        except Exception as e:
            logger.debug(f"Broadcast threadsafe error: {e}")

    def trigger_gate_barrier(self, duration_sec: Optional[int] = None, reason: str = "authorized vehicle") -> bool:
        """Opens the barrier through the configured gate driver.

        The dashboard state only changes to OPEN if the driver accepted the command, so a
        relay that is offline never shows a gate as open. Returns True on success.
        """
        duration = duration_sec if duration_sec is not None else GATE_OPEN_DURATION_SECONDS
        try:
            self.gate_driver.open(duration, reason=reason)
            self.last_gate_error = None
        except GateDriverError as e:
            self.last_gate_error = str(e)
            logger.error(f"Gate OPEN failed: {e}")
            return False
        with self._gate_lock:
            self.gate_status = "OPEN"
            self.gate_open_until = time.time() + duration
            open_until = self.gate_open_until
        # Auto-close when the timer runs out (works with or without a running video stream)
        timer = threading.Timer(duration + 0.05, self._auto_close_if_expired, args=(open_until,))
        timer.daemon = True
        timer.start()
        return True

    def _auto_close_if_expired(self, expected_open_until: float):
        with self._gate_lock:
            # Ignore stale timers: the gate was re-opened (new deadline) or already closed
            if self.gate_status != "OPEN" or self.gate_open_until != expected_open_until:
                return
        if self.close_gate_barrier(reason="open timer expired"):
            self.broadcast_event({
                "type": "GATE_STATUS_UPDATE",
                "status": "CLOSED",
                "gate_open_until": 0.0,
                "timestamp": time.time()
            })
        else:
            # Relay unreachable: keep showing OPEN and retry shortly
            retry = threading.Timer(5.0, self._auto_close_if_expired, args=(expected_open_until,))
            retry.daemon = True
            retry.start()

    def close_gate_barrier(self, reason: str = "manual close") -> bool:
        """Closes the barrier through the configured gate driver. Returns True on success."""
        try:
            self.gate_driver.close(reason=reason)
            self.last_gate_error = None
        except GateDriverError as e:
            self.last_gate_error = str(e)
            logger.error(f"Gate CLOSE failed: {e}")
            return False
        with self._gate_lock:
            self.gate_status = "CLOSED"
            self.gate_open_until = 0.0
        return True

    def start(self, source_type: str = "demo", source_uri: str = ""):
        with self._lock:
            # Stop any current run first. (Calling self.stop() here used to deadlock: it
            # re-acquired this same non-reentrant lock and froze the whole server.)
            self._stop_locked()

            self.source_type = source_type
            self.source_uri = source_uri
            self.is_running = True
            self.logged_track_ids.clear()
            self.track_decisions.clear()
            self.tracker = VehicleTracker()
            self.temporal_aggregator = TemporalAggregator()

            # Each run gets its own stop signal, so a run still finishing a slow OCR
            # frame when a new one starts can never be revived by is_running=True.
            self._stop_event = threading.Event()
            self._thread = threading.Thread(target=self._processing_loop, args=(self._stop_event,), daemon=True)
            self._thread.start()
            logger.info(f"Video Ingestion Pipeline started [Source: {source_type}]")

    def stop(self):
        with self._lock:
            self._stop_locked()

    def _stop_locked(self):
        """Stops the current run. Caller must hold self._lock."""
        was_running = self.is_running
        self.is_running = False
        stop_event = getattr(self, "_stop_event", None)
        if stop_event is not None:
            stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        if was_running:
            logger.info("Video Ingestion Pipeline stopped.")

    def _open_video_capture(self) -> Optional[cv2.VideoCapture]:
        if self.source_type == "demo":
            demo_file = generate_cctv_simulation_video()
            cap = cv2.VideoCapture(demo_file)
            return cap
        elif self.source_type == "webcam":
            cam_idx = 0
            if self.source_uri.isdigit():
                cam_idx = int(self.source_uri)
            return cv2.VideoCapture(cam_idx)
        elif self.source_type in ("file", "rtsp"):
            return cv2.VideoCapture(self.source_uri)
        return None

    def _processing_loop(self, stop_event: Optional[threading.Event] = None):
        if stop_event is None:
            stop_event = threading.Event()
        cap = self._open_video_capture()
        if cap is None or not cap.isOpened():
            logger.error(f"Failed to open video source: {self.source_type} ({self.source_uri})")
            if not stop_event.is_set():
                self.is_running = False
            return

        fps = cap.get(cv2.CAP_PROP_FPS)
        delay = 1.0 / fps if (fps and fps > 0 and fps < 60) else 0.045
        frame_counter = 0

        while self.is_running and not stop_event.is_set():
            start_time = time.time()
            ret, frame = cap.read()

            # If video ends and in demo mode, loop around seamlessly
            if not ret or frame is None:
                if self.source_type == "demo":
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self.logged_track_ids.clear()
                    continue
                else:
                    logger.info("Video source reached end of stream.")
                    break

            frame_counter += 1

            # Detect vehicles on every frame
            h, w = frame.shape[:2]
            detections = [
                d for d in detector.detect_vehicles(frame)
                if (d["bbox"][2] - d["bbox"][0]) >= MIN_VEHICLE_WIDTH_RATIO * w
                and d["bbox"][3] >= DETECTION_ZONE_MIN_BOTTOM * h
            ]
            active_tracks = self.tracker.update(detections)

            annotated_frame = frame.copy()

            for track in active_tracks:
                # Coasting tracks (not detected in this frame) keep their identity in the
                # tracker, but there is nothing to read or draw at a predicted position.
                if getattr(track, "lost_frames", 0) > 0:
                    continue
                vx1, vy1, vx2, vy2 = track.bbox
                # Vehicles that already produced a gate event need no further OCR (saves CPU)
                if track.track_id in self.logged_track_ids:
                    plate_bbox = None
                else:
                    plate_bbox = detector.detect_plate_in_vehicle(frame, track.bbox, ocr_engine_instance=ocr_engine)
                
                track_status_text = f"Track #{track.track_id} - {track.cls_name}"
                box_color = (255, 200, 0) # Default Amber

                if plate_bbox:
                    px1, py1, px2, py2 = plate_bbox
                    plate_crop = frame[py1:py2, px1:px2]

                    plate_log.info(f"Track #{track.track_id} {track.cls_name}: plate found via "
                                   f"{detector.last_plate_source}, crop {px2 - px1}x{py2 - py1}px")

                    # 1. Quality Filter
                    passed_quality, q_info = evaluate_plate_quality(plate_crop)

                    if not passed_quality:
                        plate_log.info(f"Track #{track.track_id}: crop rejected by quality check {q_info}")
                    if passed_quality:
                        # 2. Multi-variant Preprocessing & OCR Engine
                        ocr_data = ocr_engine.recognize_plate_multi_variant(plate_crop)
                        raw_text = ocr_data.get("raw_ocr", "")
                        ocr_conf = ocr_data.get("confidence", 0.0)
                        method_used = ocr_data.get("preprocessing_method", "clahe_grayscale")
                        plate_log.info(f"Track #{track.track_id}: OCR read '{raw_text}' "
                                       f"(conf {ocr_conf:.2f}, {method_used})")

                        if raw_text and len(raw_text) >= 5:
                            norm_res = validate_and_normalize_plate(raw_text)
                            candidate_plate = norm_res["normalized"]
                            plate_log.info(f"Track #{track.track_id}: normalized to '{norm_res.get('formatted') or candidate_plate}'"
                                           f" ({norm_res.get('state_name') or 'unknown state'}), waiting for frame vote")

                            # 3. Multi-frame Temporal Voting with complete audit trail
                            voted_result = self.temporal_aggregator.update(
                                track_id=track.track_id,
                                plate=candidate_plate,
                                confidence=ocr_conf,
                                raw_ocr=raw_text,
                                preprocessing_method=method_used
                            )

                            # 4. Decision & Event Generation on Consensus
                            if voted_result and track.track_id not in self.logged_track_ids:
                                final_plate = voted_result["final_consensus"]
                                combined_conf = voted_result["aggregated_confidence"]
                                raw_consensus = voted_result.get("raw_ocr", final_plate)
                                
                                # Mark tracker track as resolved
                                self.tracker.mark_resolved(track.track_id)

                                # Run authorization against DB
                                db = SessionLocal()
                                try:
                                    auth_result = evaluate_authorization(final_plate, combined_conf, db)
                                    status = auth_result["status"] # AUTHORIZED | UNKNOWN | LOW_CONFIDENCE
                                    action = auth_result["action"]
                                    plate_log.info(f"Track #{track.track_id}: DECISION {final_plate} -> {status} / {action} "
                                                   f"(voted conf {combined_conf:.2f}; {auth_result.get('reason', '')})")

                                    # Save snapshots
                                    vehicle_crop = frame[vy1:vy2, vx1:vx2]
                                    veh_snap_url = save_snapshot(vehicle_crop, prefix="vehicle")
                                    plate_snap_url = save_snapshot(plate_crop, prefix="plate")

                                    # Save to GateEvent log with event_source and preserved raw_ocr
                                    event = GateEvent(
                                        gate_id=DEFAULT_GATE_ID,
                                        track_id=track.track_id,
                                        plate_number=raw_consensus,
                                        normalized_plate=final_plate,
                                        confidence_score=combined_conf,
                                        vehicle_type=track.cls_name,
                                        event_source="LIVE_GATE_EVENT",
                                        authorization_status=status,
                                        gate_action=action,
                                        vehicle_snapshot_url=veh_snap_url,
                                        plate_crop_url=plate_snap_url
                                    )
                                    db.add(event)
                                    db.commit()
                                    db.refresh(event)

                                    self.logged_track_ids.add(track.track_id)
                                    self.track_decisions[track.track_id] = status

                                    # If AUTHORIZED and AUTO_OPEN_GATE enabled, trigger barrier
                                    if status == "AUTHORIZED" and AUTO_OPEN_GATE:
                                        self.trigger_gate_barrier(
                                            duration_sec=GATE_OPEN_DURATION_SECONDS,
                                            reason=f"auto: {final_plate} authorized",
                                        )

                                    gate_info = self.get_gate_state()

                                    # Broadcast live event to React Dashboard
                                    payload = {
                                        "type": "NEW_GATE_EVENT",
                                        "event": event.to_dict(),
                                        "auth_info": auth_result,
                                        "gate_status": gate_info["status"],
                                        "gate_open_until": gate_info["gate_open_until"]
                                    }
                                    self.broadcast_event(payload)

                                finally:
                                    db.close()

                    # Draw plate boundary
                    cv2.rectangle(annotated_frame, (px1, py1), (px2, py2), (0, 255, 255), 2)

                # Check if this track is already resolved
                if track.track_id in self.temporal_aggregator.tracks:
                    th = self.temporal_aggregator.tracks[track.track_id]
                    if th.is_resolved and th.final_plate:
                        decision = self.track_decisions.get(track.track_id, "")
                        track_status_text = f"[{th.final_plate}] {decision or 'Track #' + str(track.track_id)}"
                        # Green = authorized, red = unknown/denied, amber = needs a guard
                        box_color = {
                            "AUTHORIZED": (0, 220, 50),
                            "UNKNOWN": (40, 40, 235),
                        }.get(decision, (0, 180, 255))

                # Draw vehicle bounding box & tag
                cv2.rectangle(annotated_frame, (vx1, vy1), (vx2, vy2), box_color, 2)
                # Label banner
                cv2.rectangle(annotated_frame, (vx1, max(0, vy1 - 24)), (vx1 + len(track_status_text) * 12, vy1), box_color, -1)
                cv2.putText(annotated_frame, track_status_text, (vx1 + 4, max(18, vy1 - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 2)

            # Process any timed-out tracks that exited without reaching consensus (Fail Closed)
            timed_out_tracks = self.temporal_aggregator.check_timeouts()
            for t_id, to_res in timed_out_tracks:
                if t_id not in self.logged_track_ids:
                    self.tracker.mark_resolved(t_id)
                    db = SessionLocal()
                    try:
                        to_plate = to_res.get("final_consensus", "UNKNOWN")
                        to_raw = to_res.get("raw_ocr", "UNKNOWN")
                        to_conf = to_res.get("confidence", 0.0)

                        to_event = GateEvent(
                            gate_id=DEFAULT_GATE_ID,
                            track_id=t_id,
                            plate_number=to_raw,
                            normalized_plate=to_plate,
                            confidence_score=to_conf,
                            vehicle_type="vehicle",
                            event_source="TIMEOUT_MANUAL_REVIEW",
                            authorization_status="MANUAL_REVIEW_PENDING",
                            gate_action="HOLD",
                            vehicle_snapshot_url="",
                            plate_crop_url=""
                        )
                        db.add(to_event)
                        db.commit()
                        db.refresh(to_event)
                        self.logged_track_ids.add(t_id)

                        gate_info = self.get_gate_state()
                        payload = {
                            "type": "NEW_GATE_EVENT",
                            "event": to_event.to_dict(),
                            "auth_info": {
                                "status": "MANUAL_REVIEW_PENDING",
                                "action": "HOLD",
                                "reason": "Track timed out without sufficient consensus"
                            },
                            "gate_status": gate_info["status"],
                            "gate_open_until": gate_info["gate_open_until"]
                        }
                        self.broadcast_event(payload)
                    finally:
                        db.close()

            # Draw Gate Barrier Status HUD
            with self._gate_lock:
                hud_status = self.gate_status
            status_color = (0, 255, 0) if hud_status == "OPEN" else (0, 0, 255)
            cv2.rectangle(annotated_frame, (w - 190, 15), (w - 20, 55), (20, 20, 20), -1)
            cv2.rectangle(annotated_frame, (w - 190, 15), (w - 20, 55), status_color, 2)
            cv2.putText(annotated_frame, f"BARRIER: {hud_status}", (w - 180, 42),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, status_color, 2)

            # Encode frame to JPEG
            ret_enc, jpeg = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if ret_enc:
                self.current_frame_jpeg = jpeg.tobytes()

            # Throttle to natural frame rate
            elapsed = time.time() - start_time
            sleep_time = max(0.005, delay - elapsed)
            time.sleep(sleep_time)

        cap.release()
        logger.info("Video capture released.")

# Global ingestion pipeline instance
pipeline = VideoIngestionPipeline()
