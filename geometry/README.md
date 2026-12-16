# ray_pairs

[简体中文](README.zh-CN.md)

You can rebuild this paired experiment in perspective geometry offline. Each problem specifies a camera, a five-point marker, and three closed rectangular boxes. Within each pair, changing the geometry of just one object changes the correct label. The experiment tests how algorithms handle projected direction, relative depth, the union of occlusions, and clipping by the view frustum.

**Start with pair accuracy.** A pair earns one point only if both predictions are correct. The four classes are exactly balanced. A predictor that always returns the same class gets one quarter of individual observations right and never gets a pair right.

## Reproducible experiments

With Python 3.11 or later, run `python -I -B -S -X utf8 check.py` from this directory to verify all six shards byte for byte and repeat the split audit. Add `--full` to run the complete test suite, the reference geometry solvers, the eight-view comparison, and three linear readouts. Only the standard library is required. Keep the evaluation directory read-only and use a separate empty directory for reconstruction.

| Material | Purpose |
|---|---|
| [Sample training shard](data/train-00/manifest.json) · [Sample holdout shard](data/holdout-00/manifest.json) | Each shard contains 288 rows. Observations, labels, and pairing information are stored separately. Only the four training shards are used for fitting. |
| [Multi-view checks](ray_equiv/README.md) | Eight views combine reflection, a change of units, and the six box orders to rule out some numerical shortcuts. |
| [Frozen linear readouts](linear/README.md) | Test which distinctions a linear readout can make from raw coordinates, camera projections, and precomputed occlusion information. |
| [Counterexamples with multiple occluders](center/README.md) | Independently reconstruct 432 groups of four conditions to test how the location and number of occluded points affect predictions. |

### How to read the scores

1. Each holdout pair in the main task contains two observations. Both predictions must be correct for the pair to count. Never give the prediction function a row number, a shard number, the counterfactual partner, or the pairing table. Numerical similarities across a batch can reveal which observations form pairs. The published package supports reproducible research. For an independent evaluation, generate new, unpublished problems. Use external process isolation to restrict the predictor to a single observation at a time.
2. A template that uses only the absolute scale of the numbers can score 288/288 pairs on the original holdout. When the unit of length is doubled, the same template scores only 87/288. Report both the score after changing units and the joint score across views.
3. With five occlusion bits computed by the program, the linear readout gets 226/288 pairs correct on the original observations, a gain of 142 pairs over projections alone. The differences are +96 for direction, +48 for depth, 0 for joint occlusion, and −2 for edge cases. The readout still fails on all 48 joint occlusion pairs. The input pipeline already computes geometric intersections, so these results cannot establish that the model learned to compute intersections from raw geometry.
4. To investigate these errors, we constructed another 432 groups, each with four conditions that vary whether the center is occluded and how many points are occluded. The frozen readout with the additional features classifies 1,296/1,728 rows correctly but never gets all four conditions in a group right. When two points are occluded, moving the occlusion from a side point to the center changes the prediction from an incorrect “invisible” label to the correct direction in all 432 groups. We designed this explanatory test after examining the original errors. Do not use it to select weights.

The task contains no pixels, natural images, or records of actual game progress. These comparisons cannot assess the ability to complete a game.

## Quick reproduction

These commands require Python 3.10 or later and use only the standard library. Run them from the directory containing this README in separate Python processes. No package installation is needed. Both commands run entirely in memory.

~~~shell
python -B -S -X utf8 -m ray_pairs check
python -B -S -X utf8 -m unittest discover -s tests -v
~~~

`check` starts with two empty registries and rebuilds all six shards once with each registry. It stops if the two geometry solvers disagree on any observation, if distinct pairs reuse canonical geometry, if interventions overlap across splits, or if a digest differs from the one fixed for this version. To compute the root digest, concatenate the lowercase hexadecimal SHA-256 digests of the six manifests in order, then take the SHA-256 of the resulting ASCII bytes. Use training shards 0 through 3 followed by holdout shards 0 through 1.

The root digest for `ray-pairs/1` is `2f909d317887562a03623ef1a61ef281d75236bcc424491c4f93307432e90bbc`.

### Export and verification

Only `build` explicitly creates a directory. Its final argument must name a directory that does not yet exist, and the parent directory must already exist. Each command below can run independently. When building a holdout shard, the generator replays earlier shards in memory to reconstruct the deduplication registry without reading other shard directories. Building a training shard generates no holdout problems.

~~~shell
python -B -S -X utf8 -m ray_pairs build train 0 train-00
python -B -S -X utf8 -m ray_pairs build train 1 train-01
python -B -S -X utf8 -m ray_pairs build train 2 train-02
python -B -S -X utf8 -m ray_pairs build train 3 train-03
python -B -S -X utf8 -m ray_pairs build holdout 0 holdout-00
python -B -S -X utf8 -m ray_pairs build holdout 1 holdout-01
python -B -S -X utf8 -m ray_pairs verify train 0 train-00
python -B -S -X utf8 -m ray_pairs verify holdout 0 holdout-00
~~~

