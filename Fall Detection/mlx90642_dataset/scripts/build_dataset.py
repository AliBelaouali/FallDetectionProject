"""Build the synthetic MLX90642-style prototype dataset from the FIR archive.

Never writes to the source ZIP. All outputs go to generated/.
"""

from __future__ import annotations

import csv
import json
import random
import sys
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BINARY_BY_CLASS,
    CLASSES,
    DATA,
    DATA_PREFIX,
    GENERATED,
    LABEL_MAP,
    N_PIXELS,
    NOISE_SIGMA_C,
    ORIGIN,
    PIXEL_COLS,
    QUANT_STEP_C,
    ROOT,
    SEED,
    TARGET_FPS,
    ZIP_PATH,
    ensure_dirs,
    frame_counts,
    parse_filename,
    read_labels,
    session_id,
    session_params,
    split_by_recording,
)

N_PER_SPLIT = 24
SPLITS = ["train", "val", "test"]

MIN_DURATION = {
    "falling": 12,
    "falled": 8,
    "walking": 12,
    "sitting": 12,
    "sitdown": 10,
    "lying": 16,
    "sleeping": 16,
}


def make_window(cls, start, end, n_frames, rng):
    """Return (source_indices, pad_left, pad_right, event_start_rel, event_end_rel)."""
    start = max(0, int(start))
    end = min(n_frames - 1, int(end))

    if cls == "falling":
        raw_a, raw_b, anchor = start - 8, end + 8, end
        target_len = min(96, max(32, raw_b - raw_a))
    elif cls in ("sitdown", "lying"):
        raw_a, raw_b, anchor = start - 6, end + 6, end
        target_len = min(96, max(32, raw_b - raw_a))
    elif cls == "falled":
        raw_a, raw_b, anchor = start, start + 32, start
        target_len = 32
    else:
        span = end - start
        if span >= 32:
            off = rng.randint(0, span - 32)
            raw_a, raw_b = start + off, start + off + 32
        else:
            raw_a, raw_b = start, end
        anchor, target_len = raw_a, 32

    if raw_b - raw_a > target_len:
        left = int((target_len - 1) * 0.75) if cls in ("falling", "sitdown", "lying") else target_len // 2
        raw_a = anchor - left
        raw_b = raw_a + target_len

    pad_left = 0
    pad_right = 0
    a = raw_a
    b = raw_b
    if a < 0:
        pad_left = -a
        a = 0
    if b > n_frames:
        pad_right = b - n_frames
        b = n_frames

    idx = list(range(a, b))
    idx = [idx[0]] * pad_left + idx + [idx[-1]] * pad_right
    if len(idx) < target_len:
        idx += [idx[-1]] * (target_len - len(idx))
    idx = idx[:target_len]

    event_start_rel = pad_left + (start - a)
    event_end_rel = pad_left + (end - a)
    event_start_rel = max(0, min(target_len - 1, event_start_rel))
    event_end_rel = max(event_start_rel, min(target_len - 1, event_end_rel))

    return idx, pad_left, pad_right, event_start_rel, event_end_rel


def adapt_frame(values, src_bg, ambient, gain, rng):
    """Apply the documented synthetic MLX90642-style adaptation to one frame."""
    frame = np.asarray(values, dtype=np.float64).reshape(24, 32).T
    frame = (frame - src_bg) * gain + ambient
    frame += rng.normal(0.0, NOISE_SIGMA_C, size=(32, 24))
    frame = np.round(frame / QUANT_STEP_C) * QUANT_STEP_C
    frame = np.clip(frame, -40.0, 260.0)
    return np.round(frame.reshape(N_PIXELS), 2)


def read_wanted_frames(z, filename, wanted):
    full_name = DATA_PREFIX + filename
    wanted_set = set(wanted)
    out = {}
    with z.open(full_name) as f:
        f.readline()  # header
        for i, line in enumerate(f):
            if i not in wanted_set:
                continue
            parts = line.rstrip(b"\r\n").split(b",")
            if len(parts) < 2 + N_PIXELS:
                raise ValueError(f"{filename} frame {i}: expected {N_PIXELS} pixels, got {len(parts)-2}")
            out[i] = np.fromiter((float(p) for p in parts[2 : 2 + N_PIXELS]), dtype=np.float64, count=N_PIXELS)
    return out


