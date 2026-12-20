import time
import numpy as np
from collections import defaultdict, Counter
from typing import Dict, List, Optional, Tuple, Any
from app.core.quality import evaluate_plate_quality
from app.config import TEMPORAL_VOTING_WINDOW

class ConsensusResult(dict):
    """
    Result dictionary that also supports legacy 2-tuple unpacking (plate, confidence)
    and attribute/dictionary indexing.
    """
    def __iter__(self):
        yield self.get("final_consensus", "")
        yield self.get("aggregated_confidence", 0.0)

    def __getitem__(self, key):
        if isinstance(key, int):
            if key == 0:
                return self.get("final_consensus", "")
            elif key == 1:
                return self.get("aggregated_confidence", 0.0)
        return super().__getitem__(key)


def evaluate_observation_quality(
    crop: Optional[np.ndarray] = None,
    quality_score: Optional[float] = None
) -> Tuple[bool, float, str]:
    """
    Validates crop quality before admitting into the observation buffer.
    Rejects blur (Laplacian variance < 35) or invalid aspect ratios (< 1.5 or > 6.5).
    Returns (passed, normalized_quality_score, reason).
    """
    if crop is not None and crop.size > 0:
        passed, info = evaluate_plate_quality(
            crop,
            min_sharpness=35.0,
            min_ar=1.5,
            max_ar=6.5
        )
        if not passed:
            reason = info.get("reason", "Failed quality gate")
            if info.get("is_blurry", False):
                reason = f"Image blurry (sharpness={info.get('sharpness', 0.0)} < 35.0)"
            return False, 0.0, reason

        sharpness = info.get("sharpness", 50.0)
        norm_score = min(1.0, max(0.4, sharpness / 200.0))
        return True, float(norm_score), "OK"

    if quality_score is not None:
        if quality_score < 0.35:
            return False, float(quality_score), "Low quality score"
        return True, float(quality_score), "OK"

    return True, 0.85, "OK"


