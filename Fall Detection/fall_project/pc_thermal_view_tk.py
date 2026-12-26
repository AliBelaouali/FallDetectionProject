"""Live thermal viewer (Tkinter) - more reliable on Windows than matplotlib.

Shows 32x24 MLX90642 heatmap + detection state in real time.
Usage: python pc_thermal_view_tk.py COM8
"""

import sys
import threading
import time
import tkinter as tk
import io
import json
import os
from urllib.request import Request, urlopen
from urllib.parse import urlencode

import numpy as np
import serial
try:
    import winsound
except Exception:
    winsound = None
try:
    from PIL import Image
except Exception:
    Image = None

# Telegram credentials are loaded from environment variables or a local
# (git-ignored) telegram_local.json file next to this script:
#   {"token": "...", "chat_id": "..."}
# Leave unset to disable Telegram alerts.
def _load_telegram_config():
    token = os.environ.get("TELEGRAM_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    local_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_local.json")
    if (not token or not chat_id) and os.path.exists(local_file):
        try:
            with open(local_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            token = token or cfg.get("token", "")
            chat_id = chat_id or cfg.get("chat_id", "")
        except Exception as e:
            print("telegram_local.json error:", e)
    return token, chat_id

TELEGRAM_TOKEN, TELEGRAM_CHAT_ID = _load_telegram_config()
ALERT_AFTER_S = 30

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM8"
W, H = 32, 24
SCALE = 18  # pixels per sensor pixel
V_MIN, V_MAX = 20.0, 36.0

# simple inferno-like palette
def make_palette():
    stops = [
        (0.0, (0, 0, 4)),
        (0.25, (87, 16, 110)),
        (0.5, (188, 55, 84)),
        (0.75, (249, 142, 9)),
        (1.0, (252, 255, 164)),
    ]
    pal = []
    for i in range(256):
        t = i / 255.0
        for j in range(len(stops) - 1):
            t0, c0 = stops[j]
            t1, c1 = stops[j + 1]
            if t0 <= t <= t1:
                u = (t - t0) / (t1 - t0) if t1 != t0 else 0
                r = int(c0[0] + (c1[0] - c0[0]) * u)
                g = int(c0[1] + (c1[1] - c0[1]) * u)
                b = int(c0[2] + (c1[2] - c0[2]) * u)
                pal.append("#%02x%02x%02x" % (r, g, b))
                break
    return pal

PAL = make_palette()

latest = {"frame": np.full((H, W), 22.0), "status": "waiting...", "t": ""}
lock = threading.Lock()
running = True


def reader():
    global running
    try:
        ser = serial.Serial(PORT, 115200, timeout=1)
    except Exception as e:
        with lock:
            latest["status"] = "SERIAL ERROR: %s" % e
        return
    while running:
        try:
            line = ser.readline()
        except Exception:
            break
        if not line.startswith(b"F,"):
            continue
        try:
            parts = line.strip().split(b",")
            status = ""
            if len(parts) == 2 + W * H:
                vals = np.array(parts[2:], dtype=np.float32)
                frame_no = parts[1].decode()
            elif len(parts) >= 10 + W * H:
                frame_no = parts[1].decode()
                state = parts[2].decode(errors="ignore")
                posture = parts[3].decode(errors="ignore")
                area = parts[4].decode(errors="ignore")
                y = parts[5].decode(errors="ignore")
                h = parts[6].decode(errors="ignore")
                asp = parts[7].decode(errors="ignore")
                alert = parts[8].decode(errors="ignore") == "1"
                pending = parts[9].decode(errors="ignore") == "1"
                vals = np.array(parts[10:10 + W * H], dtype=np.float32)
                flag = "  *** ALERT ***" if alert else ("  (pending)" if pending else "")
                status = "%s | %s | area=%s y=%s h=%s asp=%s%s" % (state, posture, area, y, h, asp, flag)
            else:
                continue
            if vals.size != W * H:
                continue
            frame = vals.reshape(H, W) / 50.0
            txt = "frame %s | min %.1fC max %.1fC" % (frame_no, frame.min(), frame.max())
            with lock:
                latest["frame"] = frame
                latest["status"] = status
                latest["t"] = txt
        except Exception:
            continue
    try:
        ser.close()
    except Exception:
        pass


root = tk.Tk()
root.title("MLX90642 - live thermal view")
root.configure(bg="#111")

info = tk.Label(root, text="starting...", fg="#eee", bg="#111", font=("Consolas", 11), justify="left")
info.pack(anchor="w", padx=8, pady=(8, 2))
status_lbl = tk.Label(root, text="", fg="#7df", bg="#111", font=("Consolas", 13, "bold"))
status_lbl.pack(anchor="w", padx=8, pady=(0, 6))

canvas = tk.Canvas(root, width=W * SCALE, height=H * SCALE, bg="#000", highlightthickness=0)
canvas.pack(padx=8, pady=8)

# create rectangles
rects = []
for r in range(H):
    row = []
    for c in range(W):
        x0, y0 = c * SCALE, r * SCALE
        row.append(canvas.create_rectangle(x0, y0, x0 + SCALE, y0 + SCALE, outline="", fill="#000"))
    rects.append(row)

# legend
legend = tk.Frame(root, bg="#111")
legend.pack(anchor="w", padx=8, pady=(0, 8))
for i, t in enumerate([20, 24, 28, 32, 36]):
    c = PAL[int((t - V_MIN) / (V_MAX - V_MIN) * 255)]
    tk.Label(legend, text=" %dC " % t, bg=c, fg="#000" if t > 28 else "#fff", font=("Consolas", 9)).pack(side="left", padx=2)


def color_for(temp):
    v = int((temp - V_MIN) / (V_MAX - V_MIN) * 255)
    if v < 0: v = 0
    if v > 255: v = 255
    return PAL[v]


alert_since = {"t": None}
last_beep = {"t": 0.0}
sent_msg = {"done": False}

def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        url = "https://api.telegram.org/bot%s/sendMessage" % TELEGRAM_TOKEN
        data = urlencode({"chat_id": TELEGRAM_CHAT_ID, "text": text}).encode()
        req = Request(url, data=data, method="POST")
        urlopen(req, timeout=10).read()
        return True
    except Exception as e:
        print("telegram error:", e)
        return False

def _frame_png_bytes(frame):
    """Render thermal frame (H,W) to PNG bytes."""
    if Image is None:
        return None
    # normalize 20..38C to 0..255
    f = np.clip((frame - 20.0) / (38.0 - 20.0), 0, 1)
    # simple colormap (dark -> red -> yellow -> white)
    r = np.clip(f * 3.0, 0, 1)
    g = np.clip(f * 3.0 - 1.0, 0, 1)
    b = np.clip(f * 3.0 - 2.0, 0, 1)
    rgb = (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)
    img = Image.fromarray(rgb, mode="RGB").resize((W * 20, H * 20), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def send_telegram_photo(text, frame):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    png = _frame_png_bytes(frame)
    if png is None:
        return send_telegram(text)
    try:
        boundary = "----fallguardboundary"
        body = []
        def add_field(name, value):
            body.append(("--" + boundary).encode())
            body.append(('Content-Disposition: form-data; name="%s"' % name).encode())
            body.append(b"")
            body.append(str(value).encode())
        add_field("chat_id", TELEGRAM_CHAT_ID)
        add_field("caption", text)
        body.append(("--" + boundary).encode())
        body.append(b'Content-Disposition: form-data; name="photo"; filename="fall.png"')
        body.append(b"Content-Type: image/png")
        body.append(b"")
        body.append(png)
        body.append(("--" + boundary + "--").encode())
        body.append(b"")
        payload = b"\r\n".join(body)
        req = Request("https://api.telegram.org/bot%s/sendPhoto" % TELEGRAM_TOKEN, data=payload, method="POST")
        req.add_header("Content-Type", "multipart/form-data; boundary=%s" % boundary)
        urlopen(req, timeout=15).read()
        return True
    except Exception as e:
        print("telegram photo error:", e)
        return send_telegram(text)

def update():
    with lock:
        frame = latest["frame"].copy()
        st = latest["status"]
        tt = latest["t"]
    for r in range(H):
        for c in range(W):
            canvas.itemconfig(rects[r][c], fill=color_for(float(frame[r, c])))
    info.config(text=tt)
    is_alert = "ALERT" in st
    is_pending = "pending" in st
    status_lbl.config(text=st, fg="#ff3b3b" if is_alert else ("#ffd166" if is_pending else "#7df"))

    # Red alert UI + sound + Telegram if fallen too long
    now = time.time()
    if is_alert:
        root.configure(bg="#5a0000")
        info.configure(bg="#5a0000", fg="#fff")
        status_lbl.configure(bg="#5a0000")
        legend.configure(bg="#5a0000")
        if alert_since["t"] is None:
            alert_since["t"] = now
        elapsed = now - alert_since["t"]
        # after 5 seconds of unresolved alert, beep every 2 seconds (non-blocking)
        if elapsed >= 5 and now - last_beep["t"] >= 2:
            last_beep["t"] = now
            if winsound:
                threading.Thread(target=lambda: winsound.Beep(2000, 400), daemon=True).start()
        # after 30 seconds send Telegram once (with thermal image)
        if elapsed >= ALERT_AFTER_S and not sent_msg["done"]:
            sent_msg["done"] = True
            msg = "⚠️ سقوط محتمل: الشخص مازال طايح منذ %d ثانية. المرجو التحقق." % int(elapsed)
            frame_copy = frame.copy()
            threading.Thread(target=send_telegram_photo, args=(msg, frame_copy), daemon=True).start()
            print("ALERT: telegram sent")
    else:
        # if recovered after an alert message, notify
        if sent_msg["done"] and alert_since["t"] is not None:
            elapsed = int(now - alert_since["t"])
            msg = "✅ الشخص ناض/تحرك بعد حوالي %d ثانية من السقوط." % elapsed
            threading.Thread(target=send_telegram, args=(msg,), daemon=True).start()
            print("RECOVERY: telegram sent")
        alert_since["t"] = None
        sent_msg["done"] = False
        root.configure(bg="#111")
        info.configure(bg="#111", fg="#eee")
        status_lbl.configure(bg="#111")
        legend.configure(bg="#111")
    root.after(100, update)


def on_close():
    global running
    running = False
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_close)
threading.Thread(target=reader, daemon=True).start()
root.after(100, update)
root.mainloop()
running = False
