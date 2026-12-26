"""FallGuard S3 - editable configuration for M5Stack AtomS3R + MLX90642.

All timings are in seconds/milliseconds as noted. Change values here, save to
the MicroPython device, then press reset. Nothing else needs editing.
"""

# ---------------- Wi-Fi ----------------
WIFI_SSID = "Orange-177D"
WIFI_PASSWORD = "N7T7RD8A09F"
WIFI_TIMEOUT_MS = 12000

# Legacy PC auto-collection settings. record_real.py now saves locally on the
# device and does not attempt to send CSV files over Wi-Fi.
PC_COLLECT_HOST = ""
AUTO_UPLOAD_REAL = False

# ---------------- I2C / MLX90642 ----------------
# Observed wiring on this prototype: SDA is on G1, SCL is on G2.
# (The Lite adapter appears to swap the Grove yellow/white pair.)
# If you physically swap the two signal wires, swap these two numbers back.
# MLX90642 VDD must go to a 3.3 V pin, NOT the Grove 5 V pin.
I2C_ID = 0
I2C_SCL_PIN = 2
I2C_SDA_PIN = 1
I2C_FREQ = 100000          # start slow and reliable; raise to 400000 once stable
MLX_ADDR = 0x66            # default MLX90642 slave address
REFRESH_CODE = 4           # 2=2Hz, 3=4Hz, 4=8Hz, 5=16Hz, 6=32Hz
USE_STEP_MODE = True       # False = continuous mode (older firmware)

# Image orientation. Change if the thermal blob appears mirrored/upside down.
FLIP_X = False
FLIP_Y = False

# ---------------- Local alert hardware ----------------
# AtomS3R built-in user button is GPIO41, active low.
CANCEL_PIN = 41
CANCEL_ACTIVE_LOW = True
LED_PIN = 5                # external LED on bottom pad G5 (via 330R resistor)
BUZZER_PIN = 6             # external piezo buzzer on bottom pad G6
BUZZER_FREQ = 2200

# Optional second external cancel button on bottom pad G7.
USE_EXTERNAL_CANCEL = False
EXTERNAL_CANCEL_PIN = 7

# ---------------- Thermal detection thresholds ----------------
CALIBRATE_ON_BOOT = True
CALIBRATION_FRAMES = 12    # keep the monitored area empty during this
CALIBRATE_HOLD_MS = 2500   # hold button this long to recalibrate later

HOT_DELTA_C = 2.0          # how much warmer than background a pixel must be
ABS_HOT_C = 24.0           # absolute floor for a "person" pixel
MIN_BLOB_PIXELS = 8        # ignore small warm objects (pets, lamps)

UPRIGHT_MIN_HEIGHT = 0.55  # fraction of the 24 sensor rows
UPRIGHT_MIN_ASPECT = 1.10
LYING_MAX_HEIGHT = 0.38
LYING_MAX_ASPECT = 0.80
LYING_MIN_CY = 0.55        # centroid must be low in the frame
MOTION_ALERT = 0.055       # centroid jump (normalised) indicating a sudden move
CY_DROP_ALERT = 0.16       # sudden downward centroid drop

FALL_CONFIRM_S = 1.2       # lying posture must persist this long
CANCEL_WINDOW_S = 10       # local alert/cancel period before notification
RECOVERY_S = 0.8           # stable upright time before leaving FALLEN state
STATE_HOLD_S = 0.35        # debounce for normal posture changes

DEBUG = 1                  # 0 = quiet, 1 = CSV state stream, 2 = full dumps

# ---------------- Detector backend ----------------
# True  = classification model (model.py + model_features.py + model_detector.py)
# False = original heuristic if/else state machine (fall_detector.py)
USE_MODEL_DETECTOR = False

# ---------------- Notification ----------------
# Example Home Assistant: http://192.168.1.20:8123/api/webhook/fallguard
# Example IFTTT:          https://maker.ifttt.com/trigger/fall/with/key/XXXX
# Leave empty to run offline (local buzzer + LED only).
ALERT_URL = ""

# Optional Telegram bot (needs urequests / HTTPS capable firmware).
TELEGRAM_TOKEN = ""
TELEGRAM_CHAT_ID = ""

DEVICE_NAME = "Hallway Sentinel S3"
