# FallGuard S3 — student prototype firmware

**Hardware used:** M5Stack AtomS3R (ESP32-S3) + Melexis MLX90642 (32×24 thermal array) + local LED/buzzer and cancel button. No RGB camera, no face recognition, no additional MCU.

**Scope:** research/demo prototype. It is **not a medical device** and is not validated for real-world safety. The thermal array is only 768 pixels; detection is heuristic and must be tuned for the exact room, mounting height and resident.

---

## 1. Wiring

| MLX90642 pin | AtomS3R connection | Note |
|---|---|---|
| VDD (2) | **3V3** bottom/header pad | **Never connect to Grove 5 V red wire** |
| GND (3) | GND (black, Grove) | common ground |
| SDA (1) | G2 (Grove **yellow**) | `config.I2C_SDA_PIN = 2` |
| SCL (4) | G1 (Grove **white**) | `config.I2C_SCL_PIN = 1` |

Local parts (optional but recommended):

- LED + 330 Ω resistor: G5 → resistor → LED → GND.
- Piezo buzzer: G6 → buzzer → GND (or use a small active buzzer module).
- Cancel: the AtomS3R **built-in button is GPIO41 (active low)** and is used as the cancel button. An extra large, easy-to-reach button on G7 can be enabled with `USE_EXTERNAL_CANCEL = True`.

Keep the sensor fixed at roughly 1.5–1.8 m, facing the activity area, not pointing out a window or at a heater.

---

## 2. Install in Thonny

1. Flash MicroPython for ESP32-S3 to the AtomS3R and open its REPL in Thonny.
2. Copy these files to the **root** of the MicroPython device:

   ```
   config.py
   mlx90642.py
   i2c_bus.py
   thermal_features.py
   fall_detector.py
   notify.py
   main.py
   diag_stream.py
   mount_check.py
   record_real.py
   model.py
   model_features.py
   model_detector.py
   ```

3. Edit `config.py` with your Wi-Fi name/password and, optionally, a notification URL.
4. **Run `diag_stream.py` first.** Confirm the ASCII heat map shows the person where you expect. If upside down set `FLIP_Y = True`; if mirrored set `FLIP_X = True`.
5. Run `main.py`.

---

## 3. What the firmware does

1. `mlx90642.py` configures the sensor for **temperature output**, 8 Hz refresh and step mode, then reads all 768 calibrated temperature words (value = °C × 50).
2. `thermal_features.py` subtracts an empty-room background and extracts a warm blob's centroid, bounding box, height, aspect ratio and frame activity. **No image is stored or sent.**
3. `fall_detector.py` classifies posture (standing / sitting / bending / lying / standing up) and looks for a *sudden vertical collapse that stays low*, which is the fall candidate.
4. A confirmed candidate starts the **local LED + buzzer alert** immediately. Pressing the button cancels it instantly. If not cancelled within `CANCEL_WINDOW_S` (10 s), a short Wi-Fi notification is sent.
5. Lying down deliberately for a nap also produces a low posture, but it lacks the sudden collapse plus motion signature and will be reported as `LYING`, not an alert. Getting up from lying is reported as `STANDING_UP` and cancels any pending alert.

---

## 3b. Model-based detector (optional, currently disabled)

`config.USE_MODEL_DETECTOR = False` is the current default: the tuned heuristic
state machine in `fall_detector.py` is used because the available real dataset
is still small. Set `USE_MODEL_DETECTOR = True` to replace the posture
`if/else` rules with a classification model:

1. `model_features.py` builds a 32-frame window of thermal features and exports
   an 84-value vector. The native 768 pixels are transposed into the required
   **32 rows x 24 columns** layout first.
2. `model.py` is a pure-Python RandomForest (12 trees, depth 9) exported from
   `mlx90642_dataset/scripts/train_device_model.py`. No TensorFlow or numpy is
   needed on the ESP32.
3. `model_detector.py` maps the model output to
   `STANDING / SITTING / BENDING / LYING / FALLING / FALLEN`. It only handles
   alert timing and the cancel button; movement classification itself comes
   from the model.
4. Set `USE_MODEL_DETECTOR = False` to run the original heuristic state machine
   in `fall_detector.py` for comparison.

**Important:** the model was trained only on the SYNTHETIC MLX90642-adapted
dataset. Test accuracy on that synthetic data is about **0.47** for 6 classes,
which is not sufficient for a real fall detector. Retrain with real
`record_real.py` CSVs before trusting it. See
`generated/reports/device_model_metrics.json` in the dataset folder.

---

## 3c. Recording real training data

`record_real.py` saves CSV files directly on the device. It does not use Wi-Fi
or send CSVs to a PC. After it finishes, use Thonny's **View > Files** pane to
copy the CSV from the device to the matching PC folder:

`mlx90642_dataset/data_real/<label>/`

