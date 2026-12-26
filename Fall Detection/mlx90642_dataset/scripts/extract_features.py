"""Extract per-frame thermal and temporal features from generated sequences."""

from __future__ import annotations

import csv
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLASSES, DATA, GENERATED, N_PIXELS, PIXEL_COLS, ROOT, TARGET_COLS, TARGET_ROWS  # noqa: E402

HOT_DELTA_C = 2.5
HOT_ABS_OFFSET_C = 2.0
TEMPORAL_WINDOW = 5


def frame_features(frame, bg, ambient, prev, prev_centroid, temporal_prev, rel_phase, event_s, event_e):
    flat = np.asarray(frame, dtype=np.float64)
    grid = flat.reshape(TARGET_ROWS, TARGET_COLS)

    mean = float(flat.mean())
    maximum = float(flat.max())
    minimum = float(flat.min())
    std = float(flat.std())

    delta = grid - bg
    mask = (delta > HOT_DELTA_C) & (grid > ambient + HOT_ABS_OFFSET_C)
    area = int(mask.sum())

    if area == 0:
        cx = cy = -1.0
        xmin = xmax = ymin = ymax = -1
        width = height = aspect = 0.0
        centroid = (-1.0, -1.0)
    else:
        rows, cols = np.nonzero(mask)
        weights = np.maximum(delta[rows, cols], 0.1)
        cx = float(np.average(cols, weights=weights) / (TARGET_COLS - 1))
        cy = float(np.average(rows, weights=weights) / (TARGET_ROWS - 1))
        xmin, xmax = int(cols.min()), int(cols.max())
        ymin, ymax = int(rows.min()), int(rows.max())
        width = (xmax - xmin + 1) / TARGET_COLS
        height = (ymax - ymin + 1) / TARGET_ROWS
        aspect = height / width if width > 0 else 0.0
        centroid = (cx, cy)

    if prev is None:
        diff_mean = diff_max = 0.0
    else:
        d = np.abs(flat - prev)
        diff_mean = float(d.mean())
        diff_max = float(d.max())

    if prev_centroid is None or prev_centroid[0] < 0 or centroid[0] < 0:
        centroid_dx = centroid_dy = displacement = 0.0
    else:
        centroid_dx = centroid[0] - prev_centroid[0]
        centroid_dy = centroid[1] - prev_centroid[1]
        displacement = float(np.hypot(centroid_dx, centroid_dy))

    temporal_var = float(np.abs(flat - temporal_prev).mean()) if temporal_prev is not None else 0.0

    return {
        "mean_c": round(mean, 4),
        "max_c": round(maximum, 4),
        "min_c": round(minimum, 4),
        "std_c": round(std, 4),
        "hot_area": area,
        "hot_area_ratio": round(area / N_PIXELS, 5),
        "centroid_x": round(cx, 5),
        "centroid_y": round(cy, 5),
        "bbox_xmin": xmin,
        "bbox_xmax": xmax,
        "bbox_ymin": ymin,
        "bbox_ymax": ymax,
        "bbox_w": round(width, 5),
        "bbox_h": round(height, 5),
        "aspect": round(aspect, 5),
        "frame_diff_mean_c": round(diff_mean, 5),
        "frame_diff_max_c": round(diff_max, 5),
        "centroid_dx": round(centroid_dx, 5),
        "centroid_dy": round(centroid_dy, 5),
        "centroid_displacement": round(displacement, 5),
        "temporal_var_5": round(temporal_var, 5),
        "transition_phase": rel_phase,
        "event_start_frame": event_s,
        "event_end_frame": event_e,
    }


def main():
    meta = pd.read_csv(GENERATED / "metadata.csv")
    rows = []
    for _, m in meta.iterrows():
        seq_path = DATA / m["class"] / f"{m['sequence_id']}.csv"
        df = pd.read_csv(seq_path)
        pixels = df[PIXEL_COLS].to_numpy(dtype=np.float64)
        # Per-pixel 10th percentile over the sequence is a more robust empty-background
        # estimate than the first frames, which may already contain the person.
        bg = np.percentile(pixels, 10, axis=0).reshape(TARGET_ROWS, TARGET_COLS)
        ambient = float(m["target_ambient_c"])
        event_s = int(m["event_start_frame"])
        event_e = int(m["event_end_frame"])

        prev = None
        prev_centroid = None
        temporal_prev = None
        history = []
        for i, frame in enumerate(pixels):
            if i < event_s:
                phase = 0
            elif i <= event_e:
                phase = 1
            else:
                phase = 2
            f = frame_features(frame, bg, ambient, prev, prev_centroid, temporal_prev, phase, event_s, event_e)
            f.update(
                {
                    "sequence_id": m["sequence_id"],
                    "recording_id": m["recording_id"],
                    "session_id": m["session_id"],
                    "class": m["class"],
                    "binary_label": m["binary_label"],
                    "split": m["split"],
                    "frame_index": i,
                    "timestamp_s": round(i / 8.0, 4),
                }
            )
            rows.append(f)
            prev = frame
            prev_centroid = (f["centroid_x"], f["centroid_y"])
            history.append(frame)
            if len(history) >= TEMPORAL_WINDOW:
                temporal_prev = history[-TEMPORAL_WINDOW]
            if len(history) > TEMPORAL_WINDOW:
                history.pop(0)

    out = pd.DataFrame(rows)
    front = [
        "sequence_id",
        "recording_id",
        "session_id",
        "class",
        "binary_label",
        "split",
        "frame_index",
        "timestamp_s",
    ]
    out = out[front + [c for c in out.columns if c not in front]]
    out.to_csv(GENERATED / "features.csv", index=False)
    shutil.copyfile(GENERATED / "features.csv", ROOT / "features.csv")
    print(f"wrote {len(out)} feature rows to {ROOT / 'features.csv'}")


if __name__ == "__main__":
    main()
