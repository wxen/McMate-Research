# Clearance

[简体中文](README.zh-CN.md) · [Data card](../DATA_CARD.md) · [License](../LICENSE)

A route can end far from a threat while passing directly through it. A route that avoids the closest threat can lead straight to another one. Clearance separates these two errors with paired, fully specified plane geometry.

## A worked example

Start at **(0, 0)**. One threat stays at **(−6, 0)**. Both routes finish more than 24 units from either threat in the cases below.

| Route | Visit in order |
| --- | --- |
| A | (24, 0) → (24, 18) → (−8, 18) → (45, 10) |
| B | (24, 0) → (24, −18) → (−8, −18) → (45, −10) |

Move the other threat around a circle of radius 18 while leaving everything else fixed.

| Other threat | Eligible routes | Decisive observation |
| --- | --- | --- |
| (0, 18) | B | The second horizontal leg of A goes through the threat. |
| (0, −18) | A | The corresponding leg of B crosses the threat. |
| (−18, 0) | AB | Both routes clear both points. |
| (18, 0) | NONE | The shared first segment crosses the threat. |

Every listed corner passes the four-unit check. Checking corners alone gives AB four times. The example illustrates the rule and is separate from the scored inputs.

## Rules

Coordinates are integer pairs [X,Z]. Join the origin and successive points of each route by closed straight segments. The last point is its destination. Use ordinary Euclidean distance. Two stationary point threats are known. A route qualifies if all these conditions hold for **each** threat.

1. Every position on every segment stays at least 4 units away, including the start, turns and endpoint.
2. The endpoint is at least 24 units away.

Equality passes. The answer is the set of qualifying routes, written as exactly one of `A`, `B`, `AB` or `NONE`. There is no speed, ranking or tie breaker. All coordinates and distances are public. This analytic task makes no claim about terrain, moving targets, contact damage or whether a game agent can follow a route.

## Data and related questions

Each line in [train.jsonl](train.jsonl) or [dev.jsonl](dev.jsonl) is one family. Its fields are `family` (opaque identifier), `origin`, `near`, `routes` (A, then B, excluding the shared start), `far` (four alternatives), and `answers` in the same order as `far`. Each state contains only one of the four farther threats. Its starting distance is constant within a family. Each answer occurs once. Treat related views as paired observations.

| Split | Construction blocks | Families | States | Presentations in both orders |
| --- | ---: | ---: | ---: | ---: |
| Training | 128 | 512 | 2,048 | 4,096 |
| Public development | 32 | 128 | 512 | 1,024 |

Half of each split varies the terminal condition while every segment clears both hazards. The other half varies passage through the interior of segments while every endpoint qualifies. In this second half there are 128 training and 32 development pairs of families with identical origins, endpoints, threats and route order. The intermediate bends change. The two single-route answers exchange places, while AB and NONE stay fixed. This comparison holds the information available to an endpoint-only method constant.

A construction block is four related layouts generated together. No block is split. No two families share their pair of routes up to translation, square symmetries and route exchange. The layouts come from a small number of parametric constructions. Route lengths, turns and orientations have regularities. Templates recur in development. Success can reflect a shortcut. Development questions and labels are public and are useful for calibration, debugging or error analysis. They do not constitute a blind test.

## Run offline

Use Python 3.11 or later from the repository root. There are no additional dependencies or network calls.

```sh
python -I -B -X utf8 clearance/build.py
python -I -B -X utf8 clearance/audit.py
python -I -B -X utf8 -m unittest discover -s clearance -v
python -I -B -X utf8 clearance/score.py --split dev controls
```

[build.py](build.py) checks the released bytes by reconstruction. To materialize a second copy, pass `--write new-directory` where the destination does not exist. It generates every parameter combination in each split without outcome-based resampling. The answer calculation projects each threat onto each line, clamps the projection to the segment and compares squared distances with integers. [audit.py](audit.py) independently minimizes the squared-distance quadratic on the unit interval. It reads both splits, rejects label, schema or coverage errors and checks equivalent layouts. Among accepted route-state pairs the four-unit boundary is reached 24 times in training and 16 in development. The same counts hold for the 24-unit boundary. The two counts can overlap.

### Present one isolated question

```sh
python -I -B -X utf8 clearance/score.py --split train emit train-prompts.jsonl --labeled
python -I -B -X utf8 clearance/score.py --split dev emit dev-prompts.jsonl
python -I -B -X utf8 clearance/score.py --split dev score responses.jsonl
```

Output files must be new. The fixed prompts use Simplified Chinese. Pass only `system` and `question` to the model. Keep the identifier with the evaluator. Use a fresh context for each presentation. Keep siblings and answers hidden during a scored run. Do not train on development prompts if you plan to report a development result.

One UTF-8 response record per line contains exactly `id` copied from the presentation and `answer` containing the model's answer. For example, with the placeholder replaced by an actual identifier,

```json
{"id":"<presentation id>","answer":"B"}
```

Unrecognized answers, wrong types, extra whitespace inside answers and missing records count as misses. Duplicate IDs, unknown IDs, malformed JSON, duplicate fields, blank lines or unexpected fields stop scoring. Input order is irrelevant.

### Interpret the counts

[score.py](score.py) reports integer counts. Divide `valid` and `correct` by all presentations for coverage and accuracy. Use all states as the denominator for `forward_correct`, `reversed_correct`, `fully_answered_pairs`, `order_consistent_pairs` and `twice_correct_states`. Order consistency maps a reversed A back to B and vice versa. AB and NONE retain their labels. Both responses must be valid. A pair can be consistent while both answers are wrong. A fully correct family requires all eight responses to be right. For uncertainty estimates preserve whole construction blocks and report the split, sample denominator, incomplete records, model settings and prior exposure.

| Rule control | Both orders correct in development | All four states correct in both orders |
| --- | ---: | ---: |
| Ignore the farther threat | 128 / 512 | 0 / 128 |
| Check only destinations | 320 / 512 | 64 / 128 |
| Check destinations and listed vertices | 320 / 512 | 64 / 128 |
| Enforce only four-unit clearance | 320 / 512 | 64 / 128 |
| Exact reference | 512 / 512 | 128 / 128 |

These are deterministic controls. None is a measured language model score. The release contains constructed questions, exact labels, public readers and tests. It contains no player sessions or teacher-model responses.
