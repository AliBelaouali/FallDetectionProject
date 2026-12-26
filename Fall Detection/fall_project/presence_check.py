"""Presence check - no calibration, no thresholds. Is the body in view?

Prints every ~0.3 s: min / max temperature, count of pixels >= 30 C and
>= 32 C, plus a tiny ASCII map of the pixels above 30 C.
Run it, stand where the fall test will happen, and watch the numbers.
"""

from time import sleep_ms, ticks_ms, ticks_diff

import config
from i2c_bus import make_i2c
from mlx90642 import MLX90642

W, H = 32, 24

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
print("PRESENCE_CHECK 40s - stand in view now")

t0 = ticks_ms()
n = 0
while ticks_diff(ticks_ms(), t0) < 40000:
    raw = sensor.capture()
    if n % 4 == 0:
        hot30 = 0
        hot32 = 0
        tmin = raw[0]
        tmax = raw[0]
        row_chars = []
        for r in range(H):
            line = []
            for c in range(W):
                v = raw[r * W + c]
                if v < tmin:
                    tmin = v
                if v > tmax:
                    tmax = v
                tc = v / 50.0
                if tc >= 32.0:
                    hot32 += 1
                    hot30 += 1
                    line.append("#")
                elif tc >= 30.0:
                    hot30 += 1
                    line.append("+")
                else:
                    line.append(" ")
            row_chars.append("".join(line))
        print("t=%4.1f min=%.1f max=%.1f hot30=%3d hot32=%3d"
              % (ticks_diff(ticks_ms(), t0) / 1000.0, tmin / 50.0,
                 tmax / 50.0, hot30, hot32))
        print("\n".join(row_chars))
    n += 1
    sleep_ms(20)

print("END")