def main():
    ensure_dirs()
    with zipfile.ZipFile(ZIP_PATH) as z:
        labels = read_labels(z)
        counts = frame_counts(z)
        splits = split_by_recording(labels.keys(), SEED)

        # Build candidate pools per (class, split).
        pools = defaultdict(list)
        for fname, events in labels.items():
            n = counts[fname]
            for ev_idx, (start, end, orig_label) in enumerate(events):
                cls = LABEL_MAP.get(orig_label)
                if cls is None:
                    continue
                start = max(0, start)
                end = min(n - 1, end)
                if end <= start:
                    continue
                pools[(cls, splits[fname])].append((fname, ev_idx, start, end, orig_label))

        plans = []
        for cls in CLASSES:
            for split in SPLITS:
                pool = pools[(cls, split)]
                rng = random.Random(f"{SEED}:select:{cls}:{split}")
                preferred = [e for e in pool if e[3] - e[2] >= MIN_DURATION[cls]]
                rng.shuffle(preferred)
                chosen = preferred[:N_PER_SPLIT]
                if len(chosen) < N_PER_SPLIT:
                    rest = [e for e in pool if e not in chosen]
                    rng.shuffle(rest)
                    chosen += rest[: N_PER_SPLIT - len(chosen)]
                if len(chosen) < N_PER_SPLIT:
                    raise RuntimeError(f"Not enough {cls}/{split} events: {len(chosen)}")
                for i, (fname, ev_idx, start, end, orig_label) in enumerate(chosen):
                    seq_id = f"{cls}_{split}_{i:03d}"
                    wrng = random.Random(f"{SEED}:window:{seq_id}")
                    idx, pad_l, pad_r, ev_s, ev_e = make_window(cls, start, end, counts[fname], wrng)
                    ambient, gain = session_params(fname, SEED)
                    plans.append(
                        {
                            "sequence_id": seq_id,
                            "recording_id": seq_id,
                            "class": cls,
                            "binary_label": BINARY_BY_CLASS[cls],
                            "split": split,
                            "session_id": session_id(fname),
                            "source_file": fname,
                            "source_original_label": orig_label,
                            "source_start_frame": start,
                            "source_end_frame": end,
                            "event_start_frame": ev_s,
                            "event_end_frame": ev_e,
                            "ground_contact_frame": ev_e,
                            "pad_left": pad_l,
                            "pad_right": pad_r,
                            "target_ambient_c": ambient,
                            "contrast_gain": gain,
                            "indices": idx,
                            "ev_idx": ev_idx,
                        }
                    )

        # Read only the source frames we need, including 8 background frames per file.
        wanted_by_file = defaultdict(set)
        for plan in plans:
            wanted_by_file[plan["source_file"]].update(plan["indices"])
            wanted_by_file[plan["source_file"]].update(range(min(8, counts[plan["source_file"]])))

        frames_by_file = {}
        print(f"Reading {len(wanted_by_file)} source recordings...")
        for fname in sorted(wanted_by_file):
            frames_by_file[fname] = read_wanted_frames(z, fname, wanted_by_file[fname])

    seq_header = [
        "recording_id",
        "sequence_id",
        "session_id",
        "source_file",
        "scene",
        "lighting",
        "heat_source",
        "frame_index",
        "timestamp_s",
        "activity_label",
        "binary_label",
        "origin",
        "source_frame_index",
    ] + PIXEL_COLS

    meta_rows = []
    label_rows = []

    for plan in plans:
        fname = plan["source_file"]
        cond = parse_filename(fname)
        src_frames = frames_by_file[fname]
        bg_vals = [src_frames[i] for i in range(min(8, counts[fname])) if i in src_frames]
        src_bg = float(np.median(np.stack(bg_vals))) if bg_vals else 26.0
        ambient, gain = plan["target_ambient_c"], plan["contrast_gain"]
        noise_rng = np.random.default_rng(zlib.crc32(plan["sequence_id"].encode("utf-8")))

        out_path = DATA / plan["class"] / f"{plan['sequence_id']}.csv"
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(seq_header)
            for j, src_idx in enumerate(plan["indices"]):
                adapted = adapt_frame(src_frames[src_idx], src_bg, ambient, gain, noise_rng)
                writer.writerow(
                    [
                        plan["recording_id"],
                        plan["sequence_id"],
                        plan["session_id"],
                        fname,
                        cond["scene"],
                        cond["lighting"],
                        cond["heat_source"],
                        j,
                        round(j / TARGET_FPS, 4),
                        plan["class"],
                        plan["binary_label"],
                        ORIGIN,
                        src_idx,
                    ]
                    + [f"{v:.2f}" for v in adapted]
                )

        meta_rows.append(
            {
                "sequence_id": plan["sequence_id"],
                "recording_id": plan["recording_id"],
                "class": plan["class"],
                "binary_label": plan["binary_label"],
                "split": plan["split"],
                "session_id": plan["session_id"],
                "source_file": fname,
                "source_original_label": plan["source_original_label"],
                "source_start_frame": plan["source_start_frame"],
                "source_end_frame": plan["source_end_frame"],
                "source_ev_idx": plan["ev_idx"],
                "n_frames": len(plan["indices"]),
                "event_start_frame": plan["event_start_frame"],
                "event_end_frame": plan["event_end_frame"],
                "ground_contact_frame": plan["ground_contact_frame"],
                "pad_left": plan["pad_left"],
                "pad_right": plan["pad_right"],
                "target_ambient_c": ambient,
                "contrast_gain": gain,
                "source_background_c": round(src_bg, 3),
                "origin": ORIGIN,
            }
        )
        label_rows.append(
            {
                "sequence_id": plan["sequence_id"],
                "split": plan["split"],
                "class": plan["class"],
                "binary_label": plan["binary_label"],
                "source_file": fname,
                "source_original_label": plan["source_original_label"],
                "source_start_frame": plan["source_start_frame"],
                "source_end_frame": plan["source_end_frame"],
                "event_start_frame": plan["event_start_frame"],
                "event_end_frame": plan["event_end_frame"],
                "ground_contact_frame": plan["ground_contact_frame"],
                "n_frames": len(plan["indices"]),
                "annotation_note": "ground_contact = first ground frame; falling end is exclusive boundary in source",
            }
        )

    with (GENERATED / "metadata.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(meta_rows[0].keys()))
        w.writeheader()
        w.writerows(meta_rows)

    with (GENERATED / "labels.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(label_rows[0].keys()))
        w.writeheader()
        w.writerows(label_rows)

    # Canonical files live at the dataset root; generated/ keeps build artefacts.
    shutil.copyfile(GENERATED / "metadata.csv", ROOT / "metadata.csv")
    shutil.copyfile(GENERATED / "labels.csv", ROOT / "labels.csv")

    summary = {
        "zip": str(ZIP_PATH),
        "origin": ORIGIN,
        "seed": SEED,
        "sequences": len(plans),
        "frames": sum(len(p["indices"]) for p in plans),
        "per_class": {c: sum(1 for p in plans if p["class"] == c) for c in CLASSES},
        "per_split": {s: sum(1 for p in plans if p["split"] == s) for s in SPLITS},
    }
    (GENERATED / "build_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
