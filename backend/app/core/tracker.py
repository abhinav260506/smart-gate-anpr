import numpy as np
from enum import Enum
from typing import List, Dict, Tuple, Optional
from scipy.optimize import linear_sum_assignment

class TrackState(str, Enum):
    TENTATIVE = "TENTATIVE"    # Initial detection, unconfirmed
    ACTIVE = "ACTIVE"          # Confirmed, actively tracked with detection hits
    COASTING = "COASTING"      # Missed detection, position predicted by Kalman filter
    RESOLVED = "RESOLVED"      # Access decision finalized for this vehicle
    DELETED = "DELETED"        # Vehicle exited scene or expired

def calculate_iou(boxA: Tuple[int, int, int, int], boxB: Tuple[int, int, int, int]) -> float:
    """Computes Intersection over Union (IoU) between two bounding boxes (x1, y1, x2, y2)."""
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])

    interArea = max(0, xB - xA) * max(0, yB - yA)
    boxAArea = max(0, boxA[2] - boxA[0]) * max(0, boxA[3] - boxA[1])
    boxBArea = max(0, boxB[2] - boxB[0]) * max(0, boxB[3] - boxB[1])

    denom = float(boxAArea + boxBArea - interArea)
    return interArea / denom if denom > 0 else 0.0

class KalmanBoxTracker:
    """
    2D Constant Velocity Kalman Filter for tracking bounding boxes in image space.
    State vector: [xc, yc, s, r, v_xc, v_yc, v_s]
    where xc, yc is center position, s is scale (area), r is aspect ratio (w/h).
    """
    count = 0

    def __init__(self, bbox: Tuple[int, int, int, int]):
        # State dimension: 7, Measurement dimension: 4
        self.dim_x = 7
        self.dim_z = 4

        # State transition matrix F
        self.F = np.eye(self.dim_x)
        for i in range(3):
            self.F[i, i + 4] = 1.0  # position = position + velocity * dt (dt=1)

        # Measurement matrix H
        self.H = np.zeros((self.dim_z, self.dim_x))
        for i in range(self.dim_z):
            self.H[i, i] = 1.0

        # State covariance matrix P
        self.P = np.eye(self.dim_x) * 10.0
        self.P[4:, 4:] *= 100.0  # high initial uncertainty for velocity

        # Measurement uncertainty R
        self.R = np.eye(self.dim_z)
        self.R[0:2, 0:2] *= 1.0
        self.R[2, 2] *= 10.0
        self.R[3, 3] *= 10.0

        # Process noise covariance Q
        self.Q = np.eye(self.dim_x)
        self.Q[0:4, 0:4] *= 1.0
        self.Q[4:, 4:] *= 0.01

        # Initial state x
        self.x = np.zeros((self.dim_x, 1))
        self.x[:4] = self._bbox_to_z(bbox)

        self.history = []
        self.hits = 0
        self.hit_streak = 0
        self.time_since_update = 0

    def _bbox_to_z(self, bbox: Tuple[int, int, int, int]) -> np.ndarray:
        w = max(1.0, float(bbox[2] - bbox[0]))
        h = max(1.0, float(bbox[3] - bbox[1]))
        xc = bbox[0] + w / 2.0
        yc = bbox[1] + h / 2.0
        s = w * h
        r = w / float(h)
        return np.array([[xc], [yc], [s], [r]])

    def _z_to_bbox(self, z: np.ndarray) -> Tuple[int, int, int, int]:
        xc = float(z[0, 0])
        yc = float(z[1, 0])
        s = max(1.0, float(z[2, 0]))
        r = max(0.1, float(z[3, 0]))

        w = np.sqrt(s * r)
        h = s / float(w) if w > 0 else 1.0

        x1 = int(round(xc - w / 2.0))
        y1 = int(round(yc - h / 2.0))
        x2 = int(round(xc + w / 2.0))
        y2 = int(round(yc + h / 2.0))
        return (x1, y1, x2, y2)

    def predict(self) -> Tuple[int, int, int, int]:
        # Advance state: x = F * x
        if (self.x[6, 0] + self.x[2, 0]) <= 0:
            self.x[6, 0] = 0.0
        self.x = np.dot(self.F, self.x)
        self.P = np.dot(np.dot(self.F, self.P), self.F.T) + self.Q

        self.time_since_update += 1
        self.history.append(self._z_to_bbox(self.x))
        return self.history[-1]

    def update(self, bbox: Tuple[int, int, int, int]):
        self.time_since_update = 0
        self.history = []
        self.hits += 1
        self.hit_streak += 1

        z = self._bbox_to_z(bbox)
        # Innovation y = z - H * x
        y = z - np.dot(self.H, self.x)
        # Innovation covariance S = H * P * H.T + R
        S = np.dot(np.dot(self.H, self.P), self.H.T) + self.R
        # Kalman gain K = P * H.T * inv(S)
        K = np.dot(np.dot(self.P, self.H.T), np.linalg.inv(S))
        # Update state: x = x + K * y
        self.x = self.x + np.dot(K, y)
        # Update covariance: P = (I - K * H) * P
        I = np.eye(self.dim_x)
        self.P = np.dot(I - np.dot(K, self.H), self.P)

    def get_state(self) -> Tuple[int, int, int, int]:
        return self._z_to_bbox(self.x)

