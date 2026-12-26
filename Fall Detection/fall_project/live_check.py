"""Live check: 45 s feature stream after background calibration."""

from time import sleep_ms, ticks_ms, ticks_diff

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642

print("live_check: keep area EMPTY for ~2s, then move in front of the sensor")

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
print("calibrated - GO (45 s)")

prev = None
t0 = ticks_ms()
best_area = 0
best_peak = 0.0
while ticks_diff(ticks_ms(), t0) < 45000:
    try:
        raw = sensor.capture()
        f = tf.extract(raw, bg, config, prev)
        prev = raw
        if f['area'] > best_area:
            best_area = f['area']
        if f['peak_delta'] > best_peak:
            best_peak = f['peak_delta']
        print("t=%4.1f area=%3d x=%.2f y=%.2f h=%.2f asp=%.2f act=%.2f peak=%.1f"
              % (ticks_diff(ticks_ms(), t0) / 1000.0, f['area'], f['x'], f['y'],
                 f['height'], f['aspect'], f['activity'], f['peak_delta']))
        sleep_ms(200)
    except Exception as e:
        print("error:", e)
        sleep_ms(300)

print("done: best_area=%d best_peak=%.1fC" % (best_area, best_peak))
