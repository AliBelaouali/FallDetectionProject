"""FallGuard S3 - main application for M5Stack AtomS3R + MLX90642.

Student prototype for privacy-first fall detection. It reads 32x24 thermal
temperature values (no camera), extracts body shape/motion features, runs a
small state machine, gives a local LED/buzzer alert with a cancel button, and
sends a short Wi-Fi notification after the confirmation window.

NOT a medical device. Requires tuning for the real room and mounting height.
"""

from time import ticks_ms, ticks_diff, sleep_ms
from machine import Pin, I2C, PWM

import config
import notify
import thermal_features as tf
from i2c_bus import make_i2c
from mlx90642 import MLX90642

if config.USE_MODEL_DETECTOR:
    from model_detector import ModelDetector
    EMPTY = "EMPTY"
    FALLING = "FALLING"
    FALLEN = "FALLEN"
else:
    from fall_detector import FallDetector, EMPTY, FALLING, FALLEN

# ---------------- Wi-Fi ----------------
def wifi_connect():
    try:
        import network
        sta = network.WLAN(network.STA_IF)
        sta.active(True)
        if not sta.isconnected():
            print("wifi: connecting to", config.WIFI_SSID)
            sta.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
            start = ticks_ms()
            while not sta.isconnected():
                if ticks_diff(ticks_ms(), start) > config.WIFI_TIMEOUT_MS:
                    print("wifi: timeout - continuing offline")
                    return None
                sleep_ms(200)
        print("wifi: connected", sta.ifconfig()[0])
        return sta
    except Exception as e:
        print("wifi unavailable:", e)
        return None

