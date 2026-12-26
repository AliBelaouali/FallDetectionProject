"""Mount positioning helper for AtomS3R + MLX90642.

Run this BEFORE diag_stream.py / main.py / record_real.py.
It tells you where to fix the sensor so the standing person and the mattress
are both inside the 32x24 thermal field of view. No images are stored.
"""
from time import sleep_ms
import sys

import config
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642


def wait_enter(message):
    input(message + " [Enter] ")


def measure(sensor, bg, frames=12):
    """Average the body features and keep the last raw frame for the map."""
    sx = sy = sh = sw = sa = sarea = speak = 0.0
    prev = None
    last = None
    for _ in range(frames):
        raw = sensor.capture()
        f = tf.extract(raw, bg, config, prev)
        sx += f['x']; sy += f['y']; sh += f['height']; sw += f['width']
        sa += f['aspect']; sarea += f['area']; speak += f['peak_delta']
        prev = raw
        last = raw
        sleep_ms(20)
    n = float(frames)
    return {
        'x': sx / n, 'y': sy / n, 'height': sh / n, 'width': sw / n,
        'aspect': sa / n, 'area': sarea / n, 'peak_delta': speak / n,
        'raw': last,
    }


def standing_advice(f):
    tips = []
    if f['area'] < config.MIN_BLOB_PIXELS:
        return ["NO WARM PERSON FOUND: stand in view, or lower HOT_DELTA_C"]
    if f['x'] < 0.28:
        tips.append("Person on LEFT -> move sensor RIGHT")
    elif f['x'] > 0.72:
        tips.append("Person on RIGHT -> move sensor LEFT")
    if f['y'] < 0.28:
        tips.append("Person near TOP -> tilt sensor UP")
    elif f['y'] > 0.75:
        tips.append("Person near BOTTOM -> tilt sensor DOWN")
    if f['height'] < 0.40:
        tips.append("Blob too SMALL -> move sensor CLOSER or lower height")
    if f['height'] > 0.92:
        tips.append("Blob CLIPPED -> move sensor FARTHER or tilt DOWN")
    if f['aspect'] < 1.05:
        tips.append("Looks LYING while standing -> check FLIP_X / FLIP_Y")
    if not tips:
        tips.append("MOUNT OK: person centered and upright")
    return tips


def mat_advice(f):
    tips = []
    if f['area'] < config.MIN_BLOB_PIXELS:
        return ["MAT NOT SEEN: put warm bottle on mat or lower ABS_HOT_C"]
    if f['y'] < 0.55:
        tips.append("Mat too HIGH in image -> tilt sensor DOWN")
    elif f['y'] > 0.93:
        tips.append("Mat too LOW / clipped -> tilt sensor UP or lower height")
    else:
        tips.append("MAT VISIBLE in lower field - good for fall test")
    return tips


print("=" * 60)
print("MOUNT CHECK - AtomS3R + MLX90642 32x24")
print("Height target: 1.6-1.8 m | distance: 1.8-2.5 m | tilt: 10-15 deg down")
print("=" * 60)

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 at 0x%02X. Check 3V3/GND/SDA/SCL." % config.MLX_ADDR)
    sys.exit()

sensor = MLX90642(i2c, config.MLX_ADDR)
sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
print("id=%s fw=%s Tsensor=%.2fC refresh=%dms" % (
    [hex(v) for v in sensor.device_id], sensor.firmware_version(),
    sensor.sensor_temperature_c(), sensor.refresh_ms))

wait_enter("1) Keep the area EMPTY, then press Enter to calibrate")
bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
print("Background ready.")

wait_enter("2) Stand at the exact test spot, then press Enter")
standing = measure(sensor, bg, 16)
print(tf.ascii_frame(standing['raw'], bg))
print("STANDING x=%.2f y=%.2f h=%.2f w=%.2f asp=%.2f area=%.0f peak=%.1fC" % (
    standing['x'], standing['y'], standing['height'], standing['width'],
    standing['aspect'], standing['area'], standing['peak_delta']))
for tip in standing_advice(standing):
    print("  ->", tip)

wait_enter("3) Put a warm bottle on the mattress spot, then press Enter")
mat = measure(sensor, bg, 8)
print(tf.ascii_frame(mat['raw'], bg))
print("MAT      x=%.2f y=%.2f h=%.2f w=%.2f area=%.0f" % (
    mat['x'], mat['y'], mat['height'], mat['width'], mat['area']))
for tip in mat_advice(mat):
    print("  ->", tip)

print("-" * 60)
print("If mirrored/upside down: edit FLIP_X / FLIP_Y in config.py and rerun.")
print("Then run diag_stream.py, then main.py, then record_real.py.")
print("Mount check done.")
