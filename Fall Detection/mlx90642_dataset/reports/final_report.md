# Final Report — MLX90642 Thermal Fall-Detection Prototype Dataset

## 1. Objective

Build a scientifically defensible thermal dataset and processing pipeline for an elderly fall-detection prototype based on the **M5Stack AtomS3R (ESP32-S3)** and **MLX90642 32×24 thermal sensor**, using the provided FIR-Image-Action Dataset as a reference.

The work was required to preserve the original dataset, avoid false sensor claims, distinguish falls from normal activities, and expose every transformation.

---

## 2. Original dataset inspection

The provided ZIP was inspected without modification.

Key findings:

- Archive: 2.14 GB, 324 entries, upstream repo `noahzhy/FIR-Image-Action-Dataset`.
- Although the README lists MLX90640, HTPA32 and Raspberry Pi camera streams, the CSV data in this archive contains **only 126 MLX90640-BAA recordings**.
- Total frames: **228,665**.
- Labels: **126 records / 3,302 annotated intervals**.
- CSV frame layout: `Time`, `RT`, `P000`…`P767`; °C, 2-decimal rounded.
- Native array shape: 24 rows × 32 columns.
- Measured logging interval median: ~0.128 s ≈ **7.8 fps**, not exactly 8 fps.
- Sensor: ceiling centre, 2355 mm height, 110° × 75° FOV.
- Conditions: two indoor scenes; lighting mostly `light`; no dark recordings.
- Original label counts include `walk` 838, `standup` 833, `falling` 406, `sitdown` 282, `sit` 253, `lying` 226, `falled` 224 and `sleeping` 179.
- Annotation caveats: one-frame overlaps, off-by-one ends in 13 files, no subject IDs or calibration metadata.

See `original_dataset_analysis.md` and `original_inspection.json`.

---

## 3. Compatibility assessment

| Aspect | Verdict |
|---|---|
| Pixel count | Compatible: both 768 pixels |
| Spatial layout | Axis convention only: transpose 24×32 → 32×24; no interpolation |
| FOV | Compatible only for MLX90642 110°×75° variant |
| Temperature units | Both °C, but different calibration chains |
| Frame rate | Original ~7.8 fps; target 8 Hz is a reasonable approximation |
| Noise / bad pixels | Device-specific; cannot be reproduced |
| Mounting | Original ceiling 2.355 m; target wall mount — not geometrically equivalent |
| Measurement equivalence | **Not valid** |

Conclusion: the original data cannot be converted into real MLX90642 measurements. It can only serve as source motion trajectories for a clearly labelled synthetic prototype.

See `compatibility_assessment.md`.

---

## 4. Adaptation pipeline

The generated data is explicitly marked:

```text
SYNTHETIC_MLX90642_ADAPTED_FROM_MLX90640
```

Transformations applied:

1. Parse original annotations and map to seven target classes.
2. Split by source recording: 70% train / 15% val / 15% test.
3. Select 24 events per class per split, deterministically.
4. Build windows:
   - falling: context before fall + transition + ground contact context
   - falled: from ground contact onward
   - sitdown / lying: transition with contact frame
   - walking / sitting / sleeping: 32-frame windows inside annotated segments
5. Transpose frames to 32 rows × 24 columns.
6. Apply deterministic per-session ambient offset and contrast gain.
7. Add small synthetic Gaussian noise (σ = 0.035 °C).
8. Quantise to MLX90642-style 0.02 °C steps and clip to [-40, 260] °C.
9. Store full provenance and event markers.

No spatial resizing or interpolation was used. The source ZIP was never modified.

See `adaptation_pipeline.md`.

---

## 5. Dataset produced

| Property | Value |
|---|---|
| Sequences | 504 |
| Frames | 22,241 |
| Classes | falling, falled, walking, sitting, sitdown, lying, sleeping |
| Sequences per class | 72 |
| Train / val / test | 168 / 168 / 168 |
| Source recordings used | 107 |
| Recording-level split leakage | 0 |
| Exact duplicate sequences | 0 |
| Pixel shape | 32 rows × 24 cols = 768 values |
| Timestamp | `frame_index / 8.0` seconds |

Validation passed: `generated/reports/validation.json`.

---

## 6. Visualizations

Generated figures:

