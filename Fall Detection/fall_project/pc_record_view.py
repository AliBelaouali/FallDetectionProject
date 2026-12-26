"""PC live heatmap + CSV recorder (one COM port).

Device must run stream_rt.py (prints: F,<n>,<768 raw values>).
This script shows real-time heat and saves the CSV on the PC.

Usage:
  python pc_record_view.py COM8
"""

import os
import sys
import time
import tkinter as tk

import numpy as np
import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM8"
W, H = 32, 24
SCALE = 18
V_MIN, V_MAX = 20.0, 36.0

ALLOWED = {"falling", "falled", "walking", "sitting", "sitdown", "lying", "sleeping", "empty"}


def ask(prompt, default=""):
    suffix = " [%s]" % default if default else ""
    v = input(prompt + suffix + ": ").strip()
    return v if v else default


session = ask("session_id", "real_002")
label = ask("activity_label [falling/falled/walking/sitting/sitdown/lying/sleeping/empty]", "walking").lower()
while label not in ALLOWED:
    print("INVALID label")
    label = ask("activity_label", "walking").lower()
scene = ask("scene", "room1")
lighting = ask("lighting [light/dark]", "light")
heat_source = ask("heat_source [none/heater/sun]", "none")
n_max = int(ask("number_of_frames", "160"))

base = os.path.join(os.path.dirname(__file__), "..", "mlx90642_dataset", "data_real", label)
os.makedirs(base, exist_ok=True)
recording_id = "%s_%s_%d" % (session, label, int(time.time() * 1000))
filename = os.path.join(base, recording_id + ".csv")

header = ["recording_id", "sequence_id", "session_id", "source_file",
          "scene", "lighting", "heat_source", "frame_index", "timestamp_s",
          "activity_label", "binary_label", "origin", "source_frame_index"]
header += ["p%03d" % i for i in range(768)]

out = open(filename, "w", encoding="utf-8")
out.write(",".join(header) + "\n")
out.flush()

ser = serial.Serial(PORT, 115200, timeout=0.05)

# palette
stops = [(0.0, (0, 0, 4)), (0.25, (87, 16, 110)), (0.5, (188, 55, 84)), (0.75, (249, 142, 9)), (1.0, (252, 255, 164))]
PAL = []
for i in range(256):
    t = i / 255.0
    for j in range(len(stops) - 1):
        t0, c0 = stops[j]; t1, c1 = stops[j + 1]
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 != t0 else 0
            PAL.append("#%02x%02x%02x" % (int(c0[0]+(c1[0]-c0[0])*u), int(c0[1]+(c1[1]-c0[1])*u), int(c0[2]+(c1[2]-c0[2])*u)))
            break

root = tk.Tk()
root.title("MLX90642 recorder - %s" % label)
root.configure(bg="#111")
info = tk.Label(root, text="starting...", fg="#eee", bg="#111", font=("Consolas", 11), justify="left")
info.pack(anchor="w", padx=8, pady=(8, 2))
status = tk.Label(root, text="label=%s session=%s" % (label, session), fg="#7df", bg="#111", font=("Consolas", 12, "bold"))
status.pack(anchor="w", padx=8, pady=(0, 6))
canvas = tk.Canvas(root, width=W * SCALE, height=H * SCALE, bg="#000", highlightthickness=0)
canvas.pack(padx=8, pady=8)
rects = []
for r in range(H):
    row = []
    for c in range(W):
        x0, y0 = c * SCALE, r * SCALE
        row.append(canvas.create_rectangle(x0, y0, x0 + SCALE, y0 + SCALE, outline="", fill="#000"))
    rects.append(row)

written = 0
start = time.time()
last_draw = 0.0
frame_no = 0


def color_for(temp):
    v = int((temp - V_MIN) / (V_MAX - V_MIN) * 255)
    v = 0 if v < 0 else (255 if v > 255 else v)
    return PAL[v]


def finish():
    try:
        out.flush(); out.close()
    except Exception:
        pass
    try:
        ser.close()
    except Exception:
        pass
    print("SAVED", filename, "frames", written)
    root.destroy()


def tick():
    global written, last_draw, frame_no
    if written >= n_max:
        status.config(text="DONE - saved %d frames" % written, fg="#7df")
        root.after(500, finish)
        return
    # read a few lines per tick
    for _ in range(5):
        line = ser.readline()
        if not line.startswith(b"F,"):
            continue
        try:
            parts = line.strip().split(b",")
            # accept stream_rt format: F,n,v0..v767
            if len(parts) < 2 + W * H:
                continue
            vals = np.array(parts[2:2 + W * H], dtype=np.float32)
            if vals.size != W * H:
                continue
            frame_no += 1
            now = time.time()
            ts = now - start
            values_c = (vals / 50.0)
            row = [recording_id, recording_id, session, "REAL_MLX90642",
                   scene, lighting, heat_source, str(written),
                   "%.3f" % ts, label,
                   "FALL" if label in ("falling", "falled") else "NORMAL",
                   "REAL_MLX90642", str(written)]
            row += ["%.2f" % v for v in values_c]
            out.write(",".join(row) + "\n")
            written += 1
            if written % 8 == 0:
                out.flush()

            # draw at ~10 fps
            if now - last_draw > 0.1:
                last_draw = now
                frame = values_c.reshape(H, W)
                for r in range(H):
                    rr = frame[r]
                    for c in range(W):
                        canvas.itemconfig(rects[r][c], fill=color_for(float(rr[c])))
                # simple position info
                hot = frame >= (frame.mean() + 2.0)
                area = int(hot.sum())
                info.config(text="frame %d/%d | min %.1fC max %.1fC area~%d" % (written, n_max, float(frame.min()), float(frame.max()), area))
                status.config(text="RECORDING %s  (%d/%d)" % (label, written, n_max), fg="#ffd166")
        except Exception:
            continue
        if written >= n_max:
            break
    root.after(20, tick)


root.protocol("WM_DELETE_WINDOW", finish)
root.after(100, tick)
root.mainloop()
