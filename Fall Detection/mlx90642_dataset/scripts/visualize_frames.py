"""Generate representative thermal-frame visualizations for every class."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CLASSES, DATA, FIGURES, GENERATED, PIXEL_COLS, TARGET_COLS, TARGET_ROWS  # noqa: E402


def load_seq(meta_row):
    p = DATA / meta_row["class"] / f"{meta_row['sequence_id']}.csv"
    df = pd.read_csv(p)
    return df[PIXEL_COLS].to_numpy().reshape(-1, TARGET_ROWS, TARGET_COLS)


def pick_indices(meta_row, n):
    cls = meta_row["class"]
    es = int(meta_row["event_start_frame"])
    ee = int(meta_row["event_end_frame"])
    if cls == "falling":
        return [max(0, es), min(n - 1, ee), 0, n - 1]
    if cls == "falled":
        return [0, min(n - 1, 4), min(n - 1, 12), n - 1]
    if cls in ("sitdown", "lying"):
        return [max(0, es), min(n - 1, ee), 0, n - 1]
    return [0, n // 3, (2 * n) // 3, n - 1]


def main():
    meta = pd.read_csv(GENERATED / "metadata.csv")
    feat = pd.read_csv(GENERATED / "features.csv")
    FIGURES.mkdir(parents=True, exist_ok=True)

    # One representative test sequence per class.
    chosen = meta[meta["split"] == "test"].groupby("class", sort=False).head(1)

    fig, axes = plt.subplots(2, 4, figsize=(16, 8))
    vmin = float(feat["min_c"].min())
    vmax = float(feat["max_c"].max())
    for ax, cls in zip(axes.ravel(), CLASSES):
        row = chosen[chosen["class"] == cls].iloc[0]
        frames = load_seq(row)
        idx = pick_indices(row, len(frames))[1]
        img = frames[idx]
        im = ax.imshow(img, cmap="inferno", vmin=vmin, vmax=vmax, aspect="auto")
        ax.set_title(f"{cls}\n{row['sequence_id']} frame {idx}")
        ax.set_xlabel("col (24)")
        ax.set_ylabel("row (32)")
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle("Representative synthetic MLX90642-style frames (32 rows × 24 cols)", fontsize=14)
    fig.colorbar(im, ax=axes.ravel().tolist(), fraction=0.02, pad=0.02, label="temperature (deg C)")
    fig.tight_layout()
    fig.savefig(FIGURES / "class_overview.png", dpi=160)
    plt.close(fig)

    # Four-frame strips per class.
    for cls in CLASSES:
        row = chosen[chosen["class"] == cls].iloc[0]
        frames = load_seq(row)
        idxs = pick_indices(row, len(frames))
        f, axs = plt.subplots(1, 4, figsize=(12, 3.2))
        for ax, i in zip(axs, idxs):
            ax.imshow(frames[i], cmap="inferno", aspect="auto")
            ax.set_title(f"frame {i}")
            ax.set_xticks([])
            ax.set_yticks([])
        f.suptitle(f"{cls} — {row['sequence_id']} (synthetic prototype)")
        f.tight_layout()
        f.savefig(FIGURES / f"strip_{cls}.png", dpi=150)
        plt.close(f)

    print(f"wrote visualizations to {FIGURES}")


if __name__ == "__main__":
    main()
