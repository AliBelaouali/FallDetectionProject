"""Shared paths, constants and helpers for the MLX90642 prototype dataset build."""

from __future__ import annotations

import csv
import io
import json
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATED = ROOT / "generated"
DATA = ROOT / "data"
FIGURES = GENERATED / "figures"
REPORTS_GEN = GENERATED / "reports"
CACHE = GENERATED / "cache"

ZIP_PATH = Path(
    os.environ.get(
        "FIR_ZIP",
        r"C:\Users\HP\OneDrive\Desktop\IOT\DetectionDesChutes\FIR-Image-Action-Dataset.zip",
    )
)
INNER_PREFIX = "FIR-Image-Action-Dataset/"
LABELS_PATH = INNER_PREFIX + "labels.csv"
DATA_PREFIX = INNER_PREFIX + "data/"

SEED = 42
TARGET_FPS = 8.0
TARGET_ROWS = 32
TARGET_COLS = 24
N_PIXELS = TARGET_ROWS * TARGET_COLS
QUANT_STEP_C = 0.02
NOISE_SIGMA_C = 0.035
AMBIENT_MEAN_C = 26.0
AMBIENT_STD_C = 1.2
AMBIENT_MIN_C = 23.0
AMBIENT_MAX_C = 29.0
GAIN_MIN = 0.95
GAIN_MAX = 1.10

ORIGIN = "SYNTHETIC_MLX90642_ADAPTED_FROM_MLX90640"

CLASSES = [
    "falling",
    "falled",
    "walking",
    "sitting",
    "sitdown",
    "lying",
    "sleeping",
]

LABEL_MAP = {
    "falling": "falling",
    "falled": "falled",
    "walk": "walking",
    "sit": "sitting",
    "sitdown": "sitdown",
    "lying": "lying",
    "sleeping": "sleeping",
}

FALL_CLASSES = {"falling", "falled"}
BINARY_BY_CLASS = {c: ("FALL" if c in FALL_CLASSES else "NORMAL") for c in CLASSES}

PIXEL_COLS = [f"p{i:03d}" for i in range(N_PIXELS)]


def ensure_dirs() -> None:
    for d in (GENERATED, DATA, FIGURES, REPORTS_GEN, CACHE):
        d.mkdir(parents=True, exist_ok=True)
    for c in CLASSES:
        (DATA / c).mkdir(parents=True, exist_ok=True)


def read_labels(z) -> dict:
    """Return {filename: [(start, end, original_label), ...]}."""
    text = z.read(LABELS_PATH).decode("utf-8", "replace")
    out = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 4:
            continue
        fname = row[0]
        events = []
        for k in range(1, len(row) - 2, 3):
            try:
                start, end = int(row[k]), int(row[k + 1])
            except ValueError:
                continue
            events.append((start, end, row[k + 2]))
        out[fname] = events
    return out


def frame_counts(z) -> dict:
    """Count data rows in each CSV, with an on-disk cache."""
    ensure_dirs()
    cache_path = CACHE / "frame_counts.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    counts = {}
    for info in z.infolist():
        name = info.filename
        if not (name.startswith(DATA_PREFIX) and name.endswith(".csv")):
            continue
        n_newlines = 0
        with z.open(name) as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                n_newlines += chunk.count(b"\n")
        counts[Path(name).name] = max(0, n_newlines - 1)

    cache_path.write_text(json.dumps(counts, indent=2, sort_keys=True), encoding="utf-8")
    return counts


def split_by_recording(files, seed: int = SEED) -> dict:
    """Deterministic recording-level train/val/test assignment."""
    ordered = sorted(files)
    random.Random(seed).shuffle(ordered)
    n = len(ordered)
    out = {}
    for i, fname in enumerate(ordered):
        if i < int(0.70 * n):
            out[fname] = "train"
        elif i < int(0.85 * n):
            out[fname] = "val"
        else:
            out[fname] = "test"
    return out


def session_params(filename: str, seed: int = SEED) -> tuple:
    """Deterministic synthetic ambient/gain parameters for one source recording."""
    rng = random.Random(f"{seed}:{filename}")
    ambient = rng.gauss(AMBIENT_MEAN_C, AMBIENT_STD_C)
    ambient = min(AMBIENT_MAX_C, max(AMBIENT_MIN_C, ambient))
    gain = rng.uniform(GAIN_MIN, GAIN_MAX)
    return round(ambient, 4), round(gain, 6)


def parse_filename(filename: str) -> dict:
    """Extract scene/lighting from the original naming convention."""
    stem = filename[:-4] if filename.endswith(".csv") else filename
    parts = stem.split("_")
    date = parts[0] if len(parts) > 0 else ""
    clock = parts[1] if len(parts) > 1 else ""
    sensor = parts[2] if len(parts) > 2 else ""
    scene = parts[3] if len(parts) > 3 else ""
    lighting = parts[4] if len(parts) > 4 else ""
    heat = parts[5] if len(parts) > 5 else ""
    return {
        "date": date,
        "clock": clock,
        "sensor": sensor,
        "scene": scene,
        "lighting": lighting,
        "heat_source": heat,
    }


def session_id(filename: str) -> str:
    p = parse_filename(filename)
    return f"{p['date']}_{p['scene']}_{p['lighting']}"
