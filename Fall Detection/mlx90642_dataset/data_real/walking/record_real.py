"""Record REAL MLX90642 frames in the same 768-value CSV schema as mlx90642_dataset.
Run from Thonny. Answer the prompts. Ctrl+C stops cleanly and closes the file.
"""
from time import ticks_ms, ticks_diff
import sys

import config
from i2c_bus import make_i2c
from mlx90642 import MLX90642

FALL_LABELS = ("falling", "falled")
ALLOWED_LABELS = ("falling", "falled", "walking", "sitting",
                  "sitdown", "lying", "sleeping", "empty")

def ask(prompt, default=""):
    suffix = " [" + default + "]" if default else ""
    value = input(prompt + suffix + ": ").strip()
    return value if value else default

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found at 0x%02X. Check 3V3, GND, SDA, SCL." % config.MLX_ADDR)
    sys.exit()

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
print("REAL MLX90642 recorder")
print("id=%s fw=%s Tsensor=%.2fC refresh=%dms" % (
    [hex(v) for v in sensor.device_id], sensor.firmware_version(),
    sensor.sensor_temperature_c(), sensor.refresh_ms))

session = ask("session_id", "real_001")
label = ask("activity_label [falling/falled/walking/sitting/sitdown/lying/sleeping/empty]", "walking").lower()
while label not in ALLOWED_LABELS:
    print("INVALID label. Use exactly: ", ", ".join(ALLOWED_LABELS))
    label = ask("activity_label", "walking").lower()
scene = ask("scene", "lab")
lighting = ask("lighting [light/dark]", "light")
heat_source = ask("heat_source [none/heater/sun]", "none")
n_max = int(ask("number_of_frames", "160"))

recording_id = "%s_%s_%d" % (session, label, ticks_ms())
filename = "%s.csv" % recording_id
header = ["recording_id", "sequence_id", "session_id", "source_file",
          "scene", "lighting", "heat_source", "frame_index", "timestamp_s",
          "activity_label", "binary_label", "origin", "source_frame_index"]
header += ["p%03d" % i for i in range(768)]

out = open(filename, "w")
out.write(",".join(header) + "\n")
start = ticks_ms()
written = 0

print("Recording to", filename, "- press Ctrl+C to stop early")
for i in range(n_max):
    try:
        words = sensor.capture()
        values = [w / 50.0 for w in words]
        rows = [recording_id, recording_id, session, "REAL_MLX90642",
                scene, lighting, heat_source, str(i),
                "%.3f" % (ticks_diff(ticks_ms(), start) / 1000.0),
                label, "FALL" if label in FALL_LABELS else "NORMAL",
                "REAL_MLX90642", str(i)]
        rows += ["%.2f" % v for v in values]
        out.write(",".join(rows) + "\n")
        written += 1
        if i % 16 == 0:
            print("frame %d  Ts=%.2fC  Tmin=%.2f  Tmax=%.2f" % (
                i, sensor.sensor_temperature_c(), min(values), max(values)))
    except KeyboardInterrupt:
        print("stopped by user")
        break
    except Exception as e:
        print("frame error:", e)
        break

out.close()
print("SAVED", filename, "frames", written)
print("Columns per line:", len(header), "(13 metadata + 768 pixels)")
