"""Live thermal image viewer on the PC (real-time).

Reads raw 32x24 MLX90642 frames streamed over USB by the device script
`stream_rt.py` and shows them as a colour thermal image with matplotlib.

Usage:
    python pc_thermal_view.py            # default COM8
    python pc_thermal_view.py COM5       # other port

Close the window or press Ctrl+C to stop.
"""

import sys
import time
import collections

import numpy as np
import serial
import matplotlib.pyplot as plt

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM8"
W, H = 32, 24
V_MIN, V_MAX = 18.0, 38.0  # colour scale in degrees Celsius

ser = serial.Serial(PORT, 115200, timeout=1)

plt.ion()
fig, ax = plt.subplots(figsize=(7.2, 5.6))
fig.canvas.manager.set_window_title("MLX90642 - live thermal view")
img = ax.imshow(np.full((H, W), 20.0), cmap="inferno",
                vmin=V_MIN, vmax=V_MAX, interpolation="nearest",
                aspect="equal")
ax.set_xticks(range(0, W, 4))
ax.set_yticks(range(0, H, 4))
ax.set_xlabel("column (0-31)")
ax.set_ylabel("row (0-23)")
cbar = fig.colorbar(img, ax=ax, fraction=0.046, pad=0.04)
cbar.set_label("temperature (C)")
title = ax.set_title("waiting for frames...")

t_last = 0.0
fps_t = time.time()
fps_n = 0

try:
    while plt.fignum_exists(fig.number):
        line = ser.readline()
        if not line.startswith(b"F,"):
            continue
        try:
            parts = line.strip().split(b",")
            status = ""
            if len(parts) == 2 + W * H:
                # simple frame: F,n,v0..v767
                vals = np.array(parts[2:], dtype=np.float32)
                frame_no = parts[1].decode()
            elif len(parts) >= 11 + W * H:
                # detect frame: F,n,state,posture,area,y,h,asp,alert,pending,v0..v767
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
                status = "%s | %s | area=%s y=%s h=%s asp=%s%s" % (
                    state, posture, area, y, h, asp, flag)
            else:
                continue
            if vals.size != W * H:
                continue
            frame = vals.reshape(H, W) / 50.0
        except ValueError:
            continue

        now = time.time()
        fps_n += 1
        if now - t_last < 0.05:  # max ~20 redraws/s
            continue
        t_last = now
        if now - fps_t >= 1.0:
            fps = fps_n / (now - fps_t)
            fps_t = now
            fps_n = 0
        else:
            fps = None

        img.set_data(frame)
        txt = "frame %s | min %.1fC  max %.1fC" % (frame_no, frame.min(), frame.max())
        if fps:
            txt += " | %.1f fps" % fps
        if status:
            txt += "\n" + status
        title.set_text(txt)
        plt.pause(0.001)
except KeyboardInterrupt:
    pass
finally:
    ser.close()
    plt.close("all")
