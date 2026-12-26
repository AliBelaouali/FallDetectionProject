"""Record REAL MLX90642 frames in the same 768-value CSV schema as mlx90642_dataset.
Run from Thonny. Answer the prompts. Ctrl+C stops cleanly and closes the file.
"""
from time import ticks_ms, ticks_diff, sleep_ms
import sys

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642

FALL_LABELS = ("falling", "falled")
ALLOWED_LABELS = ("falling", "falled", "walking", "sitting",
                  "sitdown", "lying", "sleeping", "empty")

def ask(prompt, default=""):
    suffix = " [" + default + "]" if default else ""
    value = input(prompt + suffix + ": ").strip()
    return value if value else default


def free_bytes():
    """Return (free bytes, filesystem total bytes), or (None, None) if unsupported."""
    try:
        import os
        stats = os.statvfs("/")
        block_size = stats[0]
        free = block_size * stats[3]
        total = block_size * stats[2]
        # Some MicroPython ports expose statvfs but return all zeroes. Treat
        # that as unsupported, not as a full filesystem.
        if free <= 0 or total <= 0:
            return None, None
        return free, total
    except Exception as e:
        print("filesystem space check unavailable:", repr(e))
        return None, None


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

# CSV rows contain 768 temperatures plus metadata and typically use about
# 4.5 KB. Check storage before opening so we don't create a header-only file.
free, total = free_bytes()
estimated_bytes = n_max * 4600 + 6000
if free is not None:
    print("device filesystem /: %.1f KB free of %.1f KB; estimated recording: %.1f KB" %
          (free / 1024.0, total / 1024.0, estimated_bytes / 1024.0))
    if free < estimated_bytes + 16384:
        print("ERROR: device filesystem has insufficient free space.")
        print("In Thonny's MicroPython device Files pane (right side), copy old CSVs to the PC, then delete the device copies.")
        sys.exit()
else:
    print("device free space: unavailable from this firmware; testing write access")

# Test create/write/flush/delete before spending time capturing frames. This
# is the reliable check on ports whose statvfs implementation returns zeroes.
probe_name = ".record_write_test.tmp"
probe = None
try:
    probe = open(probe_name, "w")
    probe.write("storage check\n")
    probe.flush()
    probe.close()
    import os
    os.remove(probe_name)
except Exception as e:
    if probe is not None:
        try:
            probe.close()
        except Exception:
            pass
    print("ERROR: device filesystem is not writable or is full:", repr(e))
    print("Use Thonny's MicroPython device Files pane to copy off and delete old CSV files, then retry.")
    sys.exit()

recording_id = "%s_%s_%d" % (session, label, ticks_ms())
filename = "%s.csv" % recording_id
header = ["recording_id", "sequence_id", "session_id", "source_file",
          "scene", "lighting", "heat_source", "frame_index", "timestamp_s",
          "activity_label", "binary_label", "origin", "source_frame_index"]
header += ["p%03d" % i for i in range(768)]

out = open(filename, "w")
out.write(",".join(header) + "\n")
out.flush()

# Quick background for live position feedback (does not affect saved CSV).
print("Calibrating for live view - keep area EMPTY for 2 seconds...")
bg = None
try:
    bg = tf.calibrate(sensor, 8)
    print("GO - recording starts now")
except Exception as e:
    print("live view calibration skipped:", e)
    print("GO - recording starts now (no live position)")

start = ticks_ms()
written = 0

print("Recording to device file", filename, "- press Ctrl+C to stop early")
i = 0
consecutive_errors = 0
prev = None
while i < n_max:
    try:
        words = None
        for attempt in range(5):
            try:
                words = sensor.capture()
                break
            except Exception as e:
                if attempt == 4:
                    print("frame %d failed after 5 tries: %r" % (i, e))
                elif attempt == 2:
                    try:
                        print("sensor recovery: reset and restart")
                        sensor.wake()
                        sensor.reset()
                        if not sensor.init():
                            raise OSError("sensor did not become ready")
                    except Exception as rec:
                        print("sensor recovery failed:", rec)
                else:
                    sleep_ms(100)
        if words is None:
            consecutive_errors += 1
            if consecutive_errors >= 10:
                print("Stopping after 10 consecutive sensor failures; saved rows are preserved")
                break
            sleep_ms(250)
            continue
        consecutive_errors = 0
        values = [w / 50.0 for w in words]
        rows = [recording_id, recording_id, session, "REAL_MLX90642",
                scene, lighting, heat_source, str(i),
                "%.3f" % (ticks_diff(ticks_ms(), start) / 1000.0),
                label, "FALL" if label in FALL_LABELS else "NORMAL",
                "REAL_MLX90642", str(i)]
        rows += ["%.2f" % v for v in values]
        try:
            out.write(",".join(rows) + "\n")
        except OSError as e:
            # ESP32 MicroPython commonly reports errno 28 when flash is full.
            print("CSV write failed at frame %d: %r" % (i, e))
            print("Device storage may be full. Stop and copy/delete old device CSVs in Thonny Files.")
            break
        written += 1
        i += 1
        if written % 8 == 0:
            out.flush()
        if i % 4 == 0:
            if bg is not None:
                try:
                    f = tf.extract(words, bg, config, prev)
                    prev = words
                    pos = "LEFT" if f['x'] < 0.33 else ("RIGHT" if f['x'] > 0.66 else "CENTER")
                    vpos = "TOP" if f['y'] < 0.33 else ("BOTTOM" if f['y'] > 0.66 else "MID")
                    print("frame %3d | area=%3d pos=%s/%s x=%.2f y=%.2f h=%.2f peak=%.1fC Tmax=%.1f"
                          % (i, f['area'], pos, vpos, f['x'], f['y'], f['height'], f['peak_delta'], max(values)))
                except Exception as e:
                    print("frame %3d | live view error: %r | Tmax=%.1f" % (i, e, max(values)))
            else:
                print("frame %3d | Tmax=%.1f Tmin=%.1f" % (i, max(values), min(values)))
    except KeyboardInterrupt:
        print("stopped by user")
        break
    except Exception as e:
        if isinstance(e, OSError) and len(e.args) and e.args[0] == 28:
            print("Device storage full while writing; stopping to preserve saved rows.")
            break
        print("frame %d error (will retry): %r" % (i, e))
        consecutive_errors += 1
        if consecutive_errors >= 10:
            print("Stopping after 10 consecutive errors; saved rows are preserved")
            break
        sleep_ms(250)

out.flush()
out.close()
print("SAVED", filename, "frames", written)
print("Columns per line:", len(header), "(13 metadata + 768 pixels)")
if written == 0:
    print("WARNING: no sensor frames were saved. Check I2C wiring, power, and sensor readiness.")
elif written < n_max:
    print("PARTIAL recording; captured rows are saved and can still be used after review")
else:
    print("Recording complete")
print("Transfer the CSV manually from the device with Thonny Files; no Wi-Fi upload is attempted.")
