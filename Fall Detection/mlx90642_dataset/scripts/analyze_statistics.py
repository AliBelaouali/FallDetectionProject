"""Statistical comparison of FALL vs NORMAL frames and per-class summaries."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GENERATED, REPORTS_GEN  # noqa: E402

FEATURES = [
    "mean_c",
    "max_c",
    "min_c",
    "std_c",
    "hot_area",
    "hot_area_ratio",
    "centroid_x",
    "centroid_y",
    "bbox_w",
    "bbox_h",
    "aspect",
    "frame_diff_mean_c",
    "frame_diff_max_c",
    "centroid_displacement",
    "temporal_var_5",
]


def main():
    df = pd.read_csv(GENERATED / "features.csv")
    REPORTS_GEN.mkdir(parents=True, exist_ok=True)

    per_class = df.groupby("class")[FEATURES].agg(["mean", "std", "min", "max"]).T
    per_class.to_csv(REPORTS_GEN / "class_feature_summary.csv")

    y = (df["binary_label"] == "FALL").astype(int)
    rows = []
    for name in FEATURES:
        x = df[name].replace([np.inf, -np.inf], np.nan).fillna(0.0)
        fall = x[y == 1]
        normal = x[y == 0]
        mean_f, mean_n = float(fall.mean()), float(normal.mean())
        std_f, std_n = float(fall.std()), float(normal.std())
        pooled = np.sqrt((std_f**2 + std_n**2) / 2.0) or 1.0
        try:
            auc = float(roc_auc_score(y, x))
        except ValueError:
            auc = 0.5
        rows.append(
            {
                "feature": name,
                "fall_mean": round(mean_f, 4),
                "normal_mean": round(mean_n, 4),
                "fall_std": round(std_f, 4),
                "normal_std": round(std_n, 4),
                "cohens_d": round((mean_f - mean_n) / pooled, 4),
                "frame_level_auc": round(auc, 4),
            }
        )
    cmp = pd.DataFrame(rows).sort_values("frame_level_auc", ascending=False)
    cmp.to_csv(REPORTS_GEN / "fall_vs_normal.csv", index=False)

    top = cmp.head(6)["feature"].tolist()
    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    for ax, name in zip(axes.ravel(), top):
        df.boxplot(column=name, by="binary_label", ax=ax, grid=False)
        ax.set_title(name)
        ax.set_xlabel("")
        ax.set_ylabel(name)
        ax.get_figure().suptitle("")
    fig.suptitle("Top frame-level FALL vs NORMAL separators (descriptive only)", y=1.01)
    fig.tight_layout()
    fig.savefig(GENERATED / "figures" / "fall_normal_boxplots.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    notes = [
        "# Statistical comparison notes",
        "",
        "All values are from **synthetic domain-adapted** frames, not real MLX90642 measurements.",
        "",
        "## Key observations",
        "",
    ]
    for _, r in cmp.head(8).iterrows():
        notes.append(
            f"- `{r['feature']}`: FALL mean {r['fall_mean']}, NORMAL mean {r['normal_mean']}, "
            f"Cohen's d {r['cohens_d']}, frame-level AUC {r['frame_level_auc']}."
        )
    notes += [
        "",
        "Frame-level AUC is descriptive and optimistic because adjacent frames are correlated. "
        "Sequence-level evaluation with recording-level splits is in `baseline_metrics.json`.",
        "",
        "No single feature is sufficient. The temporal transition features "
        "(`frame_diff_mean_c`, `centroid_displacement`, `temporal_var_5`) and shape features "
        "(`aspect`, `bbox_h`, `hot_area`) must be interpreted together over a sequence.",
    ]
    (REPORTS_GEN / "statistical_notes.md").write_text("\n".join(notes) + "\n", encoding="utf-8")
    print(cmp.to_string(index=False))


if __name__ == "__main__":
    main()
