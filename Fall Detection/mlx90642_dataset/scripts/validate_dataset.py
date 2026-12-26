"""Structural and leakage validation for the generated dataset."""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLASSES, DATA, GENERATED, N_PIXELS, ORIGIN, PIXEL_COLS  # noqa: E402

EXPECTED_HEADER_TAIL = PIXEL_COLS


def main():
    errors = []
    warnings = []
    meta = pd.read_csv(GENERATED / "metadata.csv")
    labels = pd.read_csv(GENERATED / "labels.csv")
    features = pd.read_csv(GENERATED / "features.csv")

    if len(meta) != 504:
        errors.append(f"expected 504 sequences, got {len(meta)}")

    class_counts = Counter(meta["class"])
    for c in CLASSES:
        if class_counts[c] != 72:
            errors.append(f"class {c}: expected 72, got {class_counts[c]}")
        if not (DATA / c).is_dir():
            errors.append(f"missing directory data/{c}")

    split_counts = Counter(meta["split"])
    if set(split_counts) != {"train", "val", "test"}:
        errors.append(f"unexpected splits: {split_counts}")

    # Recording-level leakage check.
    file_splits = defaultdict(set)
    for _, r in meta.iterrows():
        file_splits[r["source_file"]].add(r["split"])
    leaking = {f: s for f, s in file_splits.items() if len(s) > 1}
    if leaking:
        errors.append(f"source files present in multiple splits: {leaking}")

    # Exact-duplicate frame-sequence check across splits.
    hashes = defaultdict(list)
    checked = 0
    for _, r in meta.iterrows():
        p = DATA / r["class"] / f"{r['sequence_id']}.csv"
        if not p.exists():
            errors.append(f"missing sequence file {p}")
            continue
        df = pd.read_csv(p)
        if list(df.columns[-N_PIXELS:]) != EXPECTED_HEADER_TAIL:
            errors.append(f"{p.name}: pixel header mismatch")
        if len(df) != int(r["n_frames"]):
            errors.append(f"{p.name}: frame count {len(df)} != metadata {r['n_frames']}")
        if df["origin"].iloc[0] != ORIGIN:
            errors.append(f"{p.name}: wrong origin {df['origin'].iloc[0]}")
        vals = df[PIXEL_COLS].to_numpy()
        if not vals.shape == (len(df), N_PIXELS):
            errors.append(f"{p.name}: unexpected value shape {vals.shape}")
        if not (vals >= -40).all() or not (vals <= 260).all():
            errors.append(f"{p.name}: temperature out of range")
        if not pd.Series(vals.ravel()).notna().all():
            errors.append(f"{p.name}: NaN values present")
        h = hashlib.sha256(vals.tobytes()).hexdigest()
        hashes[h].append((r["sequence_id"], r["split"]))
        checked += 1

    duplicate_groups = [v for v in hashes.values() if len(v) > 1]
    cross_split_dupes = [g for g in duplicate_groups if len({x[1] for x in g}) > 1]
    if cross_split_dupes:
        errors.append(f"cross-split duplicate sequences: {cross_split_dupes[:5]}")

    # Label sanity.
    for _, r in labels.iterrows():
        if not (0 <= r["event_start_frame"] <= r["event_end_frame"] < r["n_frames"]):
            errors.append(f"{r['sequence_id']}: invalid event indices")

    # Feature sanity.
    if len(features) != int(meta["n_frames"].sum()):
        errors.append("feature row count does not match total frames")
    if features["class"].nunique() != len(CLASSES):
        errors.append("features missing classes")

    report = {
        "ok": len(errors) == 0,
        "sequences_checked": checked,
        "total_frames": int(meta["n_frames"].sum()),
        "class_counts": dict(class_counts),
        "split_counts": dict(split_counts),
        "source_files": len(file_splits),
        "exact_duplicate_groups": len(duplicate_groups),
        "cross_split_duplicate_groups": len(cross_split_dupes),
        "errors": errors,
        "warnings": warnings,
    }
    out = GENERATED / "reports" / "validation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
