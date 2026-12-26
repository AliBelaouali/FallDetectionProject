# FallDetectionProject

Fall-detection prototype using an **M5Stack AtomS3R (ESP32-S3)** and a **Melexis MLX90642 32x24 thermal array** (no RGB camera).

## Repository layout

- `Fall Detection/fall_project/` — MicroPython firmware for the AtomS3R plus PC-side serial viewers:
  - `main.py`: standalone on-device detector (LED/buzzer alert, button cancel, optional Wi-Fi/Telegram notification).
  - `stream_detect.py`: streams thermal frames + detection state over USB serial for the PC viewer.
  - `pc_thermal_view_tk.py`: real-time thermal view on PC (Tkinter); red screen + beep on fall, optional Telegram photo after 30 s still fallen and recovery message.
  - `record_real.py`, `pc_record_view.py`: real labeled CSV recording.
  - `config.py`, `fall_detector.py`, `mlx90642.py`, `thermal_features.py`, `notify.py`: core firmware.
  - `README.md`: wiring, installation and detailed usage.
- `Fall Detection/mlx90642_dataset/` — dataset pipeline (scripts, real recordings in `data_real/`, generated features and reports, `requirements.txt`).

## Quick start (PC live view + detection)

1. Wire MLX90642 VDD to 3V3, GND to GND, SDA to G2, SCL to G1 (see `Fall Detection/fall_project/README.md`).
2. Copy `config.py`, `mlx90642.py`, `i2c_bus.py`, `thermal_features.py`, `fall_detector.py`, `stream_detect.py` to the device root and run `stream_detect.py` as `main.py`.
3. On the PC, install requirements and launch the viewer:

   ```powershell
   pip install -r "Fall Detection/mlx90642_dataset/requirements.txt"
   python "Fall Detection/fall_project/pc_thermal_view_tk.py" COM8
   ```

4. For Telegram alerts, copy `Fall Detection/fall_project/telegram_local.json.example` to `telegram_local.json` and fill in `token` and `chat_id` (or set the `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID` environment variables). `telegram_local.json` is git-ignored.

## Current status

- Detection currently uses the tuned heuristic state machine (`USE_MODEL_DETECTOR = False` in `config.py`).
- The collected real dataset is small (15 CSV recordings so far), so the trained model is not reliable yet; collect more balanced real recordings before enabling `USE_MODEL_DETECTOR = True`.
- This is a student research/demo prototype, not a medical or safety-certified device.