class VehicleTrackHistory:
    """
    Maintains the observation buffer, multi-frame OCR history, and consensus
    state for an individual tracked vehicle instance.
    """
    def __init__(self, track_id: int):
        self.track_id = track_id
        self.readings: List[Dict[str, Any]] = []
        self.snapshots: List[str] = []
        self.crops: List[str] = []
        self.is_resolved: bool = False
        self.final_result: Optional[ConsensusResult] = None
        self.first_seen: float = time.time()
        self.last_seen: float = time.time()

    @property
    def final_plate(self) -> Optional[str]:
        if self.final_result:
            return self.final_result.get("final_consensus")
        return None

    def add_reading(
        self,
        plate: str,
        confidence: float,
        raw_ocr: Optional[str] = None,
        preprocessing_method: Optional[str] = None,
        frame_id: Optional[str] = None,
        snapshot_path: Optional[str] = None,
        crop_path: Optional[str] = None,
        crop_img: Optional[np.ndarray] = None,
        quality_score: Optional[float] = None
    ) -> bool:
        """
        Adds a plate observation into the buffer after quality gating.
        Calculates weighted evidence: Weight = Confidence * (0.7 + 0.3 * QualityScore).
        Returns True if observation was admitted, False if rejected by quality filter.
        """
        self.last_seen = time.time()

        passed_quality, q_score, reason = evaluate_observation_quality(crop_img, quality_score)
        if not passed_quality:
            return False

        clean_norm = plate if plate else ""
        raw = raw_ocr if raw_ocr is not None else clean_norm
        method = preprocessing_method if preprocessing_method is not None else "clahe_grayscale"
        fid = frame_id if frame_id is not None else f"FRM_{len(self.readings)+1:04d}"

        if clean_norm and len(clean_norm) >= 5:
            weight = float(confidence) * (0.7 + 0.3 * q_score)

            reading_entry = {
                "frame_id": fid,
                "raw_ocr": raw,
                "normalized_ocr": clean_norm,
                "confidence": float(confidence),
                "quality_score": float(q_score),
                "weight": float(weight),
                "preprocessing_method": method,
                "timestamp": self.last_seen
            }
            self.readings.append(reading_entry)

            if snapshot_path:
                self.snapshots.append(snapshot_path)
            if crop_path:
                self.crops.append(crop_path)
            return True

        return False

    def vote_best_plate(
        self,
        min_samples: Optional[int] = None,
        min_concordant: int = 3,
        min_accumulated_weight: float = 2.2
    ) -> Optional[ConsensusResult]:
        """
        Aggregates OCR readings across frames using frequency and confidence weighting.
        Selects final plate only when sufficient evidence exists:
        - At least `min_concordant` agreeing readings.
        - Accumulated evidence weight >= `min_accumulated_weight`.
        """
        if min_samples is not None:
            min_concordant = min_samples
            min_accumulated_weight = min_samples * 0.7

        if len(self.readings) < min_concordant:
            return None

        score_by_plate = defaultdict(float)
        count_by_plate = defaultdict(int)
        conf_sum_by_plate = defaultdict(float)
        method_by_plate = defaultdict(list)
        raw_by_plate = defaultdict(list)

        for r in self.readings:
            p = r["normalized_ocr"]
            w = r["weight"]
            c = r["confidence"]
            score_by_plate[p] += w
            count_by_plate[p] += 1
            conf_sum_by_plate[p] += c
            method_by_plate[p].append(r["preprocessing_method"])
            raw_by_plate[p].append(r["raw_ocr"])

        if not score_by_plate:
            return None

        best_plate = max(score_by_plate.keys(), key=lambda p: score_by_plate[p])
        winning_weight = score_by_plate[best_plate]
        winning_count = count_by_plate[best_plate]
        avg_conf = conf_sum_by_plate[best_plate] / max(1, winning_count)

        if winning_count < min_concordant or winning_weight < min_accumulated_weight:
            return None

        same_len_readings = [r for r in self.readings if len(r["normalized_ocr"]) == len(best_plate)]
        if len(same_len_readings) >= min_concordant:
            refined_chars = []
            for i in range(len(best_plate)):
                char_weights = defaultdict(float)
                for r in same_len_readings:
                    char_weights[r["normalized_ocr"][i]] += r["weight"]
                voted_char = max(char_weights.keys(), key=lambda c: char_weights[c])
                refined_chars.append(voted_char)
            best_plate = "".join(refined_chars)

        primary_method = Counter(method_by_plate.get(best_plate, ["clahe_grayscale"])).most_common(1)[0][0]
        winning_raw = Counter(raw_by_plate.get(best_plate, [best_plate])).most_common(1)[0][0]

        res = ConsensusResult({
            "final_consensus": best_plate,
            "raw_ocr": winning_raw,
            "normalized_ocr": best_plate,
            "confidence": min(float(avg_conf), 1.0),
            "aggregated_confidence": min(float(avg_conf), 1.0),
            "concordant_count": winning_count,
            "accumulated_weight": winning_weight,
            "sufficient_evidence": True,
            "timed_out": False,
            "requires_manual_review": False,
            "preprocessing_method": primary_method,
            "frame_level_results": list(self.readings),
            "total_votes": len(self.readings)
        })
        return res

    def finalize_on_timeout(self) -> ConsensusResult:
        """
        Handles track timeout / vehicle departure without sufficient consensus.
        Fails closed by routing to MANUAL_REVIEW_PENDING.
        Preserves whatever evidence was gathered for the audit log.
        """
        self.is_resolved = True

        if self.readings:
            score_by_plate = defaultdict(float)
            raw_by_plate = defaultdict(list)
            for r in self.readings:
                score_by_plate[r["normalized_ocr"]] += r["weight"]
                raw_by_plate[r["normalized_ocr"]].append(r["raw_ocr"])

            best_candidate = max(score_by_plate.keys(), key=lambda p: score_by_plate[p])
            best_raw = Counter(raw_by_plate[best_candidate]).most_common(1)[0][0]
            avg_conf = score_by_plate[best_candidate] / max(1, len(self.readings))
        else:
            best_candidate = "UNKNOWN"
            best_raw = "UNKNOWN"
            avg_conf = 0.0

        res = ConsensusResult({
            "final_consensus": best_candidate,
            "raw_ocr": best_raw,
            "normalized_ocr": best_candidate,
            "confidence": float(avg_conf),
            "aggregated_confidence": float(avg_conf),
            "sufficient_evidence": False,
            "timed_out": True,
            "requires_manual_review": True,
            "authorization_status": "MANUAL_REVIEW_PENDING",
            "frame_level_results": list(self.readings),
            "total_votes": len(self.readings)
        })
        self.final_result = res
        return res