`verify` rebuilds the shard locally from the split and index specified on the command line. It checks the pinned version digest, the set of files, their byte lengths, and their contents byte for byte. An external manifest cannot specify paths to read, generation rules, or seeds. Verification rejects missing files, extra files, and files mixed across shards. Replacing the digests along with altered data cannot make verification succeed. If a write is interrupted, do not use the incomplete directory. A digest alone cannot establish the authorship of identical copies, and successful verification does not prove authorization.

For a single byte stream, run `python -B -S -X utf8 -m ray_pairs emit train 0 observations.jsonl`. Read it through a binary pipe so text tools cannot change the encoding or line endings.

## Data contract

| Split | Shards | Groups | Pairs | Observations | Problems per class |
|---|---:|---:|---:|---:|---:|
| train | 4 | 96 | 576 | 1152 | 288 |
| holdout | 2 | 48 | 288 | 576 | 144 |

Each shard contains 24 groups, 144 pairs, and 288 rows. Each group covers all six unordered pairs of the four classes. Each JSONL file contains compact JSON encoded in UTF-8, with LF at the end of every line. The three JSONL files align by row number. Rows are sorted by the SHA-256 digest of the observation bytes. The two observations in a pair need not be adjacent.

| File | Contents | Intended use |
|---|---|---|
| `observations.jsonl` | Each row contains only `camera`, `marker`, and `boxes` | The sole input to the predictor |
| `labels.jsonl` | Each row contains only `label`, with value L, C, R, or N | Computing training loss or scoring independently |
| `pairs.jsonl` | Group key, pair key, intervention type, task type, and observation digest | Auditing and statistics by the evaluator |
| `manifest.json` | Generator version, provenance statement, shard address, file digests, and counts | Reconstruction and verification |

Pass just one observation row to the predictor. Exclude split names, filenames, row numbers, supervision, the other observation in the pair, indices, and digests from the features. Set aside whole groups from the training split for development. Fix the protocol before evaluating on the holdout split. Anyone can reconstruct the generator and labels from the public materials. Holdout isolation depends on the experimental procedure and cannot guarantee secrecy.

### In-memory use

The example below uses integer arithmetic to test intersections with box faces and illustrates row order and scoring. In an experiment, you can replace `trace(obs).label` with your own prediction for a single observation. If you receive the four byte strings from an external source, use `verify_bundle` to check the complete set first. Never accept unfamiliar data solely because it parses correctly.

~~~python
import json
from ray_pairs import Observation, get_shard, score_shard, trace, verify_bundle

part = get_shard("train", 0)
verify_bundle("train", 0, part)
answers = []
for line in part["observations.jsonl"].splitlines():
    obs = Observation.parse(json.loads(line))
    answers.append(trace(obs).label)

counts = score_shard("train", 0, answers)
assert counts["pairs"] == counts["both_correct"] == 144
assert counts["rows"] == counts["correct"] == 288
~~~

The scorer accepts only a list or tuple in canonical row order. It rejects missing or extra entries and invalid classes. Preserve row order when submitting predictions. The labels alone cannot reveal that a complete sequence has been reordered. `both_per_group` records the number of correct pairs in each group out of 6. We recommend comparing differences within groups and leaving out each group in turn to check whether the conclusion reverses. Do not treat the two observations in a pair as independent samples.

## The five-point marker and the decision rule

The camera is at the origin and looks along the positive z-axis. Positive x points right and positive y points up. All distances use the same unit. Every observation value must be an integer with an absolute value of at most one million. Floating-point numbers and booleans are rejected.

- In `camera = [n,f,h,v]`, the near and far plane distances n and f are positive and satisfy n < f. The tangents of the horizontal and vertical half-angles of view are h/16 and v/16, respectively.
- `marker = [x,y,z,rx,ry]` places the center and four endpoints at depth z. The two horizontal endpoints are offset from the center by ±rx along the x-axis, and the two vertical endpoints by ±ry along the y-axis. Both radii are positive.
- `boxes` contains three closed boxes. The array `[x0,y0,z0,x1,y1,z1]` lists the three lower bounds followed by the three upper bounds. Each box has positive extent along all three axes, and its depth interval lies between the near and far planes, inclusive.

A point (X,Y,Z) lies inside the view frustum if it satisfies all three inequalities `n ≤ Z ≤ f`, `16|X| ≤ hZ`, and `16|Y| ≤ vZ`. A point is occluded if the closed line segment from the origin to the point touches any closed box. Tangency and contact at an endpoint both count. A box entirely behind the target does not occlude it. Count a point only once even if several boxes occlude it. If fewer than three points are clear, the marker is invisible (N). Otherwise, divide the projected image width into thirds and classify the marker by the horizontal position of its center. The label is left (L) if `48x < −hz`, right (R) if `48x > hz`, and center (C) on or between the two boundaries. The five-point count does not directly measure the fraction of a continuous area that is visible.