class TrackedVehicle:
    """Represents a vehicle track with its motion state, history, and status."""
    def __init__(self, track_id: int, bbox: Tuple[int, int, int, int], cls_name: str, confidence: float, min_hits: int = 1):
        self.track_id = track_id
        self.bbox = bbox
        self.cls_name = cls_name
        self.confidence = confidence
        self.min_hits = min_hits
        self.hits = 1
        self.state: TrackState = TrackState.ACTIVE if min_hits <= 1 else TrackState.TENTATIVE
        self.kalman = KalmanBoxTracker(bbox)
        self.lost_frames = 0
        self.age = 1
        self.plate_bbox: Optional[Tuple[int, int, int, int]] = None
        self.centroid_history: List[Tuple[int, int]] = []
        self._record_centroid(bbox)

    def _record_centroid(self, box: Tuple[int, int, int, int]):
        cx = (box[0] + box[2]) // 2
        cy = (box[1] + box[3]) // 2
        self.centroid_history.append((cx, cy))
        if len(self.centroid_history) > 50:
            self.centroid_history.pop(0)

    @property
    def history(self) -> List[Tuple[int, int]]:
        return self.centroid_history

    def predict(self) -> Tuple[int, int, int, int]:
        self.age += 1
        pred_box = self.kalman.predict()
        self.bbox = pred_box
        self.lost_frames += 1
        if self.lost_frames > 0 and self.state == TrackState.ACTIVE:
            self.state = TrackState.COASTING
        return pred_box

    def update(self, bbox: Tuple[int, int, int, int], confidence: float, cls_name: Optional[str] = None):
        self.bbox = bbox
        self.confidence = confidence
        if cls_name:
            self.cls_name = cls_name
        self.kalman.update(bbox)
        self.lost_frames = 0
        self.hits += 1
        self._record_centroid(bbox)

        # Confirm track if it accumulated sufficient hits
        if self.hits >= self.min_hits and self.state == TrackState.TENTATIVE:
            self.state = TrackState.ACTIVE
        elif self.state == TrackState.COASTING:
            self.state = TrackState.ACTIVE

