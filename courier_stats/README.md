# Courier paired statistics

[简体中文](README.zh-CN.md) · [Training data](../courier/README.md) · [Data card](../DATA_CARD.md)

This Python 3.11+ tool recomputes the family comparisons for two-state Courier panels on a CPU. It uses only the standard library. A family contains two situations, the same four offers and **two different correct actions**. Getting one endpoint right earns one correct endpoint. A double hit requires both. The family is the unit of the primary comparison.

Use the included artificial score generator or supply private records. The example runs without weights, network access or model calls. The [public training set](../courier/train.jsonl) contains no evaluation panel or model outputs.

## Quick start

Run the following commands with Python 3.11 or newer from the trusted repository root. For an isolated interpreter use `python -I -B -S -X utf8 courier_stats demo`.

```sh
python -B -S -X utf8 -m courier_stats demo --blocks 1 --seed 7
python -B -S -X utf8 -m unittest courier_stats.test_recount courier_stats.test_custody
```

`demo` generates one to eight balanced blocks of 96 numerical pairs. It constructs offers with a known switch, checks winners by feasibility and fee, and scores them using small randomly drawn linear rules. The toy rules see one state at a time, use no target or change-axis input and drop current constraints on the shared mask. L also receives artificial row and letter biases. The nine names label different coefficient draws. They carry no training effect in this example. Different seeds do not imply independent fixtures. Opposite integers can give the same generated families, and a larger block count can reuse the same prefix. Keep the Python version and seed when comparing demonstrations.

For byte-preserving shells, the following commands read and write UTF-8 on standard streams. Each process works in memory.

```sh
python -B -S -X utf8 -m courier_stats sample | python -B -S -X utf8 -m courier_stats report
python -B -S -X utf8 -m courier_stats sample | python -B -S -X utf8 -m courier_stats collapse | python -B -S -X utf8 -m courier_stats report
python -B -S -X utf8 -m courier_stats training < courier/train.jsonl
```

On shells that recode data, including older versions of Windows PowerShell, use the bytes API. The last line reads the public Courier training file.

```python
from pathlib import Path
from courier_stats import collapse, demo, report, training

synthetic = demo(seed=7, blocks=2)
full = report(synthetic)
small = report(collapse(synthetic))
assert full["comparisons"] == small["comparisons"]

# Optional exercise on an existing public training file.
training_summary = training(Path("courier/train.jsonl").read_bytes(), seed=7)
```

`sample` emits only generated score records. `report` returns one JSON summary. `collapse` converts family rows into paired block counts, dropping individual scores, targets, tie order, choices and axis. `training` reads the original 768 four-field Courier rows in order. It checks the two states, single changed field, offers, numeric ranges, distinct prices, labels and quotas before reporting toy statistics. Use the v0.4 release checker separately for vocabulary, structural uniqueness and provenance. No training record is printed. Both the demo command and the training adapter label their summaries with the unfitted policy and seed.

## Keep private records local

Every threshold is **conditional arithmetic** on the panel you supply. The report labels this basis explicitly. You can repeat one balanced block four times, give its rows new positions and satisfy the size and quota checks. Those four copies still contain one block of information. In a constructed example this changes a Holm value from 0.25 to about 0.00000763 without a single new observation. The result cannot establish a release order, model run, or independent sampling.

Before using validation or sealed data, bind each underlying family to one local opaque 32-byte handle. Allocate a single handle per actual family and reuse that handle when checking for accidental copies. Pass the ordered list to `report(data, family_ids=handles)` or `collapse(data, family_ids=handles)`. Repeated handles fail. The array stays local and cannot be supplied for an aggregate input. The caller must check that each handle matches its row, masks, source, endpoints and views across arms. Separately check split disjointness, allocation, the tie rule, independence, and the order in which each partition was used. The tool cannot verify the origin of user-supplied handles.

**Block counts can reveal an answer.** A one-family tail with known choices can expose both target positions. By default `collapse` refuses a partial block. Use `allow_partial=True` in Python only for local analysis. `report` still accepts valid exploratory input. Even complete blocks can reveal small subgroups through differences between releases. Keep private summaries, axes, seeds, and comparison tables local unless a disclosure review covers the combined records. The tool never certifies anonymity.

## Exchange format

Use a single JSONL stream with a header followed by records. Require UTF-8 without BOM, LF after every line, no blank lines, at most 64 KiB per line and 16 MiB in total. Unexpected fields, duplicate keys, nonfinite numbers, Boolean counts and partial panels fail. The Python API raises `ValueError`. The CLI returns status 2 on rejected input.

The following invented table is a complete small input.

