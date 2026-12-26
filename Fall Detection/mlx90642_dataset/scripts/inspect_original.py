"""Reproduce the original FIR dataset inspection without modifying the ZIP."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import statistics
import sys
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA_PREFIX, ZIP_PATH, frame_counts, read_labels  # noqa: E402


def timing_stats(z, filenames):
    out = {}
    for fname in filenames:
        with z.open(DATA_PREFIX + fname) as f:
            r = csv.reader(io.TextIOWrapper(f))
            next(r)
            rows = [next(r) for _ in range(200)]
        ts = [dt.datetime.strptime(x[0], "%Y-%m-%d %H:%M:%S.%f") for x in rows]
        deltas = [(ts[i + 1] - ts[i]).total_seconds() for i in range(len(ts) - 1)]
        vals = np.array([[float(v) for v in x[2:770]] for x in rows])
        out[fname] = {
            "frames_sampled": len(rows),
            "median_dt_s": round(statistics.median(deltas), 5),
            "min_dt_s": round(min(deltas), 5),
            "max_dt_s": round(max(deltas), 5),
            "temp_min_c": round(float(vals.min()), 3),
            "temp_max_c": round(float(vals.max()), 3),
            "temp_mean_c": round(float(vals.mean()), 3),
            "temp_std_c": round(float(vals.std()), 3),
        }
    return out


def main():
    with zipfile.ZipFile(ZIP_PATH) as z:
        labels = read_labels(z)
        counts = frame_counts(z)
        label_counts = Counter()
        intervals = 0
        for events in labels.values():
            for _, _, lab in events:
                label_counts[lab] += 1
                intervals += 1
        sample_files = sorted(counts)[:3]
        report = {
            "zip_size_bytes": ZIP_PATH.stat().st_size,
            "zip_entries": len(z.infolist()),
            "thermal_csv_files": len(counts),
            "total_frames": sum(counts.values()),
            "label_records": len(labels),
            "labeled_intervals": intervals,
            "label_counts": dict(sorted(label_counts.items())),
            "sampled_timing_and_temperature": timing_stats(z, sample_files),
            "readme_sensor_models": [
                "MLX90640-BAA",
                "HTPA 32x32d L2.1",
                "Raspberry Pi Camera Module v2",
            ],
            "csv_data_sensor_present": "mlx90640",
            "note": "Only MLX90640 CSV frames are present in this archive.",
        }

    out = Path(__file__).resolve().parents[1] / "reports" / "original_inspection.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
