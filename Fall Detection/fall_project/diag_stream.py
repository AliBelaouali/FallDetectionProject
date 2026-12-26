"""Sensor diagnostic for Thonny: raw thermal heat map + body features.

Run this FIRST to check wiring, orientation and thresholds before main.py.
Hold the device still, stand in front of it, sit, bend and lie down while
watching the numbers in the Thonny REPL.
"""

from time import sleep_ms, ticks_ms
from machine import Pin

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642, TO_DATA

print("MLX90642 diagnostic - Ctrl+C to stop")
i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found. Check 3.3V, GND, SDA and SCL. Stopping.")
    import sys
    sys.exit()
sensor = MLX90642(i2c, config.MLX_ADDR)
print("device id:", [hex(v) for v in sensor.device_id])
print("firmware:", sensor.firmware_version())
print("step mode:", sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE))
print("flags ready,busy:", sensor.flags())
print("Tsensor: %.2f C" % sensor.sensor_temperature_c())
print("To[0:4]:", [hex(v) for v in sensor._read_words(TO_DATA, 4)])
print("Calibrating background - keep area empty")
bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
print("Area empty? press Ctrl+C and rerun if a person was present.")
print("Now move: stand / sit / bend / lie. Columns show x,y,height,aspect,area.")

prev = None
n = 0
while True:
    try:
        raw = sensor.capture()
        f = tf.extract(raw, bg, config, prev)
        if n % 4 == 0:
            print(tf.ascii_frame(raw, bg))
            print("x=%.2f y=%.2f h=%.2f w=%.2f asp=%.2f area=%d act=%.2f peak=%.1fC" % (
                f['x'], f['y'], f['height'], f['width'], f['aspect'],
                f['area'], f['activity'], f['peak_delta']))
        prev = raw
        n += 1
        sleep_ms(20)
    except KeyboardInterrupt:
        print("diagnostic stopped")
        break
    except Exception as e:
        print("error:", e)
        sleep_ms(500)