```jsonl
{"format":"courier-stats/1","kind":"totals","stage":"exploratory","families":12}
{"index":0,"n":12,"both":{"RF":2,"LF":1,"RS":0,"LS":1,"RP":1,"RG":4,"LG":3,"RG0":2,"RS0":0},"shared":{"RG/RF":1,"RG/RS":0,"RG/RP":0,"RG/RG0":2}}
```

The RG/RF contrast has three gains, one loss, one shared hit and seven shared misses. The two-sided exact p value is 0.625. This example illustrates arithmetic only. For example, marginal counts of 180 and 160 out of 384 imply a net of 20 whether the overlap is 0 or 160. Those overlaps imply 340 and 20 discordances respectively.

| Header field | Required value |
| --- | --- |
| `format` | `courier-stats/1` |
| `kind` | `scores`, `picks` or `totals` |
| `stage` | `exploratory` for 1–768 families, `demo` for complete blocks, `training` for 768, `validation` or `sealed` for 384 |
| `families` | Exact total number of distinct paired families, independent of arm and view counts |

Each stream covers one stage on one common panel. All nine arms must occur. The intended method labels refer to two readouts and four supervision conditions.

| Arms | Meaning in a model study |
| --- | --- |
| RF, LF | Frozen independent ranker and letter reader |
| RG, LG | Verified supervision with a directional loss |
| RS, LS | Globally shuffled ordered label pairs with the same loss |
| RP | Randomized orientation within verified pairs |
| RG0, RS0 | Verified and shuffled R fits without the directional term |

The motivating study used a local 0.8B model. A method label alone cannot verify an endpoint, optimization, inference precision, replay, family independence or allocation. The reader trusts the declared stage. Only externally designated validation and sealed panels receive threshold calculations. Never relabel a training or toy stream as held-out data.

### Family records

Supply exactly one row per family, in original block order. All indices start at zero. Use only these fields.

| Field | Meaning |
| --- | --- |
| `index` | Consecutive local position, starting at 0. No original identifier. |
| `axis` | 0–7 in order of stock A, stock B, reserve A, reserve B, deadline, terrain permission, chest permission and closure |
| `gold` | Two distinct semantic action indices in side order |
| `ranks` | Permutation of 0–3 indexed by semantic action. Rank 0 is cheapest before checking constraints. |
| `arms` | Object keyed by all nine arm names. Each value is `[side0,side1,mask]`. Supply the single shared masked menu once. |
| `tie` | Required only for `scores`. A permutation of 0–3 listing actions from highest to lowest priority. Use one independently fixed order across states, views, masks and arms. |

Except for `exploratory`, every consecutive block of 96 must contain all 12 unequal ordered winning positions per axis once and all 12 unequal ordered winning rank pairs per axis once. Keep whole families together. Reversing a side or renumbering an action in just one arm invalidates the pairing.

**Scores.** Each R side or mask is a vector of four semantic scores. For Y/N readouts use Y minus N per offer, with binary64 subtraction of returned binary32 logits. The optional `rank_yn(pairs)` helper checks four such pairs and returns this vector. Each L side or mask contains four vectors in view order. Each vector is in raw A, B, C, D order. Action `k` appears in row `k XOR v` and letter `k XOR [0,2,3,1][v]`. The tool undoes the letter map before applying the tie order. Use finite binary64 values, or integer literals up to 2^53 in absolute value. Keep full precision. R supplies one vector whose four views are identical by construction.

**Picks.** Supply one semantic index for each R side and mask. For L supply four **already aligned semantic indices** per side and mask, in view order. Ties must already have been resolved upstream. Omit `tie`. Picks support all double-hit contrasts but cannot identify ties or recover margin signs.

**Optional feasibility fields for scores.** Either supply both on every family or omit both. `valid` gives two nonzero four-bit masks. Bit `k` denotes feasibility of action `k`. `load` gives four integer weights from 3 to 81. Each equals twice combined material use plus minutes plus nine for each required permission and nine for passing through a named site. The fee-blind rule maximizes this weight among feasible offers using the same tie order. The reader checks optimality against supplied ranks and masks. Feasible sets must be nested on axes 0–6. A finite search checks whether some common pair of resource states and four offers could realize all four loads and both masks under the public Courier ranges. It cannot verify that these offers match the source ledger. Recompute from the actual states and offers before exporting scores.

### Aggregate records

Provide one row for the entire panel or one per consecutive block of 96. Only exploratory data can have a short last block. Use identical field sets in every row. Supply integer counts on disjoint sets of the same families across arms.

- `index` counts rows from zero. `n` is the row's family count. `both` gives the double-hit count per arm on view zero.
- Optional `shared` gives the number of families where **both arms** have a double hit. Use a consistent subset of `RG/RF`, `RG/RS`, `RG/RP`, `RG/RG0`, `RS/RS0`, `LG/LF`, `LG/LS`, `RG/LG`. Counts must fit both margins and their union must fit the panel.
- Optional `checks` has exactly five fields. `correct`, `reversed` and `robust` each map all arm names to ordinary endpoint hits, reversed families and double hits on all four views respectively. `cheapest` counts endpoint hits for always selecting rank zero. `retained` lists RG semantic identities retained from view zero on views 1–3. For this R design each entry must equal `2*n`, and R robust counts must equal ordinary double hits. A conflicting aggregate fails even if a numerical guard alone would pass.

