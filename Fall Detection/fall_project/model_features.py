"""Thermal window features matching scripts/train_device_model.py.

The 768 native MLX90642 words are transposed into the required 32 rows x 24
columns layout before any feature is computed. No image is stored or sent.
"""
from math import sqrt

import config
import model

ROWS = 32
COLS = 24
N_PIXELS = ROWS * COLS

HOT_DELTA_C = 2.5
HOT_ABS_OFFSET_C = 2.0
TEMPORAL_WINDOW = 5

BASE = [
    "mean_c", "std_c", "hot_area", "centroid_x", "centroid_y",
    "bbox_w", "bbox_h", "aspect", "frame_diff_mean_c",
    "frame_diff_max_c", "centroid_displacement", "temporal_var_5",
]
THIRD_COLS = [
    "centroid_y", "aspect", "hot_area", "bbox_h",
    "frame_diff_mean_c", "centroid_displacement",
]


def mean(values):
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def std(values):
    m = mean(values)
    total = 0.0
    for value in values:
        d = value - m
        total += d * d
    return sqrt(total / len(values))


def grid_from_raw(raw):
    """Transpose native 24x32 RAM order to the required 32x24 layout."""
    grid = [0.0] * N_PIXELS
    for i in range(N_PIXELS):
        new_index = (i % 32) * COLS + (i // 32)
        grid[new_index] = raw[i] / 50.0
    return grid


def make_background():
    return [0.0] * N_PIXELS


def update_background(bg, grid, alpha=0.01):
    for i in range(N_PIXELS):
        bg[i] += alpha * (grid[i] - bg[i])


def calibrate(sensor, frames=12):
    bg = make_background()
    for _ in range(frames):
        grid = grid_from_raw(sensor.capture())
        for i in range(N_PIXELS):
            bg[i] += grid[i]
    for i in range(N_PIXELS):
        bg[i] /= frames
    return bg


def frame_features(grid, bg, prev_grid, prev_centroid, temporal_prev):
    total = 0.0
    maximum = -1e9
    minimum = 1e9
    for value in grid:
        total += value
        if value > maximum:
            maximum = value
        if value < minimum:
            minimum = value
    mean_c = total / N_PIXELS
    variance = 0.0
    for value in grid:
        d = value - mean_c
        variance += d * d
    std_c = sqrt(variance / N_PIXELS)

    ambient = mean(bg)
    mask = bytearray(N_PIXELS)
    area = 0
    for i in range(N_PIXELS):
        if grid[i] - bg[i] > HOT_DELTA_C and grid[i] > ambient + HOT_ABS_OFFSET_C:
            mask[i] = 1
            area += 1

    if area == 0:
        cx = cy = -1.0
        xmin = xmax = ymin = ymax = -1
        width = height = aspect = 0.0
        centroid = (-1.0, -1.0)
    else:
        sx = sy = wsum = 0.0
        xmin = ymin = 999
        xmax = ymax = -999
        for i in range(N_PIXELS):
            if not mask[i]:
                continue
            r = i // COLS
            c = i - r * COLS
            weight = grid[i] - bg[i]
            if weight < 0.1:
                weight = 0.1
            sx += c * weight
            sy += r * weight
            wsum += weight
            if c < xmin:
                xmin = c
            if c > xmax:
                xmax = c
            if r < ymin:
                ymin = r
            if r > ymax:
                ymax = r
        cx = sx / (wsum * (COLS - 1))
        cy = sy / (wsum * (ROWS - 1))
        width = (xmax - xmin + 1) / COLS
        height = (ymax - ymin + 1) / ROWS
        aspect = height / width if width else 0.0
        centroid = (cx, cy)

    if prev_grid is None:
        diff_mean = diff_max = 0.0
    else:
        total_diff = 0.0
        diff_max = 0.0
        for i in range(N_PIXELS):
            d = grid[i] - prev_grid[i]
            if d < 0:
                d = -d
            total_diff += d
            if d > diff_max:
                diff_max = d
        diff_mean = total_diff / N_PIXELS

    if prev_centroid is None or prev_centroid[0] < 0 or centroid[0] < 0:
        dx = dy = displacement = 0.0
    else:
        dx = centroid[0] - prev_centroid[0]
        dy = centroid[1] - prev_centroid[1]
        displacement = sqrt(dx * dx + dy * dy)

    if temporal_prev is None:
        temporal_var = 0.0
    else:
        total_var = 0.0
        for i in range(N_PIXELS):
            d = grid[i] - temporal_prev[i]
            if d < 0:
                d = -d
            total_var += d
        temporal_var = total_var / N_PIXELS

    return {
        "mean_c": mean_c, "std_c": std_c, "hot_area": area,
        "centroid_x": cx, "centroid_y": cy,
        "bbox_w": width, "bbox_h": height, "aspect": aspect,
        "frame_diff_mean_c": diff_mean, "frame_diff_max_c": diff_max,
        "centroid_dx": dx, "centroid_dy": dy,
        "centroid_displacement": displacement,
        "temporal_var_5": temporal_var,
        "grid": grid, "centroid": centroid,
    }


def window_vector(rows):
    """Same 84-feature vector used by scripts/train_device_model.py."""
    out = {}
    for col in BASE:
        values = [float(row[col]) for row in rows]
        out["mean_" + col] = mean(values)
        out["std_" + col] = std(values)
        out["min_" + col] = min(values)
        out["max_" + col] = max(values)
        out["range_" + col] = max(values) - min(values)

    n = len(rows)
    first = rows[:n // 3]
    mid = rows[n // 3:2 * n // 3]
    last = rows[2 * n // 3:]
    for col in THIRD_COLS:
        a = mean([float(r[col]) for r in first])
        b = mean([float(r[col]) for r in mid])
        c = mean([float(r[col]) for r in last])
        out["delta_ab_" + col] = b - a
        out["delta_bc_" + col] = c - b
        out["delta_ac_" + col] = c - a

    dys = [float(r["centroid_dy"]) for r in rows]
    out["pos_dy_sum"] = 0.0
    for dy in dys:
        if dy > 0:
            out["pos_dy_sum"] += dy
    out["max_dy"] = max(dys)
    out["min_dy"] = min(dys)
    out["early_cy"] = mean([float(r["centroid_y"]) for r in first])
    out["late_cy"] = mean([float(r["centroid_y"]) for r in last])
    active = 0
    for r in rows:
        if float(r["hot_area"]) > 8:
            active += 1
    out["active_ratio"] = active / float(n)
    vector = []
    for name in model.FEATURE_NAMES:
        vector.append(out[name])
    return vector