The two solvers share only their data structures. `project` first clips each box at the marker depth, then uses rational arithmetic to construct the convex hull of the projected corners of the clipped box. For a convex box at positive depth, this hull is the projection of the box. `trace` uses integer arithmetic to enumerate intersections between the segment and the six faces. Since the viewpoint lies outside the box, any intersection must first touch a boundary face. For each observation, the two solvers must agree on the label and the states of all five points. The point order is center, left, right, bottom, top. The symbols `+`, `-`, and `*` indicate clear, occluded, and outside the frustum, respectively. Neither observations nor labels store these states.

## Split and template reuse checks

The generator draws integers from a fixed SHA-256 counter stream and rejects the range of remainders that would introduce bias. It does not depend on system time, floating-point random distributions, or the dictionary hash seed. To check how the splits differ, the audit derives each intervention directly from the two observations in the pair. It matches boxes as an unordered multiset to identify the object that changed and the coordinates involved.

| Intervention signature | Training pairs | Holdout pairs | Geometric change |
|---|---:|---:|---|
| lateral | 384 | 0 | Change only the horizontal or the vertical coordinate of the marker |
| slide_depth | 96 | 0 | Translate a closed box along the depth axis |
| shift_xy | 96 | 0 | Translate one box along both image-plane axes at once |
| field | 0 | 96 | Change only the horizontal or vertical field of view |
| range | 0 | 48 | Change only the marker depth |
| lateral_range | 0 | 48 | Change the horizontal coordinate and depth of the marker together |
| front | 0 | 48 | Move only the near face of a box while its center stays behind the marker |
| shift_one | 0 | 48 | Translate one box along a single image-plane axis |

In joint occlusion problems, the invisible observation must have a specified number of essential occluders. A box is essential if removing that box alone restores visibility. The training split requires two essential boxes, and the holdout split requires three. Frustum boundary problems distinguish moving the marker from narrowing the field of view in combination with partial occlusion.

The main audit maintains a registry across shards in a fixed order. It ignores box order when checking for exact duplicate observations and rejects any repeated row. To construct the canonical key for the ray through the marker center, it removes signs, puts the horizontal and vertical axes in canonical order, and divides out the greatest common divisor. This key deliberately ignores marker size and distractors. The box layout key is invariant to box order, reflection, swapping the horizontal and vertical axes, and uniform scaling. Either key may recur only within the same counterfactual pair. In the current version, 1728 observations yield 1338 canonical ray keys and 1152 canonical layout keys. The readback tests also rebuild shards independently in different orders, then check pairing and split isolation from the exported contents.

These checks rule out repetition across splits under the listed equivalence transformations and prevent overlap in intervention signatures. The splits still share mathematical definitions and sampling ranges. Similar geometries, numerical scale, and correlations between box shapes and classes may still offer shortcuts. The experiment cannot establish recognition ability in natural scenes.

## Three checks by hand

1. **Discarding the signs of offsets can merge inputs with different labels.** Use camera `[1,200,16,16]` and marker `[0,0,96,12,8]`. Keep two boxes fixed at `[2,-1,23,4,1,25]` and `[-1,5,71,1,7,73]`. They occlude the right and top endpoints, respectively. Change the third box from `[5,-1,47,7,1,49]` to `[-7,-1,47,-5,1,49]`. In its first position it also occludes the right endpoint. In its second position it occludes the left endpoint instead. The number of clear points drops from three to two, changing the label from C to N. The center stays clear in both observations. The two observations become indistinguishable if the representation keeps only box dimensions, depths, and the absolute values of the relative projected offsets at the box midplanes. In the fixed release, this collision occurs in 0 training pairs and 48 holdout pairs. A deterministic predictor using only this representation can get at most 240/288 holdout pairs correct.
2. **A box can extend to the marker even when its midplane lies behind it.** Use the same camera and marker, with the other two boxes entirely behind the marker. The box `[-15,-10,96,15,10,104]` touches all five points exactly at the marker plane, giving N. Moving only the near face from 96 to 97 leaves all five points clear, giving C.
3. **Changing the field of view can change the direction label.** Use marker `[36,0,96,12,8]` with all three boxes behind it. At h=16, `48×36 > 16×96`, giving R. At h=18, the projection falls exactly on the boundary, giving C. All spatial coordinates stay the same.

## Resources and license scope

During reconstruction, the program caches only the rows of one shard, a few byte strings for verification, and the geometry registry shared across shards. It runs on a single thread using the standard library. On Windows it uses the larger of the process’s peak working set and peak committed memory. On Linux and macOS it uses the process’s peak resident memory. It polls at group and shard boundaries and stops at 80 MiB to leave headroom within the 90 MiB budget. Polling cannot enforce a hard limit at the operating system level. Peak memory measurement is unavailable on other platforms. Run reconstruction in a lightweight, separate process. Avoid using an interpreter that already consumes substantial memory.

For this version on Windows with Python 3.14.3, two complete in-memory reconstructions took about 1.33 CPU seconds in total and used about 27.4 MiB of peak memory. The 16 tests include 1200 random cases, recomputation of every row, checks for geometry reuse, and negative controls for tampering. Peak memory during testing was about 40.4 MiB. Speed and memory use vary by machine and interpreter. These measurements describe generation and verification for this version. They do not measure model performance.

See [SCOPE.md](SCOPE.md) for the scope of the license.