- `generated/figures/class_overview.png`
- `generated/figures/strip_falling.png`
- `generated/figures/strip_falled.png`
- `generated/figures/strip_walking.png`
- `generated/figures/strip_sitting.png`
- `generated/figures/strip_sitdown.png`
- `generated/figures/strip_lying.png`
- `generated/figures/strip_sleeping.png`
- `generated/figures/fall_normal_boxplots.png`
- `generated/figures/confusion_val.png`
- `generated/figures/confusion_test.png`

---

## 7. Statistical findings

Frame-level comparison of FALL vs NORMAL showed weak single-feature separation:

- Best frame-level AUC values were around **0.51–0.54**.
- Features such as `frame_diff_mean_c`, `centroid_displacement`, `bbox_w`, `bbox_h` and `aspect` carried modest signal.
- Static temperature and hot-area thresholds alone were not sufficient.

This supports the project’s sequence-based approach: the important information is **the transition from upright to horizontal**, not a single posture or temperature value.

See `generated/reports/fall_vs_normal.csv` and `statistical_notes.md`.

---

## 8. Baseline model

A sequence-level RandomForest was trained on aggregated features with recording-level splits.

| Split | Accuracy | Fall recall | Specificity | Fall precision | F1 | TN | FP | FN | TP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| val | 0.8988 | 0.6875 | 0.9833 | 0.9429 | 0.7952 | 118 | 2 | 15 | 33 |
| test | 0.9286 | 0.7708 | 0.9917 | 0.9737 | 0.8605 | 119 | 1 | 11 | 37 |

Interpretation:

- The pipeline and features are usable for model development.
- The model is conservative in the sense of high specificity, but fall recall is not high enough for deployment.
- These results are from synthetic data and must not be interpreted as real-world reliability.

---

## 9. Approach comparison

| Approach | Strengths | Weaknesses | Fit for this project |
|---|---|---|---|
| RandomForest / XGBoost on features | Simple, robust with small data, explainable, easy MCU deployment | Needs good handcrafted features; limited spatial reasoning | **Best near-term baseline** |
| 1D CNN / LSTM on feature sequences | Learns temporal transition patterns; distinguishes slow lying from falls | Needs more real data; higher compute | Promising after real campaign |
| Hybrid spatial-temporal CNN | Uses 32×24 structure plus time; highest potential | Too heavy for ESP32 unless quantised; synthetic data insufficient | Future research path |
| Fixed rules / state machine | Already running on AtomS3R; transparent; low cost | Hard to tune; brittle across rooms | Useful interim prototype only |

Recommended path: keep the current on-device state machine for exhibition, use this dataset to prototype features, then collect real MLX90642 data and move to a compact feature-based model or quantised temporal model.

---

## 10. Reliability and limitations

### What is reliable

- Dataset structure, schemas, provenance and reproducibility.
- Recording-level split discipline.
- Feature extraction and validation logic.
- Demonstration that temporal information is necessary.
- Clear separation between transformed/synthetic data and real measurements.

### What is not established

- Real MLX90642 measurement behaviour.
- Generalisation to wall mounting.
- Performance across subjects, clothing, room temperatures and FOV variants.
- False-alarm rate in a real home.
- Clinical or safety certification.

### Key assumptions

- Target MLX90642 uses the 110° × 75° FOV variant.
- Target sampling is 8 Hz.
- Small ambient/gain variation is a plausible simulation of room and calibration differences.
- Original human motion trajectories are informative despite sensor differences.

All of these assumptions require validation with real hardware.

---

## 11. Required next step

Execute the real-data collection protocol in the dataset README:

- supervised padded falls only,
- 30+ participants,
- 3 sessions each,
- 7 classes, 5 repetitions,
- fixed mounting,
- raw `To` and `Ta` logged,
- blackbody calibration,
- participant/session-level splits,
- explicit ground-contact annotations.

Only after that campaign can a deployed fall-detection model be evaluated with meaningful recall, specificity and false-alarm claims.

---

## 12. Final statement

This deliverable is a **scientifically documented synthetic prototype dataset and processing pipeline**, not a validated medical or safety device. It is suitable for developing and testing the data path from MLX90642-style numeric frames to fall/normal classification, but real-world reliability remains unproven until real MLX90642 measurements are collected.
