# Study 31 — Reproducing the paired synthetic geometry experiment and the four-cell control for center occlusion

[简体中文](README.zh-CN.md)

This experiment refits three fixed linear probes on the 1,152 training rows. It then uses the same fitted parameters to predict labels for the paired holdout and the four-cell control. By default, it reads the six published shards. The entire experiment runs in memory and writes only a summary to standard output. It requires no prior predictions, weights, or research records.

## Run offline

Use Python 3.11 or later and its standard library. Keep the relative directory layout shown below and run the commands from `geometry`. Use the original `probe.py` supplied with this study. Keep the two top-level packages in sibling directories. This experiment uses `ray_pairs`. The eight-view acceptance test in `ray_equiv` follows a separate protocol.

```
geometry/
    ray_pairs/
    ray_equiv/
    data/
        train-00/    train-01/    train-02/    train-03/
        holdout-00/  holdout-01/
    center/
        counter.py    audit.py    compare.py
    linear/
        probe.py    reproduce.py    metrics31.py    test_reproduce.py
        README.md
```

```shell
python -I -B -S -X utf8 linear/reproduce.py
python -I -B -S -X utf8 linear/reproduce.py --json
python -I -B -S -X utf8 linear/reproduce.py --memory
python -I -B -S -X utf8 linear/test_reproduce.py -v
```

- The first command runs the full reproduction on the published files. Each shard must contain `manifest.json`, `observations.jsonl`, `labels.jsonl`, and `pairs.jsonl`. The script processes training shards 00 through 03 in order, followed by holdout shards 00 through 01. If any file is missing or its bytes differ from the expected content, the run stops without falling back to generated data.
- The second command runs the same experiment and prints only a JSON summary. `base` contains counts by view, jointly across views, and by task. `difference` gives the within-group differences between V and P on the original view. `center` gives overall results and breakdowns by direction and by the depth of the box that changes between conditions. `prediction_sha256` contains the digests of the two sets of predictions. `differences` lists metrics that failed to reproduce. The summary excludes individual predictions and fitted parameters.
- `--memory` uses `ray_pairs.get_shard` to generate the canonical bytes in memory and runs the same prediction, scoring, and validation steps. You can combine it with `--json`. It requires the accompanying source code but no `data` directory. It reproduces the algorithm without verifying the files that were actually distributed.
- The last command simulates the release directory with in-memory byte streams. The tests exercise all probes and check which files the script reads before freezing predictions. They also cover single-observation inputs, altered manifests or row files, substituted predictions, truncated answers, and misaligned pairs across views. No temporary shards are needed.

By default, each run uses the original package's peak process memory check and verifies the reproduced values. The supported platforms and the 80 MiB stop threshold are the same as in the original package. The script polls memory at each stage. It does not enforce a hard limit at the operating system level. Run it in a separate, lightweight interpreter. The exit code is 0 only if all checks pass. If counts or hard-label digests drift, the script reports the observed summary and exits with a nonzero code. Missing inputs, structural errors, or conflicting geometric results stop the run immediately.

## What the probes can access

1. **Verify the inputs.** Compute the SHA-256 digest of each of the six manifests. Concatenate the lowercase hexadecimal strings in the order above and hash the resulting ASCII bytes with SHA-256. The root digest for the fixed release `ray-pairs/1` is `2f909d317887562a03623ef1a61ef281d75236bcc424491c4f93307432e90bbc`. Check the raw bytes of every row file against its manifest. Also verify the contents of `probe.py` after normalizing line endings to LF.
2. **Fit the probes.** When running on published shards, the script reads only the six manifests, six observation files, and four training label files before freezing predictions. Training labels serve only as supervision targets. Training follows shard order and row order within each shard, with no shuffling or hyperparameter tuning. Each probe standardizes its features separately using the training mean and population standard deviation of each column, appends a bias term, and updates its weights one row at a time in a fixed order for 40 epochs. The initial learning rate is 0.06. At epoch e, it is `0.06/(1+0.15e)`, with e starting at zero. The bias has no penalty. For every other weight w, add `0.001w` to its gradient.
3. **Predict one row at a time.** Each call to `probe.predict` receives only one probe and one integer-valued observation containing `camera`, `marker`, and `boxes`. All transformations take place before the call. The probe receives no row number, shard name, view name, pair endpoint identifier, group ID, class, or digest. The four-cell control obtains inputs only through `counter.observations()`. It updates the digest of the original observations one row at a time. The sequence fingerprint must be `7699c0f320f19274e991f47ac3cd64b652a94a38b4f4421ef3eff6288226cd9d`. In memory mode, the generator builds complete shards internally. Fitting and prediction receive the same inputs as when reading the published shards.
4. **Freeze predictions.** For the benchmark, each probe produces 4 sequences of 576 class labels each. For the four-cell control, each produces 1 sequence of 1,728 labels. Across all probes, this gives 12,096 hard predictions. Serialize and restore the parameters in memory, then replay the entire prediction process once. Both runs must produce byte-for-byte identical predictions. Group the benchmark results by probe and view. Group the control results by probe. Serialize each result set as JSON with sorted keys and two-space indentation, append one LF, encode the result as UTF-8, and compute the SHA-256 digest of the resulting bytes. Retain only the immutable hard-label bytes and their digests. The parameters go out of scope. Import `metrics31` only after the freeze is complete.
5. **Score the predictions.** Reread all four file types in each of the six shards and compare them byte for byte with a canonical reconstruction. For every row in all four views, cross-check the class and the states of the five points using two geometric solvers. For each probe, run the original package's shard scorer on the predictions for the original view. Cross-check the counts of correct rows and pairs, along with the counts by task and group. For the four-cell control, verify the same observation fingerprint after the freeze and recover the groups and conditions. Use the separating axis test to check 41,472 geometric combinations and compare the rational interval features point by point. Independently check each group for correctness in all four cells, count the groups that pass, and reconcile the counts by stratum with the totals.

