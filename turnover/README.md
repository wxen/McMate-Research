# Turnover

[简体中文](README.zh-CN.md) · [Data card](../DATA_CARD.md) · [License](../LICENSE)

A bag holds eight units at the start and thirteen at the end. At least six arrived during that interval. How many units must have left?

At least one. Five arrivals would explain the increase by themselves. Once a sixth arrival is established, one departure is unavoidable. Seven arrivals and two departures also fit. The snapshots leave the actual number of departures open.

This task checks whether a model changes its inventory calculation when the available evidence changes. The endpoints-only control gets 1,111 of 1,175 weighted development occurrences right. It fails every one of the 41 development comparisons in which the additional evidence changes the answer. A single weighted accuracy hides that error.

## Files

| File | Role |
| --- | --- |
| [observations.csv](observations.csv) | 796 numeric bins from one completed observation period, including multiplicities |
| [train.jsonl](train.jsonl) | 2,048 synthetic practice examples across 512 endpoint groups |
| [tool.py](tool.py) | Question generator, practice builder, rule controls and scorer |
| [audit.py](audit.py) | Independent enumeration of minimum feasible flows and checks on the bins and splits |
| [test_tool.py](test_tool.py) | File, interface, counting, corruption and scoring tests |

Python 3.11 or later with the standard library is sufficient. From the repository root run

```sh
python -B -I -X utf8 turnover/audit.py
python -B -I -X utf8 turnover/test_tool.py
python -B -I -X utf8 turnover/tool.py controls --split dev
python -B -I -X utf8 turnover/tool.py controls --split reference
```

## Rule and proof

Consider a single item over an interval. The starting count is **A**, the ending count is **B** and the stipulated lower bound on incoming units is **F**. Both flows are unbounded nonnegative integers. The only other constraint is conservation.

```text
B = A + I - O
I >= F
I >= B - A
I_min = max(F, B - A)
O_min = I_min - (B - A)
```

The two lower bounds on I follow from the stipulated receipts and nonnegative O. Choosing the larger lower bound attains a feasible pair of flows. Every extra incoming unit requires another outgoing unit. The two minima are attained together. For an independent check, the audit tries integer arrivals starting at F until the first feasible departure count. F + B arrivals always suffice.

The calculation is conditional on F. A transfer, transformation, drop, equipment change or measurement mismatch might affect an inventory count. These numbers cannot establish which action took place, whether it was wise, or whether an amount was eaten, used, lost or destroyed.

## How the numeric table was formed

The source is a closed survival experiment with one automated actor. A restricted reader projected native game counts. Three interval implementations using that reader produced the same canonical table. This checks the aggregation. Verification of the source instrumentation would require separate evidence. The underlying game log is private.

1. Quarantine the entire tick of every death. Keep successive snapshots within the same life. Exact duplicates at one tick count once. A time reversal or conflicting same-tick snapshot fails extraction.
2. Require exactly 600 game ticks between snapshots and positive health at both endpoints. Exclude intervals with a recorded dimension change including either endpoint, or with a recorded hurt or pickup at either endpoint. Of 960 snapshots, 954 adjacent same-life intervals were possible. Five transitions and 22 endpoint conflicts left 927 intervals. One had no item observations.
3. For each remaining interval, take the union of item types in the two inventories and in recorded full pickups strictly between them. Count an absent endpoint as zero. An interval can contribute many rows. Items absent from both endpoints and from all receipts are unobserved.
4. For one item, take the largest recorded pickup amount at each game tick and add those maxima. Also sum every recorded amount. Drop identity, time, item type and order. Group equal numeric tuples and count occurrences.

The CSV has no header. Each row holds five base-ten nonnegative integer fields in the following order, separated by commas and terminated by LF.

| Field | Meaning |
| --- | --- |
| `start` | Count at the earlier snapshot |
| `end` | Count at the later snapshot |
| `floor` | Sum of per-tick maxima, used as the stipulated F in one question |
| `raw` | Sum of all receipt amounts, used only for sensitivity checks |
| `count` | How many item-intervals share the four numbers |

Using the maxima as F assumes that at least the maximum recorded quantity per item and tick actually arrived and that these amounts can be credited across ticks. Multiple genuine pickups at one tick can exceed the maximum. Duplicate reporting across ticks or mismatched counters can invalidate the assumption. The numeric questions explicitly stipulate the floor. Treat the raw sum as a separate hypothetical input.

Across 23,522 item-intervals, the sum of conditional outgoing minima is 7,462 units. Setting F to zero gives 2,848. Using all recorded amounts gives 7,473. The raw sum differs from the per-tick calculation in 15 occurrences, of which four change the lower bound. In 155 occurrences the conditional minimum requires departures despite a flat or rising count. These totals aggregate different items. They do not measure value.

## Training and evaluation

