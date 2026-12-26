# Original FIR-Image-Action Dataset — Inspection Report

## Provenance

- Source ZIP: `C:\Users\HP\OneDrive\Desktop\IOT\DetectionDesChutes\FIR-Image-Action-Dataset.zip`
- ZIP size: 2,142,975,540 bytes (~2.0 GiB), 324 entries.
- Upstream repository recorded in `.git/config`: `https://github.com/noahzhy/FIR-Image-Action-Dataset.git`
- The original ZIP and its contents were not modified. All new work is written to `mlx90642_dataset/`.

## What is actually inside this ZIP

| Item | Count | Notes |
|---|---:|---|
| Thermal CSV recordings | 126 | All are `mlx90640_...csv` files |
| Label records | 126 | `labels.csv` / `labels/labels.csv`, identical copies |
| Labeled intervals | 3,302 | Encoded as `(start_frame, end_frame, label)` triples |
| Total thermal frames | 228,665 | Counted directly from CSV line counts |
| MP4 videos | present | Visual reference only; not used as thermal measurements |
| `.git` pack | ~1.07 GB | Repository history, not measurement data |

Although the README describes three sensors (MLX90640, HTPA 32×32, Raspberry Pi camera), **the provided CSV recordings contain only MLX90640 thermal data**. No HTPA32 or camera CSV frames are present in this archive.

## Sensor used for the original thermal recordings

From `README.md` and the capture script `run.py`:

- Sensor: **Melexis MLX90640-BAA**
- Resolution: **32 × 24 pixels** (768 values), stored row-major as 24 rows × 32 columns in the CSV
- FOV: **110° × 75°**
- Mounting: mid-centre of ceiling, vertically downward
- Height: **2355 mm**
- Nominal frame rate: **8 fps**
- Library in capture script: `adafruit_mlx90640`, configured to `REFRESH_16_HZ` in the script, but the saved timestamps show the effective logged rate below.

## CSV structure

Header:

```text
Time,RT,P000,P001,...,P767
```

Example first data row (truncated):

```text
2020-06-26 15:43:14.2175,0,25.99,29.76,27.22,...
```

- `Time`: local timestamp, format `YYYY-MM-DD HH:MM:SS.ffff`
- `RT`: always `0` in all sampled files; no useful runtime metadata.
- `P000..P767`: object temperature in **degrees Celsius**, rounded to 2 decimals.
- Frame array: `reshape((24, 32))` in `show_one_frame.py` and `run.py`, i.e. 24 rows × 32 columns.

## Sampling rate and timing

Measured from three representative recordings:

| Recording | Frames | Median Δt | Min Δt | Max Δt |
|---|---:|---:|---:|---:|
| `20200626_154313_...` | 563 | 0.1281 s | 0.0718 s | 0.2656 s |
| `20200626_155441_...` | 2042 | 0.1282 s | 0.0751 s | 0.2565 s |
| `20200629_155230_...` | 1549 | 0.1282 s | 0.0642 s | 0.2669 s |

Median rate ≈ **7.80 fps**, close to but not exactly 8 fps. Timestamps are irregular; frame index is a more reliable temporal axis than wall-clock time for activity sequencing.

## Conditions encoded in filenames

Format: `<date>_<time>_<sensor>_<scene>_<lighting>_<heat_source>.csv`

Observed:

- Dates: 2020-06-26 to 2020-06-30.
- Scenes: `01` (51 files), `02` (75 files).
- Lighting: `light` in 125 files, `natural` in 1 file, no `dark` files in this archive.
- Heat source token: `none` in all filenames. The README says at least one heat source was present in the room, so `none` likely means no *additional* manipulated source; this is ambiguous and must not be over-interpreted.

## Annotation format

Each `labels.csv` row is:

```text
filename,start1,end1,label1,start2,end2,label2,...
```

Frame indices are 0-based and `end` behaves as an exclusive boundary (e.g. `35,60,walk` followed by `60,79,sitdown`).

Original label counts (3,302 intervals):

| Label | Intervals | Median duration (frames) |
|---|---:|---:|
| walk | 838 | 45 |
| standup | 833 | 52 |
| falling | 406 | 33 |
| sitdown | 282 | 42 |
| sit | 253 | 64 |
| lying | 226 | 54 |
| falled | 224 | 34 |
| sleeping | 179 | 94 |
| active | 33 | 76 |
| stand | 28 | 28 |

Annotation caveats found:

- Some intervals overlap by one frame (next `start` equals previous `end`).
- In 13 files the maximum labelled frame index equals the total frame count, an off-by-one edge case; indices must be clipped to `n_frames - 1`.
- No subject IDs, room temperature, emissivity, calibration constants or per-recording sensor settings are provided.
- Labels are noisy human annotations, not instrument-verified ground truth.

## Strengths

- Large, temporally continuous ceiling-view thermal dataset.
- Same pixel count as the target sensor.
- Many real fall transitions and post-fall intervals.
- Includes the most important hard negatives: intentional lying, sleeping, sitting down and standing up.
- Frame-level °C values are usable as *source trajectories*.
- MP4 videos exist for many recordings and can help manual verification.

## Limitations

- The sensor is MLX90640, **not** MLX90642.
- MLX90640 outputs here were already converted to °C by an external library; raw IR, Ta, emissivity and calibration parameters are absent.
- Only one mounting height and two indoor scenes; limited lighting and heat-source variation.
- No subject identity, age, clothing, exact distance or room geometry metadata.
- Class imbalance: `standup`/`walk` dominate; `falled`/`sleeping` are fewer.
- Annotations contain overlaps and boundary noise.
- No MLX90642 measurements exist in this archive, so any MLX90642-labelled data derived from it is necessarily synthetic/domain-adapted and cannot be claimed as experimentally validated.
