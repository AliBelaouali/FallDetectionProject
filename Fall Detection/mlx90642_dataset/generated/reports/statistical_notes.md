# Statistical comparison notes

All values are from **synthetic domain-adapted** frames, not real MLX90642 measurements.

## Key observations

- `frame_diff_mean_c`: FALL mean 0.4662, NORMAL mean 0.4476, Cohen's d 0.179, frame-level AUC 0.5425.
- `centroid_displacement`: FALL mean 0.1729, NORMAL mean 0.1518, Cohen's d 0.1099, frame-level AUC 0.5293.
- `centroid_x`: FALL mean 0.281, NORMAL mean 0.2613, Cohen's d 0.0596, frame-level AUC 0.5264.
- `bbox_w`: FALL mean 0.5259, NORMAL mean 0.4945, Cohen's d 0.0905, frame-level AUC 0.5261.
- `frame_diff_max_c`: FALL mean 3.7826, NORMAL mean 3.614, Cohen's d 0.123, frame-level AUC 0.526.
- `bbox_h`: FALL mean 0.6268, NORMAL mean 0.6135, Cohen's d 0.0351, frame-level AUC 0.5111.
- `temporal_var_5`: FALL mean 0.4457, NORMAL mean 0.4393, Cohen's d 0.0356, frame-level AUC 0.507.
- `centroid_y`: FALL mean 0.5428, NORMAL mean 0.5415, Cohen's d 0.0033, frame-level AUC 0.5035.

Frame-level AUC is descriptive and optimistic because adjacent frames are correlated. Sequence-level evaluation with recording-level splits is in `baseline_metrics.json`.

No single feature is sufficient. The temporal transition features (`frame_diff_mean_c`, `centroid_displacement`, `temporal_var_5`) and shape features (`aspect`, `bbox_h`, `hot_area`) must be interpreted together over a sequence.
