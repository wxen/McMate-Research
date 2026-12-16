# Acceptance tests for geometric equivariance

[简体中文](README.zh-CN.md)

`ray_equiv` extends the fixed `ray-pairs/1` release with an independent acceptance protocol called `ray-equiv/1`. Predictions should preserve the geometric meaning of an observation under horizontal reflection, changes in the unit of length, and permutations of the boxes. Start with **the number of pairs correct across all eight views, the macro-average of pair accuracy across the four tasks, and the individual task scores**. Then use the scores for each view to diagnose failures. This tool leaves the original generator, shards, scoring interface, and previous scores unchanged.

## Layout and commands

Use Python 3.11 or later, the fixed release of `ray_pairs` in the adjacent directory, and the Python standard library. Import both packages by their top-level names. Run the commands from the `geometry` directory shown below in a Windows, Linux, or macOS environment supported by the original package.

```
geometry/
    ray_pairs/
        __init__.py
        ...
    ray_equiv/
        __init__.py
        _geometry.py
        _schedule.py
        scoring.py
        example.py
        test_acceptance.py
        README.md
```

```shell
python -B -E -S -X utf8 -m unittest -v ray_equiv.test_acceptance
python -B -E -S -X utf8 -m ray_equiv.example
```

The first command checks both splits, sequence digests, geometric boundary cases, invalid inputs, and joint counts. The second runs the synthetic counterexample below. Both commands reconstruct the data in memory without saving shards. For formal scoring, import the scoring functions in Python. The tool provides no command to load external question sets, ground truth, or self-reported scores.

## Single-observation protocol

```python
from ray_pairs import trace
from ray_equiv import iter_observations, score

# 参考解仅用于演示。答题函数的唯一参数是一条观测。
def predict(obs):
    return trace(obs).label

def answers(split):
    for i, obs in enumerate(iter_observations(split)):
        yield i, predict(obs)

result = score("holdout", answers("holdout"))
joint = result["all_views"]
assert result["predictions"] == 4608
assert joint["both_correct"] == joint["pairs"] == 288
assert joint["macro_pair_rate"] == joint["equivariance"] == 1
```

- `iter_observations(split)` yields one immutable `ray_pairs.Observation` at a time. `obs.public()` contains only `camera`, `marker`, and `boxes`. The caller maintains row indices outside the prediction function. Never give that function a row index, split, view, digest, task, pair endpoint identifier, or memory of other rows.
- `score(split, answers)` accepts only a single-pass iterator. Every item must be an exact two-element tuple `(i, label)`. Row indices must be plain integers starting at 0 and increasing consecutively across shards. Each label must be a single uppercase letter L, C, R, or N supplied as a string. Labels may repeat. Duplicate, skipped, or out-of-order indices, missing or extra rows, extra fields, Boolean indices, and invalid labels all cause the call to fail. After consuming the expected number of items, the scorer makes exactly one more call to the iterator to check for extra input. It returns no partial score on failure.
- `score_ordered(split, labels)` supports synchronous, row-by-row prediction. It takes an iterator of labels alone and assigns consecutive indices internally. It can check the total count and validate the labels. Labels alone cannot reveal that the caller duplicated one row and omitted another or reordered answers without changing the length. For asynchronous collection, keep the indices assigned at dispatch, sort the answers by those original indices, and pass them to `score`. Never renumber the answers after collection.
- The scorer raises `TypeError` if the input does not meet the iterator requirement. It raises `ValueError` for invalid row contents, incorrect order, or discrepancies in the canonical reconstruction. Errors from upstream code propagate directly. Score one complete split per call and report training and holdout results separately.

| Split | Original rows | Counterfactual pairs | Rows submitted for scoring | Comparisons of variants with the original |
|---|---:|---:|---:|---:|
| train | 1,152 | 576 | 9,216 | 8,064 |
| holdout | 576 | 288 | 4,608 | 4,032 |

## Transformations and canonical reconstruction

Each original observation yields eight views. Of the six box orders, `012` shares a row with the original. Apply each transformation independently to the original observation without composing transformations.

| View key | Operation | Expected relation |
|---|---|---|
| `original` | Keep the original observation with box order 012 | Baseline for comparisons |
| `mirror` | Negate the x coordinate of the marker center and map each box's x interval to [−x₁, −x₀] | Swap L and R, keep C and N unchanged, and exchange the states of the left and right sample points |
| `scale2` | Double the near and far plane distances, all three marker coordinates, both marker radii, and every box bound. Keep the field-of-view parameters h and v unchanged | Preserve the label and the states of all five points |
| `boxes_021`, `boxes_102`, `boxes_120`, `boxes_201`, `boxes_210` | Reorder the three original boxes by the indicated indices | Preserve the label and the states of all five points |

