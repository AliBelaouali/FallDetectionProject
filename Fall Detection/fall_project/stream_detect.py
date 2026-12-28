"""Stream frames + heuristic fall detection state to the PC viewer.

Line protocol:
  F,<n>,<state>,<posture>,<area>,<y>,<h>,<asp>,<alert>,<pending>,<v0>..,<v767>

Close Thonny before running pc_thermal_view.py on the PC.
"""

from time import sleep_ms
from machine import Pin

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642
from fall_detector import FallDetector, EMPTY

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)

cancel_pin = Pin(config.CANCEL_PIN, Pin.IN, Pin.PULL_UP)
was_down = False

def cancel_pressed():
    global was_down
    v = cancel_pin.value()
    down = (v == 0) if config.CANCEL_ACTIVE_LOW else (v == 1)
    pressed = down and not was_down
    was_down = down
    return pressed

detector = FallDetector(config)
bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
print("CALIBRATED_GO")

prev = None
n = 0
while True:
    try:
        raw = sensor.capture()
        f = tf.extract(raw, bg, config, prev)
        cancel = cancel_pressed()
        res = detector.update(f, cancel)
        if res['state'] == EMPTY and f['area'] < 4:
            tf.update_background(bg, raw, 0.01)
        if n % 2 == 0:
            print("F,%d,%s,%s,%d,%.2f,%.2f,%.2f,%d,%d,%s" % (
                n, res['state'], res['posture'], f['area'],
                f['y'], f['height'], f['aspect'],
                1 if res['alert_active'] else 0,
                1 if detector.pending else 0,
                ",".join("%d" % v for v in raw)))
        if res['alert_cancelled']:
            print("CANCELLED_BY_BUTTON")
        prev = raw
        n += 1
        sleep_ms(20)
    except Exception as e:
        print("ERR", e)
        sleep_ms(300)