| Probe | Dimensions excluding bias | Observation features |
|---|---:|---|
| R | 27 | Raw values for the camera, marker, and three boxes, in the original box order |
| P | 17 | Normalized projections of the five points, flags for inclusion in the view frustum, depth range, and lateral distance of the center |
| V | 22 | P plus one flag for each of the five sample points indicating whether its line segment intersects any closed box |

## Expected benchmark results

A pair counts as correct only if both endpoints are correct. The four views are the original observation, the three boxes in reverse order, a horizontal reflection, and a version with all lengths doubled. Reflection swaps L and R. Doubling the lengths leaves the field-of-view parameters unchanged. A pair is jointly correct across all four views only if both endpoints are correct in every view. All eight predictions must be correct for that same pair. Taking the minimum of the four aggregate scores cannot establish this count.

| Probe | Correct rows, original / 576 | Correct pairs, original / 288 | Correct pairs, reversed order | Correct pairs, mirror | Correct pairs, doubled lengths | Jointly correct rows / 576 | Jointly correct pairs / 288 |
|---|---:|---:|---:|---:|---:|---:|---:|
| R | 367 | 90 | 90 | 81 | 33 | 210 | 32 |
| P | 300 | 84 | 84 | 82 | 84 | 297 | 81 |
| V | 514 | 226 | 226 | 227 | 226 | 511 | 223 |
| Geometric reference solver | 576 | 288 | 288 | 288 | 288 | 576 | 288 |
| Always predict C | 144 | 0 | 0 | 0 | 0 | 144 | 0 |

| Probe | Direction, original / 144 | Depth, original / 48 | Combined occlusion, original / 48 | Border, original / 48 | Combined occlusion, all four views / 48 |
|---|---:|---:|---:|---:|---:|
| R | 89 | 0 | 1 | 0 | 0 |
| P | 48 | 0 | 0 | 36 | 0 |
| V | 144 | 48 | 0 | 34 | 0 |

In the combined occlusion task (`union`), the union of the sets of points occluded by different boxes determines the change in visibility. On the original view, V's pair accuracy exceeded P's by 142/288. The contributions were +96 for direction, +48 for depth, 0 for combined occlusion, and −2 for border. The within-group difference was positive in all 48 groups. After sorting the groups by key, the procedure uses seed 2026121631 to draw 5,000 bootstrap samples of 48 groups each, with replacement. In the sorted differences, the values at zero-based indices 124 and 4874 give the descriptive interval [136/288, 147/288]. This comparison uses within-group differences on a fixed numerical dataset. It does not treat individual endpoints or variants as independent samples.

## Four-cell control with 432 groups

Each group crosses two factors. Either 2 or 3 distinct sample points are occluded, and the center point is either clear or occluded. All five points lie inside the view frustum. With two points occluded, the correct label is the marker's direction. With three points occluded, it is N. Only the original view contributes to the score. Reflections and box permutations used for verification add no observations to the denominator. Each pair count requires correct predictions in both corresponding cells.

| Probe | Correct rows / 1,728 | Correct pairs, two points occluded / 432 | Correct pairs, three points occluded / 432 | Correct pairs, center clear / 432 | Correct pairs, center occluded / 432 | All four cells correct / 432 |
|---|---:|---:|---:|---:|---:|---:|
| R | 859 | 272 | 153 | 2 | 0 | 0 |
| P | 864 | 432 | 0 | 0 | 0 | 0 |
| V | 1,296 | 0 | 432 | 0 | 432 | 0 |

`both_2` and `both_3` hold the number of occluded points fixed and vary whether the center is occluded. `count_pair_off` and `count_pair_on` hold the center state fixed and vary the number of occluded points. `all_four` requires correct predictions in all four cells of the same group. V achieved 75% row accuracy but incorrectly predicted N in all 432 groups when two points were occluded and the center was clear. When the center was one of the two occluded points, V switched to the correct direction on all 432 rows. It predicted N in both remaining cells. P has the same input representation for all four cells in a group, so it cannot satisfy both the direction and invisibility targets.

## Limits of the evidence

These findings apply only to this synthetic construction, the fixed training order, and these three probes. Occluding the center in the four-cell control also uncovers a peripheral point. Varying the number of occluded points also changes the overlap between the sets of points that each box occludes. The results cannot isolate the effect of the center alone or establish how the probes would perform in real scenes. The public code can reconstruct every answer. Freezing predictions in the same process checks the reproduction procedure and byte-level agreement. It cannot guarantee a blind evaluation or establish when a past submission was made. Differences in floating-point summation across interpreters may change hard predictions. The script reports discrepancies and leaves the parameters unchanged.
