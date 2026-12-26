"""Stream raw thermal frames over USB for the PC live viewer.

Line protocol (one line per frame, ASCII):
    F,<frame_no>,<768 raw values separated by commas>

Raw value unit = 0.02 C (value / 50.0 = degrees C).
Run this on the device while pc_thermal_view.py runs on the PC.
Thonny must be closed (the PC viewer needs the COM port).
"""

from time import sleep_ms

import config
from i2c_bus import make_i2c
from mlx90642 import MLX90642

print("STREAM_READY")

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)

n = 0
while True:
    try:
        raw = sensor.capture()
        if n % 2 == 0:  # ~4 frames/s is smooth enough and keeps USB light
            print("F,%d,%s" % (n, ",".join("%d" % v for v in raw)))
        n += 1
        sleep_ms(20)
    except Exception:
        sleep_ms(300)