# ---------------- local alert hardware ----------------
class LocalAlert:
    def __init__(self):
        self.led = Pin(config.LED_PIN, Pin.OUT)
        self.led.value(0)
        self.buz = None
        try:
            self.buz = PWM(Pin(config.BUZZER_PIN))
            self.buz.freq(config.BUZZER_FREQ)
            self.buz.duty_u16(0)
        except Exception as e:
            print("buzzer not available:", e)
        self.mode = "off"
        self.last_tone = 0

    def tone(self, level):
        if self.buz is None:
            return
        try:
            self.buz.duty_u16(level)
        except AttributeError:
            self.buz.duty(level // 64)

    def update(self, mode, now):
        if mode != self.mode:
            self.mode = mode
            self.last_tone = 0
        if mode == "off":
            self.led.value(0)
            self.tone(0)
        elif mode == "heartbeat":
            self.led.value(1 if (now // 2000) % 2 == 0 else 0)
            self.tone(0)
        elif mode == "pending":
            on = (now // 250) % 2 == 0
            self.led.value(on)
            self.tone(12000 if on else 0)
        elif mode == "alarm":
            self.led.value(1)
            phase = (now // 180) % 2
            self.tone(24000 if phase else 8000)
        elif mode == "error":
            self.led.value((now // 150) % 2)
            self.tone(0)


class CancelButton:
    def __init__(self):
        self.pin = Pin(config.CANCEL_PIN, Pin.IN, Pin.PULL_UP)
        self.ext = None
        if config.USE_EXTERNAL_CANCEL:
            self.ext = Pin(config.EXTERNAL_CANCEL_PIN, Pin.IN, Pin.PULL_UP)
        self.prev = False
        self.press_t = 0
        self.cancel_event = False
        self.hold_event = False

    def _raw(self):
        v = self.pin.value()
        down = (v == 0) if config.CANCEL_ACTIVE_LOW else (v == 1)
        if self.ext is not None:
            ev = self.ext.value() == 0
            down = down or ev
        return down

    def poll(self, now):
        down = self._raw()
        if down and not self.prev:
            self.press_t = now
            self.cancel_event = True       # immediate cancellation on press
        elif not down and self.prev:
            if ticks_diff(now, self.press_t) >= config.CALIBRATE_HOLD_MS:
                self.hold_event = True
        self.prev = down

    def take_cancel(self):
        v = self.cancel_event
        self.cancel_event = False
        return v

    def take_hold(self):
        v = self.hold_event
        self.hold_event = False
        return v


# ---------------- boot ----------------
print("=" * 64)
print("FallGuard S3 - privacy-first thermal fall detection prototype")
print("ESP32-S3 / AtomS3R + MLX90642 32x24 thermal array")
print("Concept prototype - not a medical diagnostic device")
print("=" * 64)

wifi_connect()

i2c = make_i2c(config.MLX_ADDR)
if i2c is None:
    print("ERROR: no MLX90642 found. Check 3.3V, GND, SDA and SCL. Stopping.")
    import sys
    sys.exit()

sensor = MLX90642(i2c, config.MLX_ADDR)
fw = sensor.firmware_version()
step = sensor.configure(config.REFRESH_CODE, config.USE_STEP_MODE)
print("mlx90642: id=%s fw=%s step_mode=%s refresh=%dms Ts=%.1fC" % (
    [hex(v) for v in sensor.device_id], fw, step, sensor.refresh_ms,
    sensor.sensor_temperature_c()))

if config.USE_MODEL_DETECTOR:
    detector = ModelDetector(config)
    print("Detector: exported RandomForest classification model")
else:
    detector = FallDetector(config)
    print("Detector: heuristic if/else state machine")
alert = LocalAlert()
button = CancelButton()

print("Calibrating background - keep the monitored area EMPTY for ~%.1fs" %
      (config.CALIBRATION_FRAMES * sensor.refresh_ms / 1000.0))
if config.USE_MODEL_DETECTOR:
    bg = detector.calibrate(sensor, config.CALIBRATION_FRAMES)
else:
    bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
alert.update("heartbeat", ticks_ms())
print("Ready. Short press = cancel. Hold %.1fs = recalibrate." %
      (config.CALIBRATE_HOLD_MS / 1000.0))
if config.DEBUG >= 1:
    print("ms,state,posture,area,x,y,h,w,aspect,activity,dy,reason")

# ---------------- main loop ----------------
prev_raw = None
frame_no = 0
next_status = 0

while True:
    now = ticks_ms()
    button.poll(now)

    if button.take_hold():
        print("Recalibrating background - area must be empty")
        bg = tf.calibrate(sensor, config.CALIBRATION_FRAMES)
        alert.update("heartbeat", ticks_ms())

    cancel = button.take_cancel()

    try:
        raw = sensor.capture()
        if config.USE_MODEL_DETECTOR:
            result = detector.update(raw, cancel)
            f = result["features"]
        else:
            f = tf.extract(raw, bg, config, prev_raw)
            result = detector.update(f, cancel)
    except Exception as e:
        print("sensor error:", e)
        alert.update("error", ticks_ms())
        sleep_ms(300)
        prev_raw = None
        continue

    # Slow background drift compensation only when no person is visible.
    if (not config.USE_MODEL_DETECTOR and
            result['state'] == EMPTY and f['area'] < 4):
        tf.update_background(bg, raw, 0.01)

    if result['alert_started']:
        print("*** POSSIBLE FALL - local alert on; press CANCEL if false alarm ***")
    if result['alert_cancelled']:
        print("Alert cancelled:", result['reason'])
    if result['notify']:
        notify.send(result['notify'], "fall_guard_event")

    if result['alert_active']:
        mode = "alarm"
    elif detector.pending:
        mode = "pending"
    else:
        mode = "heartbeat"
    alert.update(mode, now)

    area = f.get("area", f.get("hot_area", 0))
    cx = f.get("x", f.get("centroid_x", 0.5))
    cy = f.get("y", f.get("centroid_y", 0.5))
    height = f.get("height", f.get("bbox_h", 0.0))
    width = f.get("width", f.get("bbox_w", 0.0))
    aspect = f.get("aspect", 0.0)
    activity = f.get("activity", f.get("frame_diff_mean_c", 0.0))

    if config.DEBUG >= 1:
        print("%d,%s,%s,%d,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%+.3f,%s" % (
            now, result['state'], result['posture'], area,
            cx, cy, height, width, aspect, activity,
            result['dy'], result['reason']))
    if (config.DEBUG >= 2 and (frame_no % 8 == 0) and
            not config.USE_MODEL_DETECTOR):
        print(tf.ascii_frame(raw, bg))

    prev_raw = raw
    frame_no += 1
    if now > next_status:
        next_status = now + 5000
        print("status: %s | Ts=%.1fC | area=%d | wifi=%s" % (
            result['state'], sensor.sensor_temperature_c(), area,
            "on" if config.ALERT_URL or config.TELEGRAM_TOKEN else "offline"))

    sleep_ms(12)