class TemporalAggregator:
    """
    Manages active vehicle tracks and aggregates OCR readings across consecutive video frames.
    Enforces quality gating, sufficient evidence before resolution, and fail-closed timeouts.
    """
    def __init__(
        self,
        ttl_seconds: float = 15.0,
        min_votes_required: Optional[int] = None,
        min_accumulated_weight: float = 2.2
    ):
        self.tracks: Dict[int, VehicleTrackHistory] = {}
        self.ttl_seconds = ttl_seconds
        self.min_votes = min_votes_required if min_votes_required is not None else 3
        self.min_weight = min(min_accumulated_weight, self.min_votes * 0.7)

    def update(
        self,
        track_id: int,
        plate: str,
        confidence: float,
        snapshot_path: Optional[str] = None,
        crop_path: Optional[str] = None,
        raw_ocr: Optional[str] = None,
        preprocessing_method: Optional[str] = None,
        frame_id: Optional[str] = None,
        crop_img: Optional[np.ndarray] = None,
        quality_score: Optional[float] = None
    ) -> Optional[ConsensusResult]:
        self.cleanup_stale_tracks()

        if track_id not in self.tracks:
            self.tracks[track_id] = VehicleTrackHistory(track_id)

        track = self.tracks[track_id]
        if track.is_resolved and track.final_result is not None:
            return track.final_result

        admitted = track.add_reading(
            plate=plate,
            confidence=confidence,
            raw_ocr=raw_ocr,
            preprocessing_method=preprocessing_method,
            frame_id=frame_id,
            snapshot_path=snapshot_path,
            crop_path=crop_path,
            crop_img=crop_img,
            quality_score=quality_score
        )

        if not admitted:
            return None

        result = track.vote_best_plate(
            min_concordant=self.min_votes,
            min_accumulated_weight=self.min_weight
        )

        if result and result.get("sufficient_evidence", False):
            track.final_result = result
            track.is_resolved = True
            return result

        return None

    def check_timeouts(self, current_time: Optional[float] = None) -> List[Tuple[int, ConsensusResult]]:
        """
        Inspects all active tracks. If any track hasn't received observations
        within ttl_seconds and is unresolved, finalizes it as MANUAL_REVIEW_PENDING.
        Returns list of (track_id, ConsensusResult).
        """
        now = current_time if current_time is not None else time.time()
        timed_out_results = []

        for tid, track in list(self.tracks.items()):
            if not track.is_resolved and (now - track.last_seen > self.ttl_seconds):
                timeout_res = track.finalize_on_timeout()
                timed_out_results.append((tid, timeout_res))

        return timed_out_results

    def cleanup_stale_tracks(self, current_time: Optional[float] = None):
        """Removes tracks that have been resolved and inactive for > 60 seconds."""
        now = current_time if current_time is not None else time.time()
        stale_ids = [
            tid for tid, t in self.tracks.items()
            if t.is_resolved and (now - t.last_seen > 60.0)
        ]
        for tid in stale_ids:
            del self.tracks[tid]
