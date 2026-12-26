# McMate Research

[简体中文](README.zh-CN.md) · [Data card](DATA_CARD.md) · [License](LICENSE) · [GitHub](https://github.com/wxen/McMate-Research) · [Gitee](https://gitee.com/fruit-whisperer/mcmate-research)

When should a game agent change its decision? These benchmarks pair situations that differ in one relevant condition. The agent might need to save material for a later commitment, reconsider a route after a receipt expires, or notice that one object now blocks a target. Each task has a programmatic solution and an offline check.

## Choose a starting point

| Goal | Start here | Unit of evidence |
| --- | --- | --- |
| Decide whether a delivery survives a full bag and a deadline | [Orders](orders/README.md) and [scorer](orders/orders.py) | 7,200 training questions and 6,720 development questions in overlapping families |
| Detect outflow hidden by incoming items | [Turnover](turnover/README.md) and [scorer](turnover/tool.py) | 796 numeric observation bins, 2,048 separate synthetic practice examples |
| Check an entire route against two threats | [Clearance](clearance/README.md) and [order checks](clearance/score.py) | 512 training and 128 development families, four states each |
| Distinguish a return, a fall and later damage | [Footing](footing/README.md) and [scorer](footing/tool.py) | 132 matched settings, 59 distinct questions, 23 reversal pairs |
| Choose a meeting point from measured movements | [Rendezvous](rendezvous/README.md) and [paired scorer](rendezvous/tool.py) | 16 controlled fixtures, 32 actions, 128 diagnostic prompts |
| Plan batches with substitute ingredients | [Batches](batches/README.md) and [paired scorer](batches/tool.py) | 768 pairs, three representations, four layouts per state |
| Allocate materials across outstanding orders | [Promises](promises/README.md) and [shortcut checks](promises/controls.py) | 768 three-state families with changing and stable answers |
| Recount paired choices | [Courier paired statistics](courier_stats/README.md) | Family-level comparisons from your own records or an artificial demonstration |
| Train on decisions that must change | [Courier](courier/README.md) and [reference policies](courier/controls.py) | 768 pairs, 1,536 states, eight kinds of change |
| Train a four-choice model | [Course](course/README.md) and [generator](f3_train/README.md) | 8,192 supervised examples in 4,096 pairs, plus 1,024 separate calibration inputs |
| Test inventory commitments | [F3](f3/README.md) and [analysis plan in English](f3/PREREG.en.md) | 192 events, each with nine presentations |
| Test routing and stale information | [F4](f4/README.md) and [analysis plan in English](f4/PREREG.en.md) | 192 events, each with nine presentations |
| Test a sequence of actions | [Closed resource flows](flow/README.md) | 24 puzzles in six families, each run under two conditions |
| Test what a change in geometry reveals | [Geometry](geometry/README.md), [eight views](geometry/ray_equiv/README.md) and [linear probes](geometry/linear/README.md) | 576 training pairs and 288 held-out pairs |

The questions are constructed. Turnover uses counts from one survival experiment. Footing and Rendezvous use measurements from controlled game tests. Scores measure behavior under the stated rules. An end-to-end survival claim needs separate evidence from an actual game. The commercial application, game mod, private source code and game assets are outside this release.

## Reproduce a result

Run the examples from the repository root with Python 3.11 or later. They use the standard library and work offline on a CPU. The flow examples also support Python 3.10.

```sh
python -I -B -X utf8 verify.py
python -I -B -X utf8 -m unittest discover -s flow -v
python -I -B -X utf8 flow/flow.py step shaft0 A
python -I -B -X utf8 flow/flow.py step shaft0 A A
```

The first two commands check the file manifest and the flow rules. The last two show a starting question and the next question after choosing A. Pass the cumulative action letters as the last argument for longer trajectories. Give the model only the returned `system` and `question` fields. Reserve the output of `python -I -B -X utf8 flow/flow.py labels` for offline audits.

The flow tasks cover ascent, crafting, fuel allocation, caching, conversion and water collection. Condition B adds the immediate item deficits after each choice. Travel costs and future commitments still require planning. The graph contains 3,014 case-specific states and 6,064 directed transitions. Among the states, 103 already satisfy the goal, 1,569 can still reach it and 1,342 cannot.

### When one extra unit of capacity matters

[Orders](orders/README.md) follows a bag with five slots. A shipment that fits the last partial stack leaves space for the next material. Rejected items never come back. A simple rule gets 6,592 of 6,720 development questions right, yet fails every three-limit test where the decision should stay the same. Score all three limits together and check stable decisions separately.

### Reading the evidence behind an inventory change

[Turnover](turnover/README.md) asks for minimum possible inflow and outflow. An inventory that rose by five despite at least six arrivals must have lost at least one unit. On the public development subset, ignoring arrivals solves 1,111 of 1,175 weighted occurrences but fails all 41 comparisons where a new bound changes the answer. Report both results. Each unique question needs just one response.

```sh
python -B -I -X utf8 turnover/audit.py
python -B -I -X utf8 turnover/test_tool.py
python -B -I -X utf8 turnover/tool.py controls --split dev
```

### Checking the route between its corners

[Clearance](clearance/README.md) keeps the start and two routes fixed while a second threat moves around the start. A route can pass through the threat even when every listed point clears it. On the 512 development states, checking only the nearest threat solves 128 in both orders. Checking just the vertices and destination solves 320. These counts come from rule controls. An independent integer calculation verifies all 2,560 state labels.

```sh
python -I -B -X utf8 clearance/build.py
python -I -B -X utf8 clearance/audit.py
python -I -B -X utf8 -m unittest discover -s clearance -v
python -I -B -X utf8 clearance/score.py --split dev controls
```

### Comparing two responses to a fireball

[Footing](footing/README.md) asks when a player first took damage relative to projectile removal, which side lost height, and which response a stated rule favors. In 56 recorded executions the actor descended without any observed loss of the original support. Keep those events separate. Score each distinct text once and check both orders together.

```sh
python -I -B -X utf8 footing/tool.py verify
python -I -B -X utf8 footing/test_tool.py
python -I -B -X utf8 footing/tool.py export
```

### Meeting at a landmark

A player gives a landmark and an offset. A companion can stay put or walk three blocks down a slope. [Rendezvous](rendezvous/README.md) changes the meeting point, swaps the two options and tests whether showing both estimated endpoints changes the decision. Each fixture requires four correct answers together for each presentation. Give the model only the exported `prompt` value. The scorer keeps incomplete attempts in the denominator.

```sh
python -I -B -X utf8 rendezvous/tool.py verify
python -I -B -X utf8 rendezvous/test_tool.py
python -I -B -X utf8 rendezvous/tool.py export
```

### Batch planning with alternative ingredients

```sh
python -I -B -S -X utf8 batches/tool.py verify
python -I -B -S -X utf8 batches/tool.py controls
```

The [Batches guide](batches/README.md) shows how to create disjoint panels, export one prompt at a time and score two readers on identical questions. The data include raw inputs, normalized counts and a separate table-reading condition. A greedy allocator solves 553 of 768 training pairs, so inspect its errors before interpreting a high aggregate score.

### Orders and paired choices

```sh
python -I -B -S -X utf8 promises/controls.py
python -I -B -S -X utf8 courier_stats demo
```

The first command counts how often shortcuts solve a whole Promises family. The second checks paired statistics on an artificial Courier panel. Neither tool calls a model.

### Geometry and occlusion

```sh
python -I -B -S -X utf8 geometry/check.py --full
```

This check verifies six shards, tests invariance across eight views and reproduces three linear probes. A pair scores only when both observations are classified correctly. Adding five precomputed occlusion flags increased accuracy from 84 to 226 of 288 held-out pairs. Both probes missed all 48 joint-occlusion pairs. The [432 four-way controls](geometry/center/README.md) help explain the failure and stay out of training and model selection.

## Keep training and evaluation separate

- **Orders.** Use [train.csv](orders/train.csv) for supervised training. Freeze one answer per [development question](orders/dev.csv). The [offline tests](orders/test_orders.py) reconstruct the labels and check that the two panels share no normalized quantity signatures.
- **Batches.** Use [train.jsonl](batches/train.jsonl) for training. The [generator](batches/README.md) checks for overlapping net orders even when materials are renamed. Keep all 24 prompts in a family together.
- **Promises.** Train from [promises/train.jsonl](promises/train.jsonl). Run `python -I -B -S -X utf8 promises/promises.py verify` and use the [grouped exporter](promises/README.md). Keep all states, presentations and layouts of each family together. No public evaluation split.
- **Courier.** Use [courier/train.jsonl](courier/train.jsonl) for supervised training. Run `python -I -B -S -X utf8 courier/examples.py menu --limit 1` to inspect a pair. This series has no public evaluation split.
- **Course.** Load only `course/train/part-*.jsonl` for supervised training. The calibration split uses a different schema. The [training guide](f3_train/TRAINING.md) and [independence checks](f3_train/INDEPENDENCE.md) explain how pairs and overlap checks work.
- Each of F3 and F4 has three conditions and three surface variants per event, for 1,728 requests per suite. Present one request at a time. Group all nine presentations by event for statistical analysis. The original [F3](f3/PREREG.md) and [F4](f4/PREREG.md) preregistrations define the primary comparisons.
- The questions retain their original language. Translating or rewriting an input changes the measurement. Public reference answers and audit files can expose the evaluation set. Disclose any such exposure and use independent held-out tasks for subsequent claims.

## Use and redistribution

The [McMate Noncommercial Research License](LICENSE) permits noncommercial development, training, closed-source integration, demonstrations and free redistribution subject to its terms. You can keep your source, modifications and trained weights private. When redistributing covered material, include the license, keep attribution and required notices, and identify your changes. The license restricts commercial use, so the project falls outside the [OSI Open Source Definition](https://opensource.org/osd).

<a name="商业许可"></a>
## Commercial licensing

For commercial development, sales, paid hosting or paid APIs, obtain separate written permission before using the covered material. Open an inquiry on [GitHub](https://github.com/wxen/McMate-Research/issues) or [Gitee](https://gitee.com/fruit-whisperer/mcmate-research/issues). Include the dataset, version and general use case. Keep personal information, credentials and business secrets private. An inquiry alone grants no permission.

## Cite and contribute

Cite wxen, *McMate Research*, with the dataset, Git tag and commit. Report inference settings, completion rate, denominators, early stopping rules and exposure to training material. See [Contributing](CONTRIBUTING.md) for the repository language policy and verification procedure.
