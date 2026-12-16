# Batches

[简体中文](README.zh-CN.md) · [Repository](../README.md) · [Data card](../DATA_CARD.md) · [License](../LICENSE)

An order needs two slots, [A or B] and [A or C]. One A plus ten units of an unrelated material still leaves one slot empty. If the true count of A lies between one and two, the right next step depends on what is in stock. This dataset asks a model to distinguish three levels of shortage and when it should first check the stock.

The [training panel](train.jsonl) contains 768 pairs of original synthetic orders, 1,536 states and 18,432 distinct Chinese prompts. Each state has three representations and four menu layouts. The reference tools use Python 3.11+ and the standard library on a CPU. All commands below run offline from the repository root.

## Check the data

```sh
python -I -B -S -X utf8 batches/tool.py verify
python -I -B -S -X utf8 batches/tool.py rebuild
python -I -B -S -X utf8 batches/tool.py verify --reference
python -I -B -S -X utf8 batches/tool.py controls
python -I -B -S -X utf8 batches/test_tool.py
python -I -B -S -X utf8 batches/test_oracles.py
```

The verifier checks every order at four batch counts and both inventory endpoints. It compares a [subset solver](batchlib/cuts.py) with a [maximum flow solver](batchlib/flow.py) on all 12,288 inputs. It also checks labels, pair construction, answer balance, menu balance, prompt uniqueness and the bundled checksum.

## Two training files

The default [train.jsonl](train.jsonl) is a reproducible public training panel. Use `rebuild` to recreate its exact bytes from seed `Batches-v1-public-training`, 12 repeats, and the exclusion set read from [reference.jsonl](reference.jsonl). The latter is an earlier draw of original synthetic training orders. Its raw records are frozen as data. Its random state is private. Both tables have the sizes and transition quotas described above. Every command uses the current clarified wording, including for older orders.

The reference has 1,536 distinct raw net orders and 1,206 distinct effective orders. Of its 192 stable pairs, 60 have equivalent effective graphs. They include 18 pairs whose only edit concerns an unused material. The default panel has 1,536 distinct effective orders and zero overlap with the reference. Keep them separate and state which one you used.

The effective key starts from net counts after reservations. Drop unused materials and those with zero maximum usable supply. For each remaining material, cap both endpoints at the number of compatible slots times the requested batch count. Match the resulting graphs up to material and slot permutations, retaining empty and repeated slots. This conservative screen can leave logically equivalent tasks with different graph structure. Every fresh panel excludes both training files and repetitions within the new panel.

The checksum covers the original bytes, including LF line endings. The repository sets LF via [Git attributes](../.gitattributes). Keep the files unmodified. To score the bundled files explicitly use `--training-check` or `--reference` instead of `--panel`. The command writes the panel type into the report and breaks down stable performance by effective equivalence. Self-checks measure training performance only.

## Generate isolated inputs

```sh
python -I -B -S -X utf8 batches/tool.py supervised --form N --out train-n.jsonl
python -I -B -S -X utf8 batches/tool.py draw --seed Batches-v1-example --out example.jsonl
python -I -B -S -X utf8 batches/tool.py questions --panel example.jsonl --form N --out questions.jsonl
```

Each command creates a new file and refuses to overwrite an existing one. The supervised file contains 6,144 records. Each has an opaque `id`, a `prompt` and an `answer` letter. Give only the prompt to the reader. The questions file omits the answer. Its IDs are SHA-256 digests of the UTF-8 prompts. Display examples in independent requests without conversation history, family identifiers, adjacent labels or feedback. Keep the order of Chinese characters and letter rows intact.

The example seed yields 256 fresh families and a panel SHA-256 of `90ae8ddf8fcd364afe104d28353104c406ebe41e34e74cce7055e040675edb90`. Use that example to check the workflow. For a study, fix new seeds and conditions before scoring. The generator accepts even `--repeats` from 4 to 24 and produces 64 families per repeat. Both bundled files are excluded. Supply each additional earlier panel with a separate `--exclude path` when drawing or checking another panel.

Every panel is labeled. Keep panel files with the evaluator. A fresh draw tests new instances of the same construction. For a stronger claim, change the task dimensions or collect a separate population. Set aside entire pairs and all their forms and menus together. A row-level random split leaks the other views.

## Task definition

The inputs give a list of recipe slots, independent closed integer intervals of stock, a protected quantity for each material, a positive yield per batch, a target and a count of finished items. Each slot needs one unit from its listed alternatives per batch. Using a unit removes it from availability for every other slot. Duplicate slots represent separate requirements. A given slot can use different alternatives in different batches.

1. Subtract each reservation from available stock, flooring at zero. Extra material units are usable after that subtraction.
2. Divide the unfinished target by the batch yield and round up to get `q`. In the panels, `q` lies between one and four.
3. Compute the smallest number of additional usable units needed at maximum stock and at minimum stock. Additional supply can fill any remaining compatible requirement.
4. Map each deficit to one of three classes. If the classes differ, select inspect. More inventory can never increase the minimum deficit. Hence equal endpoint classes also cover every intermediate inventory.