class VehicleTracker:
    """
    Robust Multi-Object Tracker for vehicles entering/exiting CCTV gates.
    Integrates Kalman Filter motion prediction with optimal bipartite matching (Hungarian algorithm).
    Guarantees stable track IDs across crossing paths, tailgating, and missed detections.
    """
    def __init__(
        self,
        iou_threshold: float = 0.25,
        max_lost_frames: int = 15,
        min_hits_to_confirm: int = 1
    ):
        self.iou_threshold = iou_threshold
        self.max_lost_frames = max_lost_frames
        self.min_hits = min_hits_to_confirm
        self.next_track_id = 1
        self.tracks: Dict[int, TrackedVehicle] = {}

    def update(self, detections: List[Dict]) -> List[TrackedVehicle]:
        """
        Updates all tracks using newly received detections.
        Each detection is a dict: {'bbox': (x1, y1, x2, y2), 'class_name': str, 'confidence': float}
        Returns list of active/confirmed vehicles currently visible or coasting in the gate area.
        """
        # 1. Kalman Prediction step for all existing tracks
        for track in self.tracks.values():
            track.predict()

        # 2. Association step
        track_ids = list(self.tracks.keys())
        num_tracks = len(track_ids)
        num_dets = len(detections)

        matched_tracks = set()
        matched_dets = set()

        if num_tracks > 0 and num_dets > 0:
            cost_matrix = np.zeros((num_tracks, num_dets), dtype=np.float32)

            for i, tid in enumerate(track_ids):
                t = self.tracks[tid]
                t_box = t.bbox
                t_cx = (t_box[0] + t_box[2]) / 2.0
                t_cy = (t_box[1] + t_box[3]) / 2.0

                for j, det in enumerate(detections):
                    d_box = det['bbox']
                    d_cx = (d_box[0] + d_box[2]) / 2.0
                    d_cy = (d_box[1] + d_box[3]) / 2.0

                    iou = calculate_iou(t_box, d_box)
                    # Spatial centroid distance normalized
                    dist = np.hypot(t_cx - d_cx, t_cy - d_cy) / 500.0
                    # Class mismatch penalty
                    class_penalty = 0.3 if t.cls_name != det.get('class_name', t.cls_name) else 0.0

                    # Cost: high cost for low IoU or large distance
                    cost = (1.0 - iou) * 0.6 + min(dist, 1.0) * 0.3 + class_penalty * 0.1
                    cost_matrix[i, j] = cost

            # Solve optimal matching with Hungarian algorithm
            row_ind, col_ind = linear_sum_assignment(cost_matrix)

            for r, c in zip(row_ind, col_ind):
                tid = track_ids[r]
                det = detections[c]
                iou = calculate_iou(self.tracks[tid].bbox, det['bbox'])

                # Gating threshold: accept match if IoU >= threshold or cost is low
                if cost_matrix[r, c] < 0.75 or iou >= self.iou_threshold:
                    self.tracks[tid].update(
                        det['bbox'],
                        det['confidence'],
                        det.get('class_name', None)
                    )
                    matched_tracks.add(tid)
                    matched_dets.add(c)

        # 3. Handle unmatched detections -> create new tracks
        for j, det in enumerate(detections):
            if j not in matched_dets:
                new_track = TrackedVehicle(
                    track_id=self.next_track_id,
                    bbox=det['bbox'],
                    cls_name=det['class_name'],
                    confidence=det['confidence'],
                    min_hits=self.min_hits
                )
                self.tracks[self.next_track_id] = new_track
                self.next_track_id += 1

        # 4. Prune dead tracks that exceeded max_lost_frames
        to_delete = []
        for tid, track in self.tracks.items():
            if track.lost_frames > self.max_lost_frames:
                track.state = TrackState.DELETED
                to_delete.append(tid)

        for tid in to_delete:
            del self.tracks[tid]

        # Return tracks that are either confirmed ACTIVE, COASTING, or RESOLVED
        return [
            t for t in self.tracks.values()
            if t.state in (TrackState.ACTIVE, TrackState.COASTING, TrackState.RESOLVED) or (t.hits >= self.min_hits and t.lost_frames <= 3)
        ]

    def mark_resolved(self, track_id: int):
        """Marks vehicle track as resolved once access decision has been finalized."""
        if track_id in self.tracks:
            self.tracks[track_id].state = TrackState.RESOLVED

RobustVehicleTracker = VehicleTracker
