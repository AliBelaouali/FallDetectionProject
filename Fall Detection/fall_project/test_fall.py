"""Bounded fall-detection test - heuristic detector, ~110 s, compact output.

Timeline printed by the operator in the chat. Safety: perform any simulated
fall ONLY on a mattress / soft mat, never on a hard floor.
"""

from time import ticks_ms, ticks_diff, sleep_ms

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642
from fall_detector import FallDetector, EMPTY

DURATION_MS = 110000

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)

detector = FallDetector(config)
bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
print("CALIBRATED_GO (area must be empty now)")

prev = None
t0 = ticks_ms()
n = 0
while ticks_diff(ticks_ms(), t0) < DURATION_MS:
    try:
        raw = sensor.capture()
        f = tf.extract(raw, bg, config, prev)
        res = detector.update(f, False)
        if res['state'] == EMPTY and f['area'] < 4:
            tf.update_background(bg, raw, 0.01)
        if n % 4 == 0:
            print("t=%5.1f %-11s %-8s area=%3d y=%.2f h=%.2f asp=%.2f act=%.2f dy=%+.2f pend=%d alert=%d | %s"
                  % (ticks_diff(ticks_ms(), t0) / 1000.0, res['state'],
                     res['posture'], f['area'], f['y'], f['height'],
                     f['aspect'], f['activity'], res['dy'],
                     1 if detector.pending else 0,
                     1 if res['alert_active'] else 0, res['reason']))
        if res['alert_started']:
            print("*** ALERT_STARTED t=%.1f ***"
                  % (ticks_diff(ticks_ms(), t0) / 1000.0))
        if res['alert_cancelled']:
            print("*** ALERT_CANCELLED t=%.1f (%s) ***"
                  % (ticks_diff(ticks_ms(), t0) / 1000.0, res['reason']))
        prev = raw
        n += 1
        sleep_ms(15)
    except Exception as e:
        print("ERR", e)
        sleep_ms(300)

print("END t=%.1f" % (ticks_diff(ticks_ms(), t0) / 1000.0))
