"""Real thermal viewer - absolute temperature ASCII map.

Shows the TRUE thermal image (no background subtraction): you see the room,
walls, and the warm body silhouette directly. Each character = one of the
768 thermal pixels, scaled in real degrees Celsius.

Scale: 20 C = space ... 38 C = @ (2 C per step)
   ' ' 20-22    '.' 22-24    ':' 24-26    '-' 26-28    '=' 28-30
   '+' 30-32    '*' 32-34    '#' 34-36    '%' 36-38    '@' >38

Run in Thonny, stand in front of the sensor, Ctrl+C to stop.
"""

from time import sleep_ms

import config
from i2c_bus import make_i2c
from mlx90642 import MLX90642

CHARS = " .:-=+*#%@"
W, H = 32, 24


def char_for(t_c):
    v = int((t_c - 20.0) / 2.0)
    if v < 0:
        v = 0
    if v > 9:
        v = 9
    return CHARS[v]


print("heat_view: REAL temperature map, 20..38 C (Ctrl+C to stop)")
print("legend: ' '=20C  .:-=+*#%  @=>38C   (2C per step)")

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found")
    raise SystemExit

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
print("Ts=%.1fC - stand in front of the sensor" % sensor.sensor_temperature_c())

n = 0
while True:
    try:
        raw = sensor.capture()
        if n % 3 == 0:
            tmin = raw[0]
            tmax = raw[0]
            for v in raw:
                if v < tmin:
                    tmin = v
                if v > tmax:
                    tmax = v
            lines = []
            for r in range(H):
                row = []
                for c in range(W):
                    row.append(char_for(raw[r * W + c] / 50.0))
                lines.append("".join(row))
            print("frame %d | min=%.1fC max=%.1fC Ts=%.1fC"
                  % (n, tmin / 50.0, tmax / 50.0,
                     sensor.sensor_temperature_c()))
            print("\n".join(lines))
        n += 1
        sleep_ms(20)
    except KeyboardInterrupt:
        print("heat_view stopped")
        break
    except Exception as e:
        print("error:", e)
        sleep_ms(500)