Run `collapse` on `sample` to obtain a fully populated example. Totals cannot verify individual alignment, quotas, identities, ties, masks, axes or token boundaries. A single total cannot recover block sensitivity. Without overlaps only the net contrast and separate arm rates are available. Missing paired tables and unavailable decisions are null. A missing planned overlap prevents four-way adjustment. Missing check fields prevent a complete gate calculation.

## Reading the statistics

The arm rate is double hits divided by families. For each contrast the first arm is the reference for gains. From counts A, B and shared S, gains are A−S, losses B−S, and neither is n−A−B+S. Divide the net by n for the paired rate difference. Each original block also has within-block and leave-one-block-out net counts when available.

- `p_exact` doubles the smaller inclusive binomial tail on discordant families, capped at one. No discordances gives one. `p_holm` uses the ordered cumulative maximum across all four RG contrasts, including RG0. The code compares exact fractions before displaying floating-point values. Outside sealed testing these calculations are descriptive.
- `rate95` inverts binomial tails for a Clopper–Pearson interval. `difference95` is an additional conservative paired interval. Invert 97.5% intervals separately for the gain and loss probabilities, then subtract opposite limits. The union bound gives at least 95% coverage per contrast under independent identically distributed families. The numerical inversion uses 48 bisections. Intervals receive no across-contrast correction and play no role in gates.
- The exact test assumes independent fair discordant signs conditional on the design under the null. Quota dependence, common fitted weights, selection for changed answers and a single training seed limit population interpretations. These intervals cannot quantify training-seed variation or performance in play.
- `details` reports views, axes and numeric versus categorical subsets for family inputs. Mask hits count at most once per family because the targets differ. For each scored view, `positive_D` counts positive sums of the two within-state advantages of the correct action over the opposite target. `third_wins` counts cases where both advantages are positive yet another action prevents a double hit. Tied maxima use priority. Strict hits exclude tied endpoints. Full margin distributions and model calibration are outside the report.

## Decision arithmetic

Validation needs RG to have at least 16 double hits, more double hits than reversals, gains in net double hits of at least eight over each of RF, RS and RP, and at least the cheapest endpoint count minus 15. A failed screen stops the study. Separate calls cannot enforce the order of external releases.

On a sealed panel each of the first three comparisons needs net at least 20 and Holm-adjusted p strictly below 0.05. RG must also reach the best endpoint total among cheapest, RF, RS and RP, retain at least 615 identities on each alternate view, exceed each primary control's robust count, beat its reversals and achieve at least 25 double hits. The directional claim further requires the same comparison thresholds against RG0 and a strictly larger RG−RG0 gain than RS−RS0. All results are arithmetic on supplied records. The tool cannot authorize a release or substantiate a private model run.

### Read the decision safely

`directional` includes a **sign check** on the difference of two net counts. The four adjusted tests concern four individual comparisons. There is no interaction test or confidence interval for the interaction. A single family can change the sign. On a complete R panel the same read is reused across layouts. R retention is therefore fixed and R robust hits equal the ordinary double hits. Neither guard gives independent evidence of view stability for R. The uniform reference is a count floor. It is not a significance test.

| Evidence submitted | Computable result | Missing information |
| --- | --- | --- |
| Arm totals alone | Arm rates and net differences | Discordant counts and guards |
| Totals with some paired overlaps | Paired tables for those overlaps | Holm adjustment unless all four planned overlaps are present |
| All four planned overlaps without guards | Four adjusted tests | Overall primary and directional decisions |
| Complete block totals and guards | Conditional decisions for the declared stage | Family-level quota checks and identity |
| Family rows plus distinct local handles | Row checks and handle uniqueness | Provenance, true independence and disclosure approval |

The validation screen uses net counts and guards. It can be computed without overlaps. The sign check also needs only the relevant net counts. A missing RS/RS0 overlap leaves that paired table unavailable even if the sign can be computed. Preserve a missing overall value as a third state.

```python
def primary_state(result):
    flag = (result.get("decision") or {}).get("primary")
    if flag is None:
        return "unavailable"
    return "met" if flag else "missed"
```

Floating-point literals are rounded to binary64. A nonzero literal rounding to zero and an overflow are errors. Distinct representable decimal values can still round to the same binary64 score. Retain the original logits when precision matters. An interrupted pipe may already contain part of a stream. Consume a result only after a zero exit code and a complete read.