Practice uses synthetic counts. Each JSON line contains `start`, `end`, `floor` and `answer`. The answer is the ordered pair [minimum incoming, minimum outgoing]. The builder reserves all observed endpoint groups first. It then selects 256 increasing, 192 decreasing and 64 flat endpoint pairs by a fixed hash ranking on integers from 0 to 256. Each yields four bounds, including zero. For all 256 increasing endpoint pairs, the bounds include zero, equality with growth and a value above it. All 255 pairs with growth of at least two units also have a strictly positive bound below growth. A rule that mistakes any positive bound for the exact inflow fails those 255 questions. The fixed templates can reward shortcuts. The observations have a wider numeric range.

The observation file supplies two **public** subsets. Sort each pair of endpoints as lo and hi. Hash the ASCII string `turnover-v1|lo|hi` with the actual decimal numbers substituted. Interpreting the full SHA-256 digest as an unsigned big-endian integer, remainder zero modulo five selects development. Everything else forms the reference subset. Reversed endpoints remain together. The practice data shares no unordered endpoint group with either subset.

| Subset | Unordered groups | Ordered families | Source rows | Weighted occurrences | Unique questions with masks | Changed pairs | Stable pairs | Observed flip families |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Practice | 512 | 512 | 2,048 | 2,048 | 2,048 | 1,025 | 511 | 320 |
| Reference | 463 | 540 | 626 | 22,347 | 929 | 136 | 253 | 28 |
| Development | 132 | 149 | 170 | 1,175 | 267 | 41 | 77 | 2 |

Each source row has a question using its recorded or generated F. Its masked counterpart uses the same endpoints and F = 0. Submit one answer per distinct triple. A single masked question can support several comparisons and may itself be a source row. An observed flip family requires two source rows with the same ordered endpoints and different answers to whether any outflow is mandatory. Constructed masks cannot create such a family. The practice column uses its synthetic source rows for that calculation.

Endpoint grouping prevents direct endpoint reuse. Adjacent intervals still share snapshots, different items in one interval can be in different subsets, and repeated occurrences are dependent. The entire observation table comes from one experiment. Development has only two observed flip families. Report counts with the split. Avoid an independent-trials interpretation, confidence estimates based on rows or claims of skill in survival.

## Challenge by arithmetic equivalence

A common shift of both endpoints leaves the correct answer unchanged. In the standard subsets, 1,439 practice, 169 reference and 78 development keys remain after grouping source rows by (signed net change, F). Keys can recur across subsets. The score `complete_arithmetic_groups` requires every source row in a key to pass. `positive_below_growth` isolates the 255 practice, eight reference and three development inputs with a strictly positive bound below the net increase.

For a stricter check, `--challenge` selects one original question per key absent from both practice and the other observation subset, including their masks. Among source questions with the same eligible key it keeps the smallest hexadecimal ID. It does not generate any masked questions. The reference challenge has 76 questions, the development challenge 22. The endpoints-only control solves 11 and two respectively. This selection deliberately changes prevalence. The challenge questions are a subset of the ordinary schedule. Reuse those answers when available and filter to the challenge IDs before scoring. Do not count a second evaluation on the same items as new evidence.

```sh
python -B -I -X utf8 turnover/tool.py questions --split dev --challenge
python -B -I -X utf8 turnover/tool.py score --split dev --challenge --predictions challenge.jsonl
```

## Interface

```sh
python -B -I -X utf8 turnover/tool.py examples
python -B -I -X utf8 turnover/tool.py questions --split dev
python -B -I -X utf8 turnover/tool.py score --split dev --predictions predictions.jsonl
```

Use UTF-8 when saving output. The `training` command emits the exact bytes of the compact practice file on standard output. The `examples` command emits supervised Simplified Chinese practice packets. The `questions` command accepts `practice`, `reference` or `dev` and omits labels. Give a model only the `system` and `question` strings. Keep `id` for joining responses. Report model version, decoding settings, any exposure and whether arithmetic tools were available.

Submit one JSON object per line with exactly `id` and `answer`. Copy the ID from the corresponding packet and put the parsed two-integer array in `answer`. For example, the introductory problem would use this shape with its actual ID.

```json
{"id":"replace-with-packet-id","answer":[6,1]}
```

Represent a failed response with `null` or omit the entire record. A missing answer field, extra field, string, negative, boolean or floating-point array member makes a joined response invalid. Missing and invalid answers count as incorrect. Invalid JSON, duplicate fields, unrecognized IDs and repeated IDs reject the score file.

The score reports exact answers among unique questions, source rows and weighted source rows. A changed or stable pair passes only when both its positive-floor and masked questions pass. An observed flip family requires all source answers for its ordered endpoints. The two group scores require all source and masked questions for the corresponding ordered or unordered endpoints. An empty denominator provides no evidence. The controls expose the exact rule, the rule ignoring F, a rule treating positive F as exact and an always-zero answer. All answers and splits are public.