Process shards in ascending order of their index in the original split. Within each shard, interleave all 2,304 views. Encode `obs.public()` as compact JSON with sorted keys and no spaces after commas or colons. Append one LF. Emit observations in ascending order of the SHA-256 digest of those ASCII bytes. Reject duplicate view content and digest collisions anywhere in the split. The original shard's row indices cannot serve as row indices in this protocol.

The prediction stream and the scorer each call `ray_pairs.get_shard` independently to reconstruct the canonical shards. The scorer verifies the manifest digest and all three content digests for the fixed release. It uses the verified indices to link the two endpoints to each other and to their task. For each of the three coordinate axes, an independent geometric solver finds the closed interval of valid values for the line segment's parameter. It intersects the three intervals with [0,1] and counts contact at an endpoint as an intersection. The original label must match the supervision label in the fixed release. For every view, the solver recomputes the label and the states of all five points. After mapping the results back to the original coordinates, it checks each one against the original. The scorer uses no geometry, view information, tasks, pairings, or ground truth supplied by the predictor.

The tool sorts observations and accumulates scores one shard at a time without collecting the entire answer stream. Across shards it retains only digests for deduplication and running counts. The original package checks peak process memory during reconstruction. Use a separate, lightweight interpreter.

## Metric definitions

`result["views"]` reports each of the eight views separately. `result["box_orders"]` combines all six box orders. `result["all_views"]` combines all eight views. All three levels use the original row and pair counts as denominators.

| Field | Definition |
|---|---|
| `correct / rows`, `row_rate` | Count and proportion of original rows with correct predictions in every selected view |
| `both_correct / pairs`, `pair_rate` | Count and proportion of pairs with both endpoints correct in every selected view. Across all eight views, all 16 predictions for the pair must be correct |
| `by_task` | Counts and rates for direction (`direction`), depth (`depth`), combined occlusion (`union`), and border (`border`) |
| `macro_row_rate`, `macro_pair_rate` | For each metric, take the mean of the four task-specific rates, weighting each task by one quarter. Direction accounts for half of all pairs, so pooling counts gives it greater weight |
| `equivariant_rows / rows`, `equivariance` | Count and proportion of original rows for which every selected variant's prediction matches the original prediction after swapping L and R in the mirror prediction. The predictions need not be correct. This metric is omitted for the original view alone |
| `macro_equivariance` | Equally weighted mean of the four task-specific equivariance rates |

To count pairs that are jointly correct, intersect the sets of correct pairs across views. If two views each score 287/288 but miss different pairs, their joint score is only 286/288. `result["comparisons"]` checks whether the prediction for each of the seven variants has the expected relation to the original prediction. It reports `matches`, `total`, and `rate`. Always predicting C yields 100% equivariance and zero correct pairs. Report accuracy and equivariance together when interpreting results.

## Runnable counterexample

In the [synthetic example](example.py), the first box lies above every ray to the marker, and the other two boxes lie entirely behind the target. All five points are visible, and the correct label is C. Doubling every length increases the first box's horizontal width from 20 to 40, crossing the absolute threshold of 24. A rule that declares occlusion whenever a box is wider than 24 and its near face is no farther away than the target changes the answer to N.

The example also uses a fixed slab thickness, the shorter side length, and relative depth to reproduce the results of the full set of templates on the holdout split. The rule reads only the geometry of a single row. It never computes ray–box intersections.

| Views evaluated | Rows correct in every view | Pairs correct in every view | Macro-average pair accuracy over four tasks |
|---|---:|---:|---:|
| Original | 576/576 | 288/288 | 100.00% |
| All six box orders | 576/576 | 288/288 | 100.00% |
| Doubled lengths | 281/576 | 87/288 | 32.47% |
| All eight views | 281/576 | 87/288 | 32.47% |

Across all eight views, the joint pair scores for direction, depth, combined occlusion, and border are 37/144, 26/48, 0/48, and 24/48, respectively. Equivariance holds in 3,737/4,032 individual comparisons (92.68%). Only 281/576 original rows (48.78%) satisfy equivariance for all seven variants simultaneously. The fixed transformations reveal this rule's dependence on absolute scale. They cannot exclude other rules that first normalize the scale.

## Scope and limitations

This module can reconstruct the canonical data, verify it, and score predictions only within the process that imports it. The single-observation interface constrains how data is delivered. It cannot prevent a participant on the same machine from reading the entire package, reconstructing the answers, linking multiple rows, or modifying the process. Publicly reproducible experiments rely on participants following the protocol. For a confidential blind evaluation, isolate both the unpublished questions and the scoring environment from participants.
