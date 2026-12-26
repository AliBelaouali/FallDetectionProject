"""Model-based detector: classification replaces the posture if/else rules.

A RandomForest exported in model.py classifies a 32-frame thermal window into
STANDING / SITTING / BENDING / LYING / FALLING / FALLEN. The small logic here
only handles alert timing and the cancel button, not movement classification.
"""
from time import ticks_ms, ticks_diff

import config
import model
import model_features as mf


class ModelDetector:
    def __init__(self, cfg):
        self.cfg = cfg
        self.bg = mf.make_background()
        self.window = []
        self.prev_grid = None
        self.prev_centroid = None
        self.history = []
        self.predictions = []
        self.last_label = "EMPTY"
        self.state = "EMPTY"
        self.posture = "EMPTY"
        self.reason = "init"
        self.alert_active = False
        self.alert_started = 0
        self.alert_sent = False
        self.pending = False
        self.fall_votes = 0
        self.last_f = None

    def calibrate(self, sensor, frames=None):
        if frames is None:
            frames = self.cfg.CALIBRATION_FRAMES
        self.bg = mf.calibrate(sensor, frames)
        return self.bg

    def _emit(self, state, reason, alert_started=False,
              alert_cancelled=False, notify=None, dy=0.0):
        return {
            "state": state,
            "posture": self.posture,
            "reason": reason,
            "fall_started": alert_started,
            "alert_started": alert_started,
            "alert_cancelled": alert_cancelled,
            "alert_active": self.alert_active,
            "notify": notify,
            "dy": dy,
            "features": self.last_f,
        }

    def update(self, raw, cancel_pressed=False):
        now = ticks_ms()
        grid = mf.grid_from_raw(raw)
        temporal_prev = self.history[-1] if len(self.history) >= 5 else None
        f = mf.frame_features(
            grid, self.bg, self.prev_grid, self.prev_centroid, temporal_prev)
        self.last_f = f

        self.history.append(grid)
        if len(self.history) > 5:
            self.history.pop(0)
        if f["hot_area"] < 4:
            mf.update_background(self.bg, grid, 0.01)

        row = {}
        for key, value in f.items():
            if key != "grid" and key != "centroid":
                row[key] = value
        self.window.append(row)
        if len(self.window) > model.WINDOW:
            self.window.pop(0)

        label = self.last_label
        if len(self.window) == model.WINDOW:
            vector = mf.window_vector(self.window)
            votes = model.predict_votes(vector)
            total = 0
            for vote in votes:
                total += vote
            best = 0
            for i in range(1, len(votes)):
                if votes[i] > votes[best]:
                    best = i
            candidate = model.CLASSES[best]
            confidence = votes[best] / total if total else 0.0
            if confidence >= 0.58 or candidate == "EMPTY":
                label = candidate
            self.predictions.append(label)
            if len(self.predictions) > 2:
                self.predictions.pop(0)

        # frame_features.hot_area uses its own stricter training threshold
        # (background delta and ambient offset). Do not apply the heuristic
        # detector's unrelated MIN_BLOB_PIXELS threshold here: it suppresses
        # valid model predictions for sitting and fall frames.
        if f["hot_area"] < 4:
            label = "EMPTY"
        self.last_label = label
        self.posture = label
        self.pending = label in ("FALLING", "FALLEN") and not self.alert_active

        fall_label = label in ("FALLING", "FALLEN")
        self.fall_votes = self.fall_votes + 1 if fall_label else 0

        notify = None
        started = False
        cancelled = False

        if cancel_pressed and self.alert_active:
            self.alert_active = False
            self.alert_sent = False
            self.fall_votes = 0
            self.state = "STANDING"
            self.posture = "STANDING"
            cancelled = True
            reason = "cancelled by button"
            notify = "false alarm cancelled by resident"
        elif not self.alert_active and self.fall_votes >= 2:
            self.alert_active = True
            self.alert_started = now
            self.alert_sent = False
            self.state = "FALLING"
            started = True
            reason = "model fall classification"
        elif self.alert_active:
            self.state = "FALLING"
            reason = "model fall classification"
            if label in ("STANDING", "BENDING") and ticks_diff(
                    now, self.alert_started) >= int(self.cfg.RECOVERY_S * 1000):
                self.alert_active = False
                self.alert_sent = False
                self.fall_votes = 0
                self.state = "STANDING_UP"
                self.posture = "STANDING_UP"
                cancelled = True
                notify = "resident stood up - no fall confirmed"
                reason = "recovery after alert"
            elif not self.alert_sent and ticks_diff(
                    now, self.alert_started) >= int(
                    self.cfg.CANCEL_WINDOW_S * 1000):
                self.alert_sent = True
                self.state = "FALLEN"
                notify = "possible fall detected - please check"
                reason = "confirmation window expired"
        else:
            self.state = label
            reason = "model classification"

        self.prev_grid = grid
        self.prev_centroid = f["centroid"]
        return self._emit(
            self.state, reason, alert_started=started,
            alert_cancelled=cancelled, notify=notify,
            dy=f["centroid_dy"])
