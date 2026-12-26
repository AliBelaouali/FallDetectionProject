# Documented Adaptation / Synthesis Pipeline

All generated frames are **synthetic MLX90642-style prototype frames** derived from MLX90640 source trajectories. Original data is never modified.

## Definitions

- `source`: original MLX90640 CSV frame, °C, 768 values, row-major 24 × 32.
- `target frame`: stored MLX90642-style frame, °C, 768 values, row-major 32 × 24.
- `origin` value in every output: `SYNTHETIC_MLX90642_ADAPTED_FROM_MLX90640`.

## Steps

### 1. Parse annotations

`labels.csv` rows are parsed as:

```text
filename, start, end, label, start, end, label, ...
```

- `start` and `end` are 0-based; `end` is exclusive.
- `end` is clipped to `n_frames - 1`.
- Original labels are mapped to the seven target classes:

| Original | Target |
|---|---|
| falling | falling |
| falled | falled |
| walk | walking |
| sit | sitting |
| sitdown | sitdown |
| lying | lying |
| sleeping | sleeping |

Labels `stand`, `standup` and `active` are preserved in source analysis but not emitted into the seven class directories.

### 2. Split by recording

- The 126 source files are shuffled with `random.Random(42)`.
- 70% → `train`, 15% → `val`, 15% → `test`.
- Every sequence from a source file stays in the same split.
- Exactly 24 sequences per class per split are sampled, giving **504 sequences total** and no class imbalance.

### 3. Select frame windows

Target classes and window rules:

| Class | Window |
|---|---|
| falling | `[start - 8, end + 8]`, clipped; length = event + context, capped at 96 frames |
| falled | `[start, start + 32]`; `ground_contact_frame = 0` |
| sitdown | `[start - 6, end + 6]`, capped at 96 |
| lying | `[start - 6, end + 6]`, capped at 96 |
| walking | 32-frame window inside the annotated segment |
| sitting | 32-frame window inside the annotated segment |
| sleeping | 32-frame window inside the annotated segment |

For `falling`:
- `event_start_frame` = fall beginning relative to the sequence.
- `event_end_frame` / `ground_contact_frame` = first frame on the ground relative to the sequence.

For `sitdown` and `lying`, `event_end_frame` is the seated/lying contact frame.

Short events are edge-padded to the intended window length. Padding is recorded in metadata.

### 4. Read source frames

For each needed source file, only the requested frame indices are read. Pixel fields `P000..P767` are parsed as float °C.

### 5. Adapt each frame

For a source frame `x` shaped `(24, 32)`:

1. Transpose: `y = x.T` → `(32, 24)`. No interpolation.
2. Estimate source background from the first 8 frames of that recording: `src_bg = median(frame[:8])`.
3. Draw deterministic session parameters from `random.Random("42:" + source_filename)`:
   - `target_ambient_c ~ N(26.0, 1.2)`, clipped to `[23.0, 29.0]`.
   - `contrast_gain ~ U(0.95, 1.10)`.
4. Apply affine domain shift:

   ```text
   z = (y - src_bg) * contrast_gain + target_ambient_c
   ```

5. Add synthetic read noise:

   ```text
   z += N(0, 0.035 °C)
   ```

6. Quantise to MLX90642 LSB:

   ```text
   z = round(z / 0.02) * 0.02
   ```

7. Clip to the MLX90642 operating range `[-40, 260] °C` and round to 2 decimals for CSV storage.

### 6. Store

Each sequence CSV contains:

```text
recording_id,sequence_id,session_id,frame_index,timestamp_s,
activity_label,binary_label,origin,source_file,source_frame_index,
p000,...,p767
```

`timestamp_s = frame_index / 8.0`.

### 7. Features and baseline evaluation

`extract_features.py` computes per-frame features and `train_baseline.py` aggregates them into per-sequence vectors for a RandomForest baseline. Metrics are pipeline checks only.

## Reproducibility

Run from the dataset root:

```powershell
python scripts\build_dataset.py
python scripts\extract_features.py
python scripts\analyze_statistics.py
python scripts\visualize_frames.py
python scripts\validate_dataset.py
python scripts\train_baseline.py
```

All randomness is seeded with 42. Re-running overwrites only files inside `mlx90642_dataset/generated/`, never the original dataset.
