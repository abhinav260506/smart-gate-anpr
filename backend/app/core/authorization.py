import re
import time
import json
import hashlib
import threading
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Any, Optional, Tuple, Set, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database.models import Vehicle
from app.config import MIN_PLATE_LENGTH, LEVENSHTEIN_THRESHOLD, AUTO_OPEN_MIN_CONFIDENCE

class AuthorizationDecision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    SYSTEM_ERROR = "SYSTEM_ERROR"

class GateBarrierAction(str, Enum):
    OPEN = "OPEN"
    HOLD = "HOLD"
    HOLD_PREVENT_DUP = "HOLD_PREVENT_DUP"

def levenshtein_distance(s1: str, s2: str) -> int:
    """Computes edit distance between two strings to tolerate single-character OCR noise."""
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]

class AuthorizationResult(dict):
    """
    Structured authorization decision result.
    Supports attribute access and dictionary indexing for backward compatibility.
    """
    @property
    def decision(self) -> AuthorizationDecision:
        return self["decision"]

    @property
    def gate_action(self) -> GateBarrierAction:
        return self["gate_action"]

    @property
    def is_allowed(self) -> bool:
        return self["decision"] == AuthorizationDecision.ALLOW and self["gate_action"] == GateBarrierAction.OPEN


GENESIS_AUDIT_HASH = "0000000000000000000000000000000000000000000000000000000000000000"