Create the label folders if needed. Use one recording per activity and give
each recording at least 32 valid frames (160 is a useful first test). Keep the
sensor fixed and the room setup consistent; set `scene`, `lighting`, and
`heat_source` truthfully. `falling` is the controlled transition to the floor
(practise safely on a mat/bed); `falled` is lying still after that transition.
Do not label an ordinary lie-down as a fall.

The recorder retries transient frame errors, flushes every eight saved rows,
and keeps earlier rows if the sensor fails repeatedly. A partial CSV can be
used if it contains at least 32 valid rows; review it before training. The
sensor driver now reads shorter I2C blocks to reduce bus errors. If failures
continue, check the 3.3 V supply and short SDA/SCL wiring, and try lowering
`I2C_FREQ` to 50000 in `config.py`.

If recording reports `OSError(28)`, the device flash is full. In Thonny's
**MicroPython device Files pane** (the device pane on the right, not the PC
pane), copy any old CSVs from the device to the PC first, then delete the
device copies and retry. Make sure the device pane shows `/` and that the old
CSV is no longer listed there. The recorder reports free/total space for `/`
before starting and stops on a storage write error instead of repeatedly
retrying it. If it still reports zero after deleting files, use Thonny's
device file pane to inspect the device root and remove only unneeded files;
avoid deleting firmware or Python modules. Reconnect/reset the board after
cleanup and run the recorder again.

After copying enough recordings from multiple sessions, run from the dataset
folder on the PC:

```powershell
python scripts/train_real_model.py
```

The script skips recordings shorter than 32 frames, splits by recording file,
prints test metrics, and exports a new `fall_project/model.py`. Keep multiple
independent recordings per activity so the reported test set contains held-out
recordings. Review the metrics and test safely before using the model; a good
score on a small dataset does not establish real-world fall detection.

## 4. Test protocol (IMPORTANT: do this safely)

**Do not actually drop yourself onto a hard floor.** Practise on a bed/mat or have a partner ready. This is a student prototype, not a safety device.

1. **Background:** leave the room empty for the calibration message, or hold the button 2.5 s to recalibrate.
2. **Standing:** stand in view for 5 s. In the REPL you should see `STANDING`, `height ≈ 0.5–0.9`, `aspect > 1.1`.
3. **Sitting:** sit on a chair. Expect `SITTING` or `BENDING`, centroid `y` around 0.5–0.7.
4. **Bending:** bend to pick something up. Expect a brief `BENDING` with high `activity` but **no alert**.
5. **Lying (controlled):** lower yourself onto a mattress. A slow, deliberate lie-down should show `LYING` and should **not** trigger the alarm. A fast drop followed by lying still should trigger `FALLING` → local alarm.
6. **Cancel:** when the alarm starts, press the button. You should see `Alert cancelled` and no notification.
7. **Standing up:** from lying, stand up. You should see `STANDING_UP` and the alarm should cancel.
8. **Notification:** let a confirmed alert run 10 s to verify the webhook/Telegram message arrives.

The CSV stream is `ms,state,posture,area,x,y,height,width,aspect,activity,dy,reason`. Use it to tune `config.py` for your room.

---

## 5. Tuning guide

| Symptom | Change |
|---|---|
| Person not detected | lower `HOT_DELTA_C` (2.0) or `ABS_HOT_C` (24), lower `MIN_BLOB_PIXELS` |
| Lamp/pet triggers blob | raise `MIN_BLOB_PIXELS`, raise `HOT_DELTA_C` |
| Bending triggers false fall | raise `CY_DROP_ALERT`, raise `FALL_CONFIRM_S` |
| Real drop not detected | lower `CY_DROP_ALERT` (0.12), lower `MOTION_ALERT`, lower `FALL_CONFIRM_S` |
| Standing up triggers alert | raise `RECOVERY_S` is wrong — instead raise `CY_DROP_ALERT` and require `dy > 0` (already done) |
| Image orientation wrong | `FLIP_X` / `FLIP_Y` |

Set `DEBUG = 2` to print an ASCII thermal map every 8 frames.

---

## 6. Wi-Fi notification setup

`config.ALERT_URL` accepts a JSON POST webhook, e.g. Home Assistant:

```
http://192.168.1.20:8123/api/webhook/fallguard
```

or IFTTT Maker:

```
https://maker.ifttt.com/trigger/fall/with/key/XXXXXXXX
```

HTTPS webhooks require a MicroPython build with `urequests`/SSL. Telegram can be enabled with `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID`. If no destination is set, the device still performs local alerting and prints status to the REPL.

**Privacy:** payload contains only a device name, event label and short text. It never contains thermal frames, images, faces or identity data.

---

## 7. Known limitations

- 32×24 thermal pixels cannot reliably identify *why* a person is on the floor; it only detects a posture change pattern.
- Background temperature drift, direct sun, heaters, pets and furniture can reduce reliability.
- Wi-Fi coverage is required for caregiver notification; local alert still works offline.
- This is an exhibition prototype, not a certified fall detector or medical diagnostic product.
