"""Sequence-level RandomForest baseline and evaluation (pipeline sanity check only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GENERATED, REPORTS_GEN  # noqa: E402

BASE_FEATURES = [
    "mean_c",
    "std_c",
    "hot_area",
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


def build_sequence_table():
    feat = pd.read_csv(GENERATED / "features.csv")
    meta = pd.read_csv(GENERATED / "metadata.csv").set_index("sequence_id")

    agg = feat.groupby("sequence_id")[BASE_FEATURES].agg(["mean", "std", "min", "max"])
    agg.columns = [f"agg_{a}_{b}" for a, b in agg.columns]

    # Event / pre / post phase summaries.
    phase_rows = []
    for phase, prefix in ((0, "pre"), (1, "event"), (2, "post")):
        sub = feat[feat["transition_phase"] == phase]
        g = sub.groupby("sequence_id")[BASE_FEATURES].mean().add_prefix(f"{prefix}_")
        phase_rows.append(g)
    phases = pd.concat(phase_rows, axis=1)

    deltas = {}
    for col in ["centroid_y", "aspect", "hot_area", "bbox_h", "frame_diff_mean_c"]:
        pre = phases[f"pre_{col}"]
        event = phases[f"event_{col}"]
        post = phases[f"post_{col}"]
        deltas[f"delta_pre_event_{col}"] = event - pre
        deltas[f"delta_event_post_{col}"] = post - event
        deltas[f"delta_pre_post_{col}"] = post - pre
    delta_df = pd.DataFrame(deltas)

    m = meta[["binary_label", "class", "split", "n_frames", "event_start_frame", "event_end_frame"]].copy()
    m["transition_duration_s"] = (m["event_end_frame"] - m["event_start_frame"]) / 8.0
    m["pre_context_s"] = m["event_start_frame"] / 8.0
    m["post_context_s"] = (m["n_frames"] - 1 - m["event_end_frame"]) / 8.0

    X = pd.concat([agg, phases, delta_df], axis=1)
    X = X.join(m)
    X = X.fillna(0.0)
    return X


def main():
    REPORTS_GEN.mkdir(parents=True, exist_ok=True)
    full = build_sequence_table()

    feature_cols = [c for c in full.columns if c not in {"binary_label", "class", "split"}]
    train = full[full["split"] == "train"]
    val = full[full["split"] == "val"]
    test = full[full["split"] == "test"]

    clf = RandomForestClassifier(
        n_estimators=400,
        min_samples_leaf=2,
        max_features="sqrt",
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(train[feature_cols], train["binary_label"])

    for name, part in (("val", val), ("test", test)):
        pred = clf.predict(part[feature_cols])
        y = part["binary_label"]
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=["NORMAL", "FALL"]).ravel()
        metrics = {
            "split": name,
            "accuracy": round(float(accuracy_score(y, pred)), 4),
            "fall_recall": round(float(recall_score(y, pred, pos_label="FALL")), 4),
            "specificity": round(float(tn / (tn + fp)), 4),
            "fall_precision": round(float(precision_score(y, pred, pos_label="FALL")), 4),
            "fall_f1": round(float(f1_score(y, pred, pos_label="FALL")), 4),
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
            "false_alarm_rate_per_sequence": round(float(fp / max(1, tn + fp)), 4),
        }
        (REPORTS_GEN / f"baseline_metrics_{name}.json").write_text(
            json.dumps(metrics, indent=2), encoding="utf-8"
        )
        print(name, json.dumps(metrics))

        fig, ax = plt.subplots(figsize=(4.5, 4))
        cm = np.array([[tn, fp], [fn, tp]])
        ax.imshow(cm, cmap="Blues")
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xticklabels(["NORMAL", "FALL"])
        ax.set_yticklabels(["NORMAL", "FALL"])
        ax.set_xlabel("predicted")
        ax.set_ylabel("true")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=14)
        ax.set_title(f"RandomForest confusion matrix — {name} (synthetic data)")
        fig.tight_layout()
        fig.savefig(GENERATED / "figures" / f"confusion_{name}.png", dpi=150)
        plt.close(fig)

    importances = pd.Series(clf.feature_importances_, index=feature_cols).sort_values(ascending=False)
    importances.head(25).to_csv(REPORTS_GEN / "baseline_feature_importance.csv", header=["importance"])


if __name__ == "__main__":
    main()