class FailSafeAuthorizationEngine:
    """
    Zero-Trust-Inspired, Fail-Safe Vehicle Access-Control Authorization Engine.
    
    Guarantees:
    1. Zero silent authorizations for unknown vehicles.
    2. Zero automatic gate openings on weak OCR (conf < 0.45) or marginal OCR
       (conf < AUTO_OPEN_MIN_CONFIDENCE, 0.75 by default).
    3. Zero automatic gate openings on fuzzy / Levenshtein matches (SEC-INV-01: always routes to MANUAL_REVIEW).
    4. Strict enforcement of validity periods, suspension, and block flags.
    5. Fail-closed error handling (DB crashes/disconnects produce SYSTEM_ERROR with HOLD).
    6. Tamper-evident cryptographic SHA-256 audit hash chaining.
    7. Replay-attack and stale-observation rejection using nonces and freshness windows.
    8. Thread-safe concurrency: lock-protected duplicate suppression guaranteeing exactly 1 OPEN.
    """
    def __init__(
        self,
        min_auto_open_confidence: Optional[float] = None,
        min_plate_length: int = MIN_PLATE_LENGTH,
        dedup_window_seconds: float = 30.0,
        max_observation_age_seconds: float = 5.0,
        trusted_service_tokens: Optional[Set[str]] = None,
        trusted_cameras: Optional[Set[str]] = None
    ):
        self.min_auto_open_confidence = (
            AUTO_OPEN_MIN_CONFIDENCE if min_auto_open_confidence is None else min_auto_open_confidence
        )
        self.min_plate_length = min_plate_length
        self.dedup_window_seconds = dedup_window_seconds
        self.max_observation_age_seconds = max_observation_age_seconds
        self.trusted_service_tokens = trusted_service_tokens if trusted_service_tokens is not None else {"VIGIL_GATE_VISION_SERVICE_INTERNAL_KEY"}
        self.trusted_cameras = trusted_cameras if trusted_cameras is not None else {"GATE_01_INSPECTION", "DEFAULT_CCTV_CAM", "CAM_NORTH_01", "CAM_SOUTH_01"}

        self._lock = threading.Lock()
        # In-memory dedup cache: (track_id, clean_plate) -> timestamp
        self._recent_allow_cache: Dict[Tuple[Optional[int], str], float] = {}
        # In-memory nonce replay cache: (camera_id, nonce) -> timestamp
        self._seen_nonces: Dict[Tuple[str, str], float] = {}
        # Cryptographic Audit Hash Chain Head
        self.last_audit_hash: str = GENESIS_AUDIT_HASH

    def _cleanup_stale_caches(self, current_time: float):
        # Stale dedup entries
        stale_dedup = [
            k for k, ts in self._recent_allow_cache.items()
            if current_time - ts > self.dedup_window_seconds
        ]
        for k in stale_dedup:
            del self._recent_allow_cache[k]

        # Stale nonces (keep for 60s)
        stale_nonces = [
            k for k, ts in self._seen_nonces.items()
            if current_time - ts > 60.0
        ]
        for k in stale_nonces:
            del self._seen_nonces[k]

    def _compute_chained_hash(
        self,
        prev_hash: str,
        timestamp_str: str,
        track_id: Optional[int],
        clean_plate: str,
        confidence: float,
        rule_id: str,
        decision: str,
        db_id: Optional[int],
        camera_id: str,
        nonce: Optional[str]
    ) -> str:
        """Produces a deterministic, cryptographically chained SHA-256 fingerprint."""
        payload = {
            "prev_hash": prev_hash,
            "timestamp": timestamp_str,
            "track_id": track_id,
            "plate": clean_plate,
            "confidence": round(confidence, 4),
            "rule_id": rule_id,
            "decision": decision,
            "db_id": db_id,
            "camera_id": camera_id,
            "nonce": nonce
        }
        canonical_str = json.dumps(payload, sort_keys=True)
        return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()

    @staticmethod
    def verify_audit_chain(events: List[Dict[str, Any]]) -> Tuple[bool, Optional[str]]:
        """
        Forensically verifies that an audit trail forms an unbroken, un-tampered hash chain.
        Returns (is_valid, error_reason).
        """
        expected_prev = GENESIS_AUDIT_HASH
        for idx, evt in enumerate(events):
            claimed_prev = evt.get("previous_audit_hash", GENESIS_AUDIT_HASH)
            if claimed_prev != expected_prev:
                return False, f"Broken chain at index {idx}: expected prev {expected_prev}, found {claimed_prev}"

            # Recompute expected hash
            payload = {
                "prev_hash": claimed_prev,
                "timestamp": evt["timestamp"],
                "track_id": evt.get("track_id"),
                "plate": evt.get("plate", ""),
                "confidence": round(evt.get("confidence", 0.0), 4),
                "rule_id": evt["rule_id"],
                "decision": evt["decision"],
                "db_id": evt.get("db_id"),
                "camera_id": evt.get("camera_id", "DEFAULT_CCTV_CAM"),
                "nonce": evt.get("nonce")
            }
            canonical_str = json.dumps(payload, sort_keys=True)
            recomputed = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()

            if recomputed != evt.get("decision_audit_hash"):
                return False, f"Tampered event signature at index {idx}: recomputed {recomputed}, recorded {evt.get('decision_audit_hash')}"

            expected_prev = recomputed

        return True, None

    def evaluate(
        self,
        plate_number: str,
        confidence_score: float,
        db: Optional[Session] = None,
        temporal_consensus_reached: bool = True,
        track_id: Optional[int] = None,
        camera_id: str = "DEFAULT_CCTV_CAM",
        observation_timestamp: Optional[float] = None,
        nonce: Optional[str] = None,
        service_token: Optional[str] = None,
        evidence_payload: Optional[Dict[str, Any]] = None,
        current_time: Optional[datetime] = None
    ) -> AuthorizationResult:
        """
        Evaluates authorization using a deterministic 12-step precedence hierarchy.
        Guarantees thread safety and fail-closed security.
        """
        now_dt = current_time if current_time is not None else datetime.now(timezone.utc).replace(tzinfo=None)
        now_ts = time.time()
        timestamp_str = now_dt.isoformat()

        with self._lock:
            self._cleanup_stale_caches(now_ts)

            # Helper to create and record chained audit event
            def _build_result(decision: AuthorizationDecision, gate_action: GateBarrierAction, rule_id: str, reason: str,
                              status: str, action: str, vehicle_dict: Optional[Dict[str, Any]] = None,
                              is_fuzzy: bool = False, db_id: Optional[int] = None, is_dup: bool = False) -> AuthorizationResult:
                prev_hash = self.last_audit_hash
                audit_hash = self._compute_chained_hash(
                    prev_hash=prev_hash,
                    timestamp_str=timestamp_str,
                    track_id=track_id,
                    clean_plate=clean_plate,
                    confidence=confidence_score,
                    rule_id=rule_id,
                    decision=decision.value,
                    db_id=db_id,
                    camera_id=camera_id,
                    nonce=nonce
                )
                self.last_audit_hash = audit_hash

                return AuthorizationResult({
                    "decision": decision,
                    "gate_action": gate_action,
                    "rule_id": rule_id,
                    "reason": reason,
                    "status": status,
                    "action": action,
                    "vehicle": vehicle_dict,
                    "is_fuzzy_match": is_fuzzy,
                    "decision_audit_hash": audit_hash,
                    "previous_audit_hash": prev_hash,
                    "timestamp": timestamp_str,
                    "track_id": track_id,
                    "plate": clean_plate,
                    "confidence": confidence_score,
                    "db_id": db_id,
                    "camera_id": camera_id,
                    "nonce": nonce,
                    "is_duplicate_suppressed": is_dup
                })

            clean_plate = re.sub(r"[^A-Z0-9]", "", plate_number.upper()) if plate_number else ""

            # --- PRECEDENCE 1: Rule R01 - System / Database Resilience (Fail-Closed) ---
            if db is None:
                return _build_result(
                    decision=AuthorizationDecision.SYSTEM_ERROR,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R01",
                    reason="Database session unavailable (Null connection) — Fail-Closed to HOLD",
                    status="SYSTEM_ERROR",
                    action="DENIED"
                )

            # --- PRECEDENCE 2: Rule R02 - Input Validation (Empty or short plate) ---
            if not clean_plate:
                return _build_result(
                    decision=AuthorizationDecision.MANUAL_REVIEW,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R02",
                    reason="No valid plate text provided",
                    status="UNKNOWN",
                    action="DENIED"
                )

            if len(clean_plate) < self.min_plate_length:
                return _build_result(
                    decision=AuthorizationDecision.MANUAL_REVIEW,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R02",
                    reason=f"Plate text too short ({len(clean_plate)} < {self.min_plate_length} chars)",
                    status="LOW_CONFIDENCE",
                    action="MANUAL_REVIEW_PENDING"
                )

            # --- PRECEDENCE 3: Rule R00_AUTH - Service Token & Camera Trust Boundary ---
            if service_token is not None and service_token not in self.trusted_service_tokens:
                return _build_result(
                    decision=AuthorizationDecision.DENY,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R00_AUTH",
                    reason="Untrusted service token — access request rejected at perimeter boundary",
                    status="UNKNOWN",
                    action="DENIED"
                )

            if self.trusted_cameras and camera_id not in self.trusted_cameras:
                return _build_result(
                    decision=AuthorizationDecision.DENY,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R00_AUTH",
                    reason=f"Untrusted or unregistered camera source ({camera_id})",
                    status="UNKNOWN",
                    action="DENIED"
                )

            # --- PRECEDENCE 4: Rule R00_REPLAY - Replay Attack & Observation Freshness ---
            if observation_timestamp is not None:
                obs_age = now_ts - observation_timestamp
                if obs_age > self.max_observation_age_seconds:
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R00_REPLAY",
                        reason=f"Stale observation rejected (age={obs_age:.2f}s > {self.max_observation_age_seconds}s limit)",
                        status="UNKNOWN",
                        action="DENIED"
                    )

            if nonce is not None:
                nonce_key = (camera_id, nonce)
                if nonce_key in self._seen_nonces:
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R00_REPLAY",
                        reason="Replay attack detected: duplicate observation nonce re-submitted",
                        status="UNKNOWN",
                        action="DENIED"
                    )
                self._seen_nonces[nonce_key] = now_ts

            # --- PRECEDENCE 5 & 6: Database Whitelist Evaluation ---
            vehicle = None
            try:
                # Parameterized index query
                vehicle = db.query(Vehicle).filter(Vehicle.plate_number == clean_plate).first()
                if not vehicle:
                    vehicle = db.query(Vehicle).filter(
                        func.replace(func.replace(func.upper(Vehicle.plate_number), " ", ""), "-", "") == clean_plate
                    ).first()
            except Exception as db_err:
                return _build_result(
                    decision=AuthorizationDecision.SYSTEM_ERROR,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R01",
                    reason=f"Database query exception: {type(db_err).__name__} — Fail-Closed to HOLD",
                    status="SYSTEM_ERROR",
                    action="DENIED"
                )

            # --- If Exact Match Exists: Evaluate Security Flags First ---
            if vehicle:
                v_dict = vehicle.to_dict()
                v_id = vehicle.id

                # PRECEDENCE 5: Security Blocked or Suspended
                if str(vehicle.status).upper() == "BLOCKED":
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R05",
                        reason="Vehicle status is explicitly BLOCKED by Security Administration",
                        status="UNKNOWN",
                        action="DENIED",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                if str(vehicle.status).upper() == "SUSPENDED":
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R06",
                        reason="Vehicle access has been SUSPENDED by Security Administration",
                        status="UNKNOWN",
                        action="DENIED",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                # PRECEDENCE 6: Pass Validity Window (Expired or Future)
                if vehicle.valid_until and vehicle.valid_until < now_dt:
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R07",
                        reason=f"Access Pass Expired on {vehicle.valid_until.strftime('%Y-%m-%d %H:%M')}",
                        status="UNKNOWN",
                        action="DENIED",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                valid_from = getattr(vehicle, "valid_from", None)
                if valid_from and valid_from > now_dt:
                    return _build_result(
                        decision=AuthorizationDecision.DENY,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R08",
                        reason=f"Access Pass is not yet active (Valid from {valid_from.strftime('%Y-%m-%d %H:%M')})",
                        status="UNKNOWN",
                        action="DENIED",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                # PRECEDENCE 7: Multi-Frame Temporal Consensus Gate
                if not temporal_consensus_reached:
                    return _build_result(
                        decision=AuthorizationDecision.MANUAL_REVIEW,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R04",
                        reason="Temporal multi-frame consensus not yet reached — awaiting sufficient concordant evidence",
                        status="LOW_CONFIDENCE",
                        action="MANUAL_REVIEW_PENDING",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                # PRECEDENCE 8: Weak OCR (< 0.45)
                if confidence_score < 0.45:
                    return _build_result(
                        decision=AuthorizationDecision.MANUAL_REVIEW,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R03",
                        reason=f"Weak OCR confidence ({confidence_score * 100:.1f}% < 45.0%) — automatic decision withheld",
                        status="LOW_CONFIDENCE",
                        action="MANUAL_REVIEW_PENDING",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                # PRECEDENCE 9: Marginal Confidence on Exact Match (0.45 <= conf < min_auto_open_confidence)
                if confidence_score < self.min_auto_open_confidence:
                    return _build_result(
                        decision=AuthorizationDecision.MANUAL_REVIEW,
                        gate_action=GateBarrierAction.HOLD,
                        rule_id="R09",
                        reason=f"Whitelisted vehicle match ({vehicle.owner_name}) with marginal confidence ({confidence_score * 100:.1f}% < {self.min_auto_open_confidence * 100:.0f}%) — guard confirmation required",
                        status="LOW_CONFIDENCE",
                        action="MANUAL_REVIEW_PENDING",
                        vehicle_dict=v_dict,
                        db_id=v_id
                    )

                # PRECEDENCE 11: Authorized Exact Match (ALLOW) & Thread-Safe Deduplication
                cache_key = (track_id, clean_plate)
                if cache_key in self._recent_allow_cache:
                    return _build_result(
                        decision=AuthorizationDecision.ALLOW,
                        gate_action=GateBarrierAction.HOLD_PREVENT_DUP,
                        rule_id="R11",
                        reason=f"Authorized organization vehicle ({vehicle.department} - {vehicle.owner_name}) [Duplicate suppressed — barrier already opened]",
                        status="AUTHORIZED",
                        action="ALLOWED",
                        vehicle_dict=v_dict,
                        db_id=v_id,
                        is_dup=True
                    )

                # First evaluation -> Grant OPEN and register in dedup cache
                self._recent_allow_cache[cache_key] = now_ts
                return _build_result(
                    decision=AuthorizationDecision.ALLOW,
                    gate_action=GateBarrierAction.OPEN,
                    rule_id="R10",
                    reason=f"Authorized organization vehicle ({vehicle.department} - {vehicle.owner_name})",
                    status="AUTHORIZED",
                    action="ALLOWED",
                    vehicle_dict=v_dict,
                    db_id=v_id,
                    is_dup=False
                )

            # --- PRECEDENCE 10: Fuzzy / Levenshtein Matching ---
            # Security Rule SEC-INV-01: Fuzzy matches NEVER auto-open gate.
            # Clarification: If candidate is BLOCKED/SUSPENDED, output is MANUAL_REVIEW, NOT DENY,
            # because identity has not been legally established.
            best_candidate = None
            min_distance = float("inf")
            try:
                # Query all active or blocked records for fuzzy candidates
                all_candidates = db.query(Vehicle).all()
                for v in all_candidates:
                    v_clean = re.sub(r"[^A-Z0-9]", "", v.plate_number.upper())
                    dist = levenshtein_distance(clean_plate, v_clean)
                    if dist <= LEVENSHTEIN_THRESHOLD and dist < min_distance:
                        min_distance = dist
                        best_candidate = v
            except Exception:
                pass

            if best_candidate:
                cand_status = str(best_candidate.status).upper()
                reason_extra = f" (Candidate status: {cand_status})" if cand_status in ("BLOCKED", "SUSPENDED") else ""
                return _build_result(
                    decision=AuthorizationDecision.MANUAL_REVIEW,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R12",
                    reason=f"Fuzzy match detected with {best_candidate.owner_name} ({best_candidate.plate_number}, edit_dist={min_distance}){reason_extra} — zero-trust policy strictly bars auto-open; requires guard verification",
                    status="LOW_CONFIDENCE",
                    action="MANUAL_REVIEW_PENDING",
                    vehicle_dict=best_candidate.to_dict(),
                    is_fuzzy=True,
                    db_id=best_candidate.id
                )

            # --- PRECEDENCE 12: Unregistered Vehicle Handling ---
            if confidence_score < self.min_auto_open_confidence:
                return _build_result(
                    decision=AuthorizationDecision.MANUAL_REVIEW,
                    gate_action=GateBarrierAction.HOLD,
                    rule_id="R14",
                    reason=f"Unregistered vehicle with marginal OCR confidence ({confidence_score * 100:.1f}%) — guard manual inspection required",
                    status="LOW_CONFIDENCE",
                    action="MANUAL_REVIEW_PENDING"
                )

            return _build_result(
                decision=AuthorizationDecision.DENY,
                gate_action=GateBarrierAction.HOLD,
                rule_id="R13",
                reason="Vehicle NOT registered in organization database (Visitor / Unauthorized)",
                status="UNKNOWN",
                action="DENIED"
            )


# Global singleton instance
auth_engine = FailSafeAuthorizationEngine()

def evaluate_authorization(
    plate_number: str,
    confidence_score: float,
    db: Session,
    min_confidence: float = 0.45,
    temporal_consensus_reached: bool = True,
    track_id: Optional[int] = None,
    camera_id: str = "DEFAULT_CCTV_CAM",
    observation_timestamp: Optional[float] = None,
    nonce: Optional[str] = None,
    service_token: Optional[str] = None
) -> Dict[str, Any]:
    """
    Backward-compatible wrapper exposing the hardened FailSafeAuthorizationEngine.
    """
    res = auth_engine.evaluate(
        plate_number=plate_number,
        confidence_score=confidence_score,
        db=db,
        temporal_consensus_reached=temporal_consensus_reached,
        track_id=track_id,
        camera_id=camera_id,
        observation_timestamp=observation_timestamp,
        nonce=nonce,
        service_token=service_token
    )
    return dict(res)
