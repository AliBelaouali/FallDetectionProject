# Compatibility Assessment: MLX90640-BAA → MLX90642

## Short answer

The original dataset is **not directly compatible** with the MLX90642 as measured sensor data. It is, however, a useful source of **human-motion temperature trajectories** for building a clearly labelled **synthetic/domain-adapted prototype dataset**.

The generated data must be described as:

> `SYNTHETIC_MLX90642_ADAPTED_FROM_MLX90640`

It must **never** be described as real MLX90642 measurements.

---

## Point-by-point comparison

| Property | Original MLX90640-BAA data | Target MLX90642 | Compatibility |
|---|---|---|---|
| Pixel count | 768 | 768 | Compatible |
| Stored shape | 24 rows × 32 cols | Datasheet: 32 × 24 (usually width × height) | Axis convention only. User requires 32 rows × 24 cols, so transpose is applied. No interpolation. |
| FOV | 110° × 75° | 110° × 75° or 45° × 35° option | Compatible only if target module is the 110° × 75° variant with similar mounting. A 45° × 35° lens needs a new collection campaign. |
| Output | °C after Adafruit MLX90640 calibration, 2-decimal rounding | Linearised object temperature in RAM, signed int16 = °C × 50 (0.02 °C LSB) | Units comparable, calibration chain different. Not measurement-equivalent. |
| Ambient output | Not stored (`RT` is always 0) | Ta at `0x3A2C`, °C × 100 | Original ambient must be estimated from background pixels. |
| Frame rate saved | ~7.8 fps (median Δt 0.1282 s) | Configurable up to 16 Hz (2–32 Hz settings in library) | Close to 8 Hz. Preserve frame order; assign 8 Hz timestamps as an approximation. |
| Noise | Contains MLX90640 noise and library processing | NETD ~0.065 K @ 2 Hz | Add small synthetic target-noise term; this is simulation, not calibration. |
| Bad pixels | Not documented | Per-device EEPROM bad-pixel map | Cannot reproduce target-specific defects. |
| Calibration metadata | Absent | Device-specific factory calibration | Cannot convert physical measurements exactly. |
| Mounting | Ceiling centre, 2355 mm, downward | Prototype wall-mounted in our project | Geometry differs. Spatial features will not transfer quantitatively without new data. |

---

## Why a direct conversion is not scientifically valid

1. **Different calibration chains.** MLX90640 raw IR must be corrected using Ta, emissivity, gain and offset. The CSV already contains a library-specific °C result. MLX90642 performs linearisation on-device with its own factory calibration. Mapping one to the other requires paired measurements with both sensors in the same scene, which are not available.

2. **Different detector and optics.** Even with the same 110° × 75° nominal FOV, pixel sensitivity, bad pixels, MTF and lens distortion differ. A spatial transform cannot create true MLX90642 pixels.

3. **Different geometry.** The original data is ceiling-mounted at 2.355 m looking down. The intended prototype is wall-mounted. A standing person produces a different thermal shape in the two geometries. No geometric transform can be validated without paired captures.

4. **Different temporal response.** Original logging is irregular (~7.8 fps). MLX90642 can run at 8–16 Hz. Resampling can preserve ordering but cannot recreate true target-sensor temporal noise correlations.

5. **No paired ground truth.** Without simultaneous MLX90640 and MLX90642 recordings, any claimed calibration would be untestable.

Therefore the original frames are used only as **source motion trajectories**, not as target-sensor measurements.

---

## What adaptation is defensible

A defensible synthetic prototype uses only transformations that are documented and conservative:

1. **No spatial resizing.** Pixel count is identical. Apply only a row/column transpose to satisfy the requested 32-row × 24-column storage convention.
2. **Deterministic session-level affine drift.** Small ambient offset and contrast gain sampled per source recording to emulate plausible room-to-room and calibration variation.
3. **MLX90642 quantisation.** Round to 0.02 °C steps, matching the sensor's int16 °C × 50 output.
4. **Small synthetic read noise.** Zero-mean Gaussian noise with σ = 0.035 °C, chosen as an illustrative value below the MLX90642 NETD scale. This is explicitly synthetic.
5. **Temporal preservation.** Keep original frame order and event boundaries; assign uniform 8 Hz timestamps from frame index. No temporal interpolation of frames is performed.
6. **Provenance columns.** Every sequence stores `origin`, `source_file`, `source_label` and adaptation parameters.

This produces a dataset suitable for **pipeline development, feature prototyping and model plumbing tests**, not for claims about real-world fall-detection reliability.

---

## What is required before real deployment

A separate real-data collection protocol is mandatory. See `README.md` section **Real MLX90642 data collection protocol** in this dataset folder. Until that campaign is completed, all performance numbers from this dataset are pipeline sanity checks only.