| Semantic ID | Action | Decision rule |
| --- | --- | --- |
| 0 | assemble | No extra units needed |
| 1 | single | Exactly one needed |
| 2 | bulk | At least two needed, even if the exact number varies |
| 3 | inspect | Different possible inventories lead to different classes |

For a subset of slots, take its demand `q × number of slots` and subtract the total usable supply of the union of its material alternatives. The greatest positive shortfall over all subsets gives the exact deficit, with zero as a lower bound. To see why, connect supply to compatible slots and cap each slot at `q`. A minimum cut can leave a subset of slots on the demand side by cutting off all their material neighbors and paying for the remaining slots. The largest such shortage equals total demand minus maximum flow. Enumerating all subsets is practical for two to four slots.

| Form | Information shown | Interpretation |
| --- | --- | --- |
| N | Raw intervals, reservations, yield, target and finished stock | Full arithmetic and allocation |
| B | Usable intervals and required batch count | Allocation after normalization |
| T | B plus a four-row deficit table covering every batch count | Assisted table reading. The requested row is sufficient |

The underlying order and answer are the same for N, B and T. Report each form separately. A T result alone cannot demonstrate independent allocation.

## Reconstruct a family

In each file the JSONL records are sorted by `family`, the SHA-256 digest of the two raw `cards` serialized by [encode](batchlib/dataset.py). Each family shares a `menu` that maps base letter positions to semantic IDs. `actions` contains the two correct IDs. `deficits` holds the two tables of four [best, worst] pairs. `intervention` names the one changed field. Material indices and positions start at zero.

Each intervention has 192 pairs. An inventory interval counts as one field, even when both endpoints move. The others change one reservation, requested quantity or slot. Each of the 16 ordered class transitions occurs 48 times overall. There are 576 changes and 192 stable answers. Quotas vary by intervention because some transitions are mathematically impossible for a pure change in batch count. See [design.py](batchlib/design.py). The canonical key removes slot order, material identity and differences in raw stock that leave the same usable stock and batch requirement.

The [renderer](batchlib/surface.py) permutes both row and letter. For view `v`, row `r` displays action `menu[r ^ v]` with letter position `r ^ v ^ shift[v]`, using XOR and shifts `[0,2,3,1]`. Each action occupies every row and letter once. The menus were sampled in shuffled blocks independently of stock. Each base permutation appears 32 times in training.

## Score predictions

Return one JSON object per line, in any order. Each object contains exactly `id` from the question file and `answer` as an uppercase letter A–D or JSON `null` for an abstention. Abstentions count as errors. Repeated, missing or unrelated IDs fail validation. The two answer files below come from readers under comparison.

```sh
python -I -B -S -X utf8 batches/tool.py score --panel example.jsonl --form N answers.jsonl --control other.jsonl
```

Omit `--control` for a single reader. The [scorer](batchlib/score.py) decodes semantic choices and counts a **first joint** success when both base views are correct. A **strict joint** success requires all eight answers in that pair. First refers to the unshifted menu, independent of request order. The report separates changed and stable pairs, transition counts, base-view confusion, missing choices and agreement across layouts. Confusion rows are true classes and columns are predicted classes, with a fifth column for missing answers. Consistency includes equally wrong answers.

The paired comparison retains ties. It returns the two-sided and primary-greater exact sign tails conditional on discordant families under exchangeability. The rate difference divides primary-only successes minus control-only successes by all families. Families drawn under quotas share assumptions. Interpret the tails as descriptive checks and account for multiple comparisons when planning a study.

## How strong are shortcuts?

These counts come from fixed rules on the default training set. No model performance is reported here.

| Strategy | Strict joint / 768 | Changed / 576 | Stable / 192 |
| --- | ---: | ---: | ---: |
| Exact allocation | 768 | 576 | 192 |
| Greedy assignment | 553 | 394 | 159 |
| Inspect on any change in deficit | 566 | 407 | 159 |
| Treat each slot independently | 418 | 270 | 148 |
| Use maximum stock only | 432 | 288 | 144 |
| Use total stock | 255 | 146 | 109 |
| Ignore reservations | 184 | 90 | 94 |
| Always choose one semantic action | 48 | 0 | 48 |
| Always choose the same letter or row | 0 | 0 | 0 |

[Fixed semantic strategies](batchlib/controls.py) repeat their prediction across layouts, so they measure the difficulty of the allocation task. Use an actual reader to measure sensitivity to displayed alternatives. A steady high score can still come from a shortcut. Check the cases where that shortcut and the exact rule disagree. These abstract orders measure a specific decision skill. They provide no direct evidence about survival in a game, real inventories or human preferences.
