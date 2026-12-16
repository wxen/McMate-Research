# Counterfactual holdout for center occlusion

[简体中文](README.zh-CN.md)

Use this synthetic numerical holdout for a single test of how a readout makes its predictions. Freeze the readout beforehand. Do not use the holdout for training, tuning, readout selection, or threshold selection. The construction and verification procedures are public, so the evaluation cannot be described as blind. You need no external data, sibling packages, or third-party dependencies.

Run the following commands from this directory. The programs generate observations only in memory and print only summaries and fingerprints to the console.

```powershell
python -B -I -S -X utf8 audit.py
python -B -I -S -X utf8 test_counter.py
```

## What changes within a group

Within a group, the camera, marker, input slot order, and the size and depth of each box remain fixed. `O` denotes the center sample. The letters `a,b,c,d` denote a permutation of the four side points at the left, right, bottom, and top. The table lists boxes by role and shows the single point each box occludes. The actual input uses a permuted box order.

|Occluded points|Center occluded|Fixed box|Box that switches center occlusion|Box that changes the count|Ground truth|
|---|---|---|---|---|---|
|2|No|a|b|a|Marker direction|
|2|Yes|a|O|a|Marker direction|
|3|No|a|b|c|N|
|3|Yes|a|O|c|N|

To switch center occlusion while holding the count fixed, translate just one box from b to O. To change the count while holding center occlusion fixed, translate a different box from a to c. When two points are occluded, two boxes at different depths occlude the same side point. In all four conditions, the three boxes are nondegenerate and separated in depth. Exactly one sample ray passes through the interior of each box. The ground truth counts distinct points in the union of the occlusions. Adding the hit counts for individual boxes would double-count shared points.

## Inputs and quotas

`counter.observations()` yields one plain dictionary at a time, ordered by the SHA-256 digest of the observation content. Each dictionary contains only the following three fields, with integer values throughout. Give the readout one observation at a time and retain no state across rows. Only evaluators should use `groups()` and `index()` to recover the pairings.

- `camera` gives the near and far plane distances, followed by 16 times the tangents of the horizontal and vertical half-angles of view, respectively. The camera is at the origin and looks along the positive z-axis. Positive x points right and positive y points up.
- `marker` is `[x,y,z,rx,ry]`. The samples are the center, two points offset by ±rx along the x-axis, and two offset by ±ry along the y-axis. All five lie strictly inside the view frustum.
- `boxes` contains three closed boxes in the form `[xmin,ymin,zmin,xmax,ymax,zmax]`. A sample point is occluded if the segment from the origin to that point touches a box. When at least three of the five points are clear, compare `48*x` with `±h*z` to assign L/C/R, with both boundaries assigned to the center class. Here `h` is the third camera entry. If fewer than three points are clear, the label is N.

The design covers 24 side-point permutations × 3 marker directions × 6 assignments of box roles to depths, for a total of 432 groups and 1,728 original observations. The box centers lie at 1/4, 1/2, and 3/4 of the marker depth. The design covers every assignment of the three roles to these three depths. Within each direction, the three factors are the assignment of roles to depths, the input slot order, and the marker depth. For any two factors, each combination of levels occurs in 4 groups. The design covers 144 distinct combinations of all three factors out of the possible 216.

For each combination of side-point permutation and marker direction, the upper and lower halves of the view each contain 3 groups. Within the center band, each permutation also has 3 groups on either side of the vertical midline. In the four conditions listed in the table, each possible subset of occluded side points occurs 24, 36, 36, and 24 times per direction, respectively. The ground-truth totals are 288 each for L/C/R and 864 for N.

The original algorithm used marker depths of `16*k` with `16 ≤ k ≤ 34`. This design uses `8*p`, where `p` is one of the six primes from 37 through 59 and `0 < |y| < p`. When the center ray is expressed in lowest terms, its denominator still contains the factor p. None of the original depths can represent this ray. The design also excludes duplicate center rays across groups. It applies a separate duplicate check to the center projection normalized by the field of view. Both checks ignore signs and axis swaps. The range of values allowed by the original algorithm establishes separation without requiring access to any original shard.

## Interpreting the results

`compare.paired_counts(results)` is optional. Pass an in-memory iterable of pairs in the form `(原始观测字典, 单个硬标签)`. Each pair contains the original observation dictionary and a single hard label. The function accepts rows in any order and checks completeness by content. Only L/C/R/N are valid. The function raises an error if any row is missing, duplicated, or altered, or if the readout abstains. Specify the readout and its abstention policy externally in advance. Supply only the original observations. Reflections and the six box orders serve as checks and do not increase the denominator.

The output reports overall counts and separate breakdowns by marker direction and by the near, middle, or far depth of the box that switches center occlusion. Divide each count below by `groups` for the corresponding stratum. The denominator is 432 overall and 144 in each stratum.

- For a fixed number k of occluded points, use `same_k` for the rate of identical predictions and `both_k` for the rate of pairs with both predictions correct. `off_correct_k` and `on_correct_k` count groups with a correct prediction when the center is clear and when it is occluded, respectively.
- As the center goes from clear to occluded, `(enter_N_k - exit_N_k) / groups` gives the paired change in the proportion of N predictions. Keep the two directions separate so opposite changes do not cancel each other out.
- `count_pair_off` counts pairs with the center clear, and `count_pair_on` counts pairs with the center occluded. In each case, a pair counts only if the readout gives the correct direction with two points occluded and N with three points occluded. `all_four` requires correct predictions in all four conditions. Interpret results by group. Do not count the four rows or their transformations as independent replicates.

The negative controls use two fabricated sets of predictions. One always returns N. The other returns N when the center is occluded and the correct direction otherwise. Both achieve 50% overall accuracy. At a fixed count, the rates of identical predictions are 100% and 0%, respectively. Both get 0% of groups entirely correct. This checks the counting code. No model was tested.

## Limits of the evidence

Switching center occlusion at a fixed count also uncovers side point b and changes the spacing between the projected boxes. Balancing the side points prevents the design from consistently favoring one side. It does not isolate the effect of occluding the center. Changing the count also changes whether two boxes hit the same point. Recognizing a repeated hit could therefore explain success. The new depth format, the requirement that all three boxes contribute, and the distribution of box sizes all limit the conclusions. This experiment cannot establish what caused the results on the original shards or demonstrate gains on real-world visual tasks.

`audit.py` recomputes occlusion with an integer separating-axis test. It checks each box in all 41,472 combinations of observations, reflections, and slot orders. The checks cover the original view, horizontal and vertical reflections, and reflection across both axes, each with all six slot orders. The tests independently recompute 6,912 original and reflected instances using rational intervals. They also reject fabricated groups that omit a center state or change box dimensions at the same time. All 8 tests passed in the reported run. During a separate audit, `tracemalloc` recorded peak Python allocations of about 3.7 MiB. This figure does not include the full process overhead.

The fingerprint of the original sequence is `7699c0f320f19274e991f47ac3cd64b652a94a38b4f4421ef3eff6288226cd9d`. Encode each observation as JSON with sorted keys and no extra whitespace, then compute its SHA-256 digest. Sort the 32-byte digests lexicographically, concatenate them, and compute the SHA-256 digest of the result.
