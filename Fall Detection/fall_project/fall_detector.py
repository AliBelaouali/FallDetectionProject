"""Tiny posture state machine for thermal fall detection.

It only uses numeric features from thermal_features.py. There is no camera,
no face/identity processing, and no medical claim: it is a prototype heuristic.
"""

from time import ticks_ms, ticks_diff

EMPTY = "EMPTY"
STANDING = "STANDING"
SITTING = "SITTING"
BENDING = "BENDING"
LYING = "LYING"
FALLING = "FALLING"
FALLEN = "FALLEN"
STANDING_UP = "STANDING_UP"


class FallDetector:
    def __init__(self, cfg):
        self.cfg = cfg
        now = ticks_ms()
        self.state = EMPTY
        self.posture = EMPTY
        self.posture_since = now
        self.state_since = now
        self.last_y = 0.5
        self.last_x = 0.5
        self.last_t = now
        self.last_posture = EMPTY
        self.pending = False
        self.pending_t = now
        self.lying_since = now
        self.upright_since = now
        self.alert_active = False
        self.alert_started = 0
        self.alert_sent = False
        self.standup_until = 0
        self.lying_exit_t = 0
        self.last_reason = "init"

    def _emit(self, state, reason, **extra):
        out = {
            'state': state,
            'posture': self.posture,
            'reason': reason,
            'fall_started': False,
            'alert_started': False,
            'alert_cancelled': False,
            'alert_active': self.alert_active,
            'notify': None,
        }
        out.update(extra)
        return out

    def _set_state(self, state, now, reason):
        if state != self.state:
            self.state = state
            self.state_since = now
        self.last_reason = reason

    def update(self, f, cancel_pressed=False):
        now = ticks_ms()
        dt = max(ticks_diff(now, self.last_t), 1)
        y = f['y']
        x = f['x']
        dy = y - self.last_y
        ady = abs(dy)
        dx = x - self.last_x
        motion = (dx * dx + dy * dy) ** 0.5
        area_ok = f['area'] >= self.cfg.MIN_BLOB_PIXELS

        recent_lying = bool(self.lying_exit_t and
                            ticks_diff(now, self.lying_exit_t) <= 2500)

        # ---- classify the current thermal silhouette ----
        if not area_ok:
            posture = EMPTY
        else:
            h = f['height']
            a = f['aspect']
            upright = (h >= self.cfg.UPRIGHT_MIN_HEIGHT and
                       a >= self.cfg.UPRIGHT_MIN_ASPECT and y <= 0.72)
            lying = (h <= self.cfg.LYING_MAX_HEIGHT and
                     a <= self.cfg.LYING_MAX_ASPECT and
                     y >= self.cfg.LYING_MIN_CY)
            if lying:
                posture = LYING
            elif upright:
                if f['activity'] < 0.22:
                    posture = STANDING
                elif recent_lying:
                    posture = STANDING_UP
                else:
                    posture = BENDING
            elif h < self.cfg.UPRIGHT_MIN_HEIGHT and ady > 0.015:
                posture = BENDING
            elif y > 0.50:
                posture = SITTING
            else:
                posture = STANDING

        if posture != self.posture:
            if self.posture == LYING and posture != LYING:
                self.lying_exit_t = now
            self.posture = posture
            self.posture_since = now

        out = self._emit(self.state, "track")

        # ---- sudden downward collapse from an upright/bending posture ----
        coming_from_upright = self.last_posture in (
            STANDING, SITTING, BENDING, STANDING_UP)
        sudden_drop = (dy > self.cfg.CY_DROP_ALERT or
                       (ady > self.cfg.MOTION_ALERT and dy > 0.02))
        if (not self.pending and not self.alert_active and
                coming_from_upright and posture == LYING and
                (sudden_drop or f['activity'] > 0.8)):
            self.pending = True
            self.pending_t = now
            self.lying_since = now
            out['reason'] = "sudden collapse"

        if self.pending:
            # lying_since is the time of the FIRST low-posture frame, so the
            # confirmation timer measures how long the person stayed down.
            stable_lying = (posture == LYING and
                            ticks_diff(now, self.lying_since) >= int(
                                self.cfg.FALL_CONFIRM_S * 1000))
            lost_lying = posture != LYING and ticks_diff(
                now, self.lying_since) > 450
            if lost_lying:
                self.pending = False
                out['reason'] = "collapse rejected (posture recovered)"
            elif stable_lying:
                self.pending = False
                self.alert_active = True
                self.alert_sent = False
                self.alert_started = now
                self._set_state(FALLING, now, "fall confirmed")
                out = self._emit(FALLING, "sustained low posture",
                                 fall_started=True, alert_started=True)

        # ---- confirmation window / cancellation ----
        if self.alert_active:
            if cancel_pressed:
                self.alert_active = False
                self.alert_sent = False
                self._set_state(STANDING, now, "cancelled by user")
                out = self._emit(STANDING, "cancel button",
                                 alert_cancelled=True,
                                 notify="false alarm cancelled by resident")
            elif posture in (STANDING, STANDING_UP, SITTING, BENDING):
                # Recovery: person is no longer lying down.
                if self.upright_since == 0:
                    self.upright_since = now
                if ticks_diff(now, self.upright_since) >= int(
                        self.cfg.RECOVERY_S * 1000):
                    self.alert_active = False
                    self.standup_until = now + 1000
                    self._set_state(STANDING_UP, now, "stood up without cancel")
                    out = self._emit(STANDING_UP, "recovery detected",
                                     alert_cancelled=True,
                                     notify="resident stood up - no fall confirmed")
            else:
                self.upright_since = 0
                if not self.alert_sent and ticks_diff(
                        now, self.alert_started) >= int(
                        self.cfg.CANCEL_WINDOW_S * 1000):
                    self.alert_sent = True
                    self._set_state(FALLEN, now, "confirmation window expired")
                    out = self._emit(FALLEN, "alert sent",
                                     notify="possible fall detected - please check")
        else:
            self.upright_since = 0

        # ---- normal posture states (debounced) ----
        if not self.alert_active and not self.pending:
            stable = ticks_diff(now, self.posture_since) >= int(
                self.cfg.STATE_HOLD_S * 1000)
            if stable:
                if posture == EMPTY:
                    self._set_state(EMPTY, now, "no person in view")
                elif posture == LYING:
                    self._set_state(LYING, now, "lying down (stable)")
                elif posture == STANDING:
                    self._set_state(STANDING, now, "standing (stable)")
                elif posture == SITTING:
                    self._set_state(SITTING, now, "sitting (stable)")
                elif posture == BENDING:
                    self._set_state(BENDING, now, "bending (stable)")

        # Recovering from lying to upright is always reported as standing up.
        # Use a short memory of the low posture because the transition itself
        # passes through BENDING frames.
        if (self.lying_exit_t and
                ticks_diff(now, self.lying_exit_t) <= 2500 and
                posture in (STANDING, STANDING_UP) and not self.alert_active
                and not self.pending):
            self.lying_exit_t = 0
            self.standup_until = now + 1000
            if self.state != STANDING_UP:
                self._set_state(STANDING_UP, now, "stood up")
                out = self._emit(STANDING_UP, "low to upright transition")

        if (self.standup_until and
                ticks_diff(now, self.standup_until) >= 0 and
                self.state == STANDING_UP):
            self._set_state(STANDING, now, "standing after recovery")

        self.last_posture = posture
        self.last_y = y
        self.last_x = x
        self.last_t = now
        out['dy'] = dy
        out['motion'] = motion
        out['dt'] = dt
        return out
