from collections.abc import Sequence

import numpy as np

from contracts.detection import Detection
from contracts.tracking import FrameResult, Track

try:
    import lap as _lap
except ImportError:
    _lap = None


class _KalmanFilter:
    def __init__(self) -> None:
        self._F = np.eye(8, dtype=np.float64)
        for i in range(4):
            self._F[i, i + 4] = 1.0
        self._H = np.zeros((4, 8), dtype=np.float64)
        for i in range(4):
            self._H[i, i] = 1.0
        self._std_pos = 1.0 / 20.0
        self._std_vel = 1.0 / 160.0

    def initiate(self, measurement: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        mean = np.zeros(8, dtype=np.float64)
        mean[:4] = measurement
        std = np.array(
            [
                2.0 * self._std_pos * measurement[3],
                2.0 * self._std_pos * measurement[3],
                1e-2,
                2.0 * self._std_pos * measurement[3],
                10.0 * self._std_vel * measurement[3],
                10.0 * self._std_vel * measurement[3],
                1e-5,
                10.0 * self._std_vel * measurement[3],
            ],
            dtype=np.float64,
        )
        covariance = np.diag(std**2)
        return mean, covariance

    def predict(
        self, mean: np.ndarray, covariance: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        std_pos = np.array(
            [
                self._std_pos * mean[3],
                self._std_pos * mean[3],
                1e-2,
                self._std_pos * mean[3],
            ],
            dtype=np.float64,
        )
        std_vel = np.array(
            [
                self._std_vel * mean[3],
                self._std_vel * mean[3],
                1e-5,
                self._std_vel * mean[3],
            ],
            dtype=np.float64,
        )
        motion_cov = np.diag(np.square(np.concatenate([std_pos, std_vel])))
        mean = self._F @ mean
        covariance = self._F @ covariance @ self._F.T + motion_cov
        return mean, covariance

    def update(
        self, mean: np.ndarray, covariance: np.ndarray, measurement: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        std = np.array(
            [
                self._std_pos * mean[3],
                self._std_pos * mean[3],
                1e-1,
                self._std_pos * mean[3],
            ],
            dtype=np.float64,
        )
        innovation_cov = np.diag(std**2)
        projected_mean = self._H @ mean
        projected_cov = self._H @ covariance @ self._H.T + innovation_cov
        kalman_gain = covariance @ self._H.T @ np.linalg.inv(projected_cov)
        innovation = measurement - projected_mean
        mean = mean + kalman_gain @ innovation
        covariance = covariance - kalman_gain @ projected_cov @ kalman_gain.T
        return mean, covariance


def _tlbr_to_measurement(bbox: np.ndarray) -> np.ndarray:
    x1 = float(bbox[0])
    y1 = float(bbox[1])
    x2 = float(bbox[2])
    y2 = float(bbox[3])
    width = max(x2 - x1, 1e-6)
    height = max(y2 - y1, 1e-6)
    cx = x1 + width / 2.0
    cy = y1 + height / 2.0
    aspect = width / height
    return np.array([cx, cy, aspect, height], dtype=np.float64)


def _measurement_to_tlbr(mean: np.ndarray) -> np.ndarray:
    cx = float(mean[0])
    cy = float(mean[1])
    aspect = max(float(mean[2]), 1e-6)
    height = max(float(mean[3]), 1e-6)
    width = aspect * height
    x1 = cx - width / 2.0
    y1 = cy - height / 2.0
    x2 = cx + width / 2.0
    y2 = cy + height / 2.0
    return np.array([x1, y1, x2, y2], dtype=np.float64)


def _iou_matrix(tracks: np.ndarray, detections: np.ndarray) -> np.ndarray:
    if tracks.shape[0] == 0 or detections.shape[0] == 0:
        return np.zeros((tracks.shape[0], detections.shape[0]), dtype=np.float64)
    t_x1 = tracks[:, 0][:, None]
    t_y1 = tracks[:, 1][:, None]
    t_x2 = tracks[:, 2][:, None]
    t_y2 = tracks[:, 3][:, None]
    d_x1 = detections[:, 0][None, :]
    d_y1 = detections[:, 1][None, :]
    d_x2 = detections[:, 2][None, :]
    d_y2 = detections[:, 3][None, :]
    inter_x1 = np.maximum(t_x1, d_x1)
    inter_y1 = np.maximum(t_y1, d_y1)
    inter_x2 = np.minimum(t_x2, d_x2)
    inter_y2 = np.minimum(t_y2, d_y2)
    inter_w = np.maximum(inter_x2 - inter_x1, 0.0)
    inter_h = np.maximum(inter_y2 - inter_y1, 0.0)
    inter = inter_w * inter_h
    t_area = np.maximum(t_x2 - t_x1, 0.0) * np.maximum(t_y2 - t_y1, 0.0)
    d_area = np.maximum(d_x2 - d_x1, 0.0) * np.maximum(d_y2 - d_y1, 0.0)
    union = t_area + d_area - inter
    iou = np.zeros_like(inter)
    valid = union > 1e-9
    iou[valid] = inter[valid] / union[valid]
    return iou


def _assign(
    cost: np.ndarray, cost_limit: float
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    n_rows = int(cost.shape[0])
    n_cols = int(cost.shape[1])
    if n_rows == 0:
        return [], [], list(range(n_cols))
    if n_cols == 0:
        return [], list(range(n_rows)), []
    if _lap is not None:
        _, row_assign, _ = _lap.lapjv(cost, extend_cost=True, cost_limit=cost_limit)
        matches: list[tuple[int, int]] = []
        unmatched_rows: list[int] = []
        matched_cols: set[int] = set()
        for row in range(n_rows):
            col = int(row_assign[row])
            if col < 0 or col >= n_cols or float(cost[row, col]) > cost_limit:
                unmatched_rows.append(row)
            else:
                matches.append((row, col))
                matched_cols.add(col)
        unmatched_cols = [c for c in range(n_cols) if c not in matched_cols]
        return matches, unmatched_rows, unmatched_cols
    order = sorted(
        ((float(cost[r, c]), r, c) for r in range(n_rows) for c in range(n_cols)),
        key=lambda item: item[0],
    )
    used_rows: set[int] = set()
    used_cols: set[int] = set()
    greedy_matches: list[tuple[int, int]] = []
    for value, row, col in order:
        if value > cost_limit:
            break
        if row in used_rows or col in used_cols:
            continue
        used_rows.add(row)
        used_cols.add(col)
        greedy_matches.append((row, col))
    greedy_unmatched_rows = [r for r in range(n_rows) if r not in used_rows]
    greedy_unmatched_cols = [c for c in range(n_cols) if c not in used_cols]
    return greedy_matches, greedy_unmatched_rows, greedy_unmatched_cols


class _STrack:
    def __init__(
        self,
        bbox: np.ndarray,
        score: float,
        class_id: int,
        track_id: int,
        frame_id: int,
        kalman: _KalmanFilter,
    ) -> None:
        self.tlbr = np.array(bbox, dtype=np.float64)
        self.score = float(score)
        self.class_id = int(class_id)
        self.track_id = int(track_id)
        self.start_frame = int(frame_id)
        self.hits = 1
        self.age = 1
        self.time_since_update = 0
        self.active = True
        self.mean, self.covariance = kalman.initiate(_tlbr_to_measurement(self.tlbr))

    def predict(self, kalman: _KalmanFilter) -> None:
        self.mean, self.covariance = kalman.predict(self.mean, self.covariance)
        self.age += 1
        self.time_since_update += 1
        self.tlbr = _measurement_to_tlbr(self.mean)

    def correct(
        self, bbox: np.ndarray, score: float, class_id: int, kalman: _KalmanFilter
    ) -> None:
        measurement = _tlbr_to_measurement(np.array(bbox, dtype=np.float64))
        self.mean, self.covariance = kalman.update(
            self.mean, self.covariance, measurement
        )
        self.tlbr = np.array(bbox, dtype=np.float64)
        self.score = float(score)
        self.class_id = int(class_id)
        self.hits += 1
        self.time_since_update = 0
        self.active = True


def _parse_detections(
    detections: Sequence[Detection] | Sequence[dict],
) -> list[tuple[np.ndarray, float, int]]:
    parsed: list[tuple[np.ndarray, float, int]] = []
    for item in detections:
        bbox = None
        score = None
        class_id = 0
        if isinstance(item, Detection):
            bbox = item.bbox
            score = item.confidence
            class_id = item.class_id
        elif isinstance(item, dict):
            bbox = item.get("bbox")
            score = item.get("confidence")
            class_id = item.get("class_id", 0)
        if bbox is None or score is None:
            continue
        try:
            box = np.array(
                [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])],
                dtype=np.float64,
            )
            value = float(score)
            if float(class_id) < 0:
                continue
            label = int(class_id)
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if not bool(np.all(np.isfinite(box))) or not np.isfinite(value):
            continue
        if not (box[2] > box[0] and box[3] > box[1]):
            continue
        if value < 0.0:
            continue
        parsed.append((box, min(value, 1.0), label))
    parsed.sort(key=lambda entry: entry[1], reverse=True)
    return parsed


class ByteTracker:
    def __init__(
        self,
        *,
        track_thresh: float = 0.5,
        low_thresh: float = 0.1,
        match_thresh: float = 0.8,
        max_time_lost: int = 30,
        min_hits: int = 1,
        frame_rate: float = 30.0,
    ) -> None:
        if not 0.0 <= low_thresh < track_thresh <= 1.0:
            raise ValueError("require 0 <= low_thresh < track_thresh <= 1.")
        if not 0.0 < match_thresh < 1.0:
            raise ValueError("match_thresh must be between 0 and 1.")
        if max_time_lost < 1:
            raise ValueError("max_time_lost must be at least 1.")
        if min_hits < 1:
            raise ValueError("min_hits must be at least 1.")
        if frame_rate <= 0:
            raise ValueError("frame_rate must be positive.")
        self.track_thresh = float(track_thresh)
        self.low_thresh = float(low_thresh)
        self.match_thresh = float(match_thresh)
        self.max_time_lost = int(max_time_lost)
        self.min_hits = int(min_hits)
        self.frame_rate = float(frame_rate)
        self._kalman = _KalmanFilter()
        self._frame_id = 0
        self._next_id = 1
        self._tracked: list[_STrack] = []
        self._lost: list[_STrack] = []
        self._removed: list[_STrack] = []   

    def _pool_boxes(self, pool: list[_STrack]) -> np.ndarray:
        if not pool:
            return np.zeros((0, 4), dtype=np.float64)
        return np.stack([track.tlbr for track in pool]).astype(np.float64)


    def _match(
        self,
        pool: list[_STrack],
        dets: list[tuple[np.ndarray, float, int]],
        iou_thresh: float,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        if not pool or not dets:
            return [], list(range(len(pool))), list(range(len(dets)))

        boxes = self._pool_boxes(pool)
        det_boxes = np.stack([entry[0] for entry in dets]).astype(np.float64)
        iou = _iou_matrix(boxes, det_boxes)
        cost = 1.0 - iou
        cost_limit = 1.0 - float(iou_thresh)

        for track_index, track in enumerate(pool):
            tx1, ty1, tx2, ty2 = track.tlbr
            tcx = (tx1 + tx2) / 2.0
            tcy = (ty1 + ty2) / 2.0
            th = max(ty2 - ty1, 1.0)

            for det_index, detection in enumerate(dets):
                if track.class_id != detection[2]:
                    cost[track_index, det_index] = 1e6
                    continue

                if iou[track_index, det_index] >= iou_thresh:
                    continue

                dx1, dy1, dx2, dy2 = detection[0]
                dcx = (dx1 + dx2) / 2.0
                dcy = (dy1 + dy2) / 2.0
                dh = max(dy2 - dy1, 1.0)

                distance = float(np.hypot(dcx - tcx, dcy - tcy))
                max_distance = 1.5 * max(th, dh)

                if distance <= max_distance:
                    normalized_distance = distance / max_distance
                    cost[track_index, det_index] = (
                        0.5 + 0.49 * normalized_distance
                    )
                else:
                    cost[track_index, det_index] = 1e6

        return _assign(cost, max(cost_limit, 0.99))



    def update(
        self, detections: Sequence[Detection] | Sequence[dict], *, camera_id: str
    ) -> FrameResult:
        if not isinstance(camera_id, str) or not camera_id:
            raise ValueError("camera_id must be a nonempty string.")
        self._frame_id += 1
        parsed = _parse_detections(detections)
        high = [entry for entry in parsed if entry[1] >= self.track_thresh]
        low = [
            entry for entry in parsed if self.low_thresh <= entry[1] < self.track_thresh
        ]

        for track in self._tracked + self._lost:
            track.predict(self._kalman)

        active = [track for track in self._tracked if track.active]
        matches, unmatched_tracks, unmatched_high = self._match(
            active, high, self.match_thresh
        )

        for track_idx, det_idx in matches:
            box, score, label = high[det_idx]
            active[track_idx].correct(box, score, label, self._kalman)

        remaining_tracks = [active[i] for i in unmatched_tracks]
        if remaining_tracks and low:
            second_matches, second_unmatched, _ = self._match(
                remaining_tracks, low, 0.5
            )
            for track_idx, det_idx in second_matches:
                box, score, label = low[det_idx]
                remaining_tracks[track_idx].correct(box, score, label, self._kalman)
            remaining_tracks = [remaining_tracks[i] for i in second_unmatched]

        for track in remaining_tracks:
            track.active = False
            if all(lost.track_id != track.track_id for lost in self._lost):
                self._lost.append(track)

        self._tracked = [track for track in self._tracked if track.active]

        
        unmatched_high_detections = [high[i] for i in unmatched_high]

        survivors = []
        for track in self._lost:
            if track.time_since_update <= self.max_time_lost:
                survivors.append(track)
            else:
                self._removed.append(track)
        self._lost = survivors

        lost_matches, _, unmatched_lost_detections = self._match(
            self._lost, unmatched_high_detections, self.match_thresh
        )


        recovered_ids = set()
        for track_idx, det_idx in lost_matches:
            track = self._lost[track_idx]
            box, score, label = unmatched_high_detections[det_idx]
            track.correct(box, score, label, self._kalman)
            self._tracked.append(track)
            recovered_ids.add(track.track_id)

        self._lost = [
            track for track in self._lost if track.track_id not in recovered_ids
        ]

        for det_idx in unmatched_lost_detections:
            box, score, label = unmatched_high_detections[det_idx]
            track = _STrack(
                box, score, label, self._next_id, self._frame_id, self._kalman
            )
            self._next_id += 1
            self._tracked.append(track)


        confirmed = [track for track in self._tracked if track.hits >= self.min_hits]
        tracks = [
            Track(
                track_id=track.track_id,
                class_id=track.class_id,
                confidence=track.score,
                bbox=(
                    float(track.tlbr[0]),
                    float(track.tlbr[1]),
                    float(track.tlbr[2]),
                    float(track.tlbr[3]),
                ),
                camera_id=camera_id,
            )
            for track in sorted(confirmed, key=lambda item: item.track_id)
        ]
        return FrameResult(
            frame_id=self._frame_id,
            timestamp=self._frame_id / self.frame_rate,
            tracks=tracks,
            camera_id=camera_id,
        )



    def reset(self) -> None:
        self._frame_id = 0
        self._next_id = 1
        self._tracked = []
        self._lost = []
        self._removed = []
