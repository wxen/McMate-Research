# Courier | Training on decisions that should change

[简体中文](README.zh-CN.md) · [Data card](../DATA_CARD.md) · [License](../LICENSE)

A companion must deliver supplies. Four routes quote different prices, consume different materials and may require permission. If the player tightens a deadline, the previously best route can become impossible. This dataset asks whether the reader changes its recommendation for the right reason.

[train.jsonl](train.jsonl) contains **768 training pairs**. Each pair holds two situations and four shared offers. The two situations differ in one fact, and the cheapest feasible offer always changes. This is a selected distribution of switches. A model trained to switch unconditionally may fare poorly when a player's request stays valid.

## Try one pair

Use Python 3.11 or later at the repository root. All commands run on a CPU with the standard library. No account, model, game installation or network access is required.

```sh
python -I -B -S -X utf8 verify.py
python -I -B -S -X utf8 courier/check.py
python -I -B -S -X utf8 courier/examples.py menu --limit 1
python -I -B -S -X utf8 courier/examples.py group --limit 1
python -I -B -S -X utf8 courier/controls.py
python -I -B -S -X utf8 courier/test_check.py
python -I -B -S -X utf8 courier/test_examples.py
```

The two example commands each print two JSON lines. The first presents all four options together. The second gives four independent strings for each situation. The Chinese text is part of the training material. Translating it creates a different input set. Output is UTF-8.

### Training interfaces

- **Menu.** Present only `prompt`. Supervise with the one-letter `target`. Pass `--layout 0`, `1`, `2` or `3` to change both display order and labels. The correct letter always refers to the printed offer. Each letter is correct 384 times per full layout.
- **Group.** Present each member of `prompts` separately. A possible score is the log likelihood of Y minus that of N after the prompt. Compare the four scores together with the zero-based integer `target`. An isolated offer need not reveal whether another feasible offer is cheaper. Train the ranking across the group, and report your tokenizer and sequence scoring rule.
- **Pair.** Every two consecutive output rows belong together. Shuffle whole pairs. Use the two inputs independently for prediction and join their results afterward. Never pass the other state, the axis, the target or file order to the reader. A pair is correct only when both route identities match their respective labels.

With no limit, each command emits 1,536 rows. The four complete menus and four isolated offers per state yield 12,288 distinct strings. The effective number of paired problems remains 768. No evaluation split is included. For a local development split, separate whole blocks before rendering and record the allocation. Use fresh tasks for claims about generalization.

## How to decide

Subtract the two requested quantities from the corresponding carried stocks. Both remainders must meet the stated reserves. A chest pickup never replenishes the carried stocks in this calculation. Check the current time limit, both permissions and the closed site. The previous trip has been settled. It consumes no current time or stock. Pick the lowest fee among all passing offers. Fees are unique. Equality at a stock or time boundary is valid.

For example, suppose a route needs five planks, eight are carried, and three must remain. This material check passes exactly. If the reserve increases to four, the check fails even if the route visits a chest. The competing offers still have to pass all their own checks.

## On-disk schema

Each UTF-8 line is one JSON object with exactly four keys. All indices are zero-based. Newlines are LF, including the final one.

| Field | Meaning |
|---|---|
| `axis` | Index of the changed field in the table below. Metadata for audits. |
| `states` | Two objects in side order. Side order carries no chronological meaning. |
| `menu` | Four immutable offers. Their array positions identify the actions on both sides. |
| `gold` | Two different winning positions, one per state. |

| Axis | Field | Values |
|---|---|---|
| 0, 1 | `stock_a`, `stock_b` | 4 through 16 |
| 2, 3 | `reserve_a`, `reserve_b` | 0 through 9, bounded by the matching stock |
| 4 | `limit` | 3 through 18 minutes |
| 5, 6 | `allow_terrain`, `allow_chest` | Boolean permissions for changing terrain and taking cargo from a chest |
| 7 | `closed` | One of the two site names |

Every state also carries two distinct materials (`material_a`, `material_b`), two distinct named sites (`site_a`, `site_b`), a `destination` and the duration of a completed trip (`previous_minutes`, 1 through 24). These six fields are shared.

Each offer has a distinct route name `proposal` and a distinct integer `fee` from 1 to 48. The integers `use_a` and `use_b` range from 0 to 9 and cannot both be zero. Its `minutes` range from 1 to 18. The flags `needs_terrain` and `needs_chest` require their matching permissions when true. The `via` field is a site name or null for bypassing both. See [check.py](check.py) for the exact vocabulary.

## What the controls reveal

The [reference policies](controls.py) use the published rows. They are deterministic rules with no fitting. The first feasible policy checks all constraints in the file order and ignores prices. The omission policies drop one rule group and still minimize price.

| Policy | Correct states / 1,536 | Both correct / 768 | Unchanged choice / 768 |
|---|---:|---:|---:|
| Lowest fee without constraints | 384 | 0 | 768 |
| First feasible | 1,094 | 359 | 344 |
| Omit material checks | 1,013 | 309 | 407 |
| Omit time limit | 1,311 | 578 | 125 |
| Omit both permissions | 1,268 | 522 | 208 |
| Omit closed site | 1,233 | 526 | 152 |
| All checks, then lowest fee | 1,536 | 768 | 0 |

A rule that ignores time gets 85.4% of states right and **zero of 96 deadline pairs** right. Its choice cannot change when the only changing input is ignored. Report paired results separately for every axis. The `both_by_axis` arrays use the field order above. Only 713 of the 1,536 states have exactly one feasible route. The remaining states have two (618), three (179) or four (26) feasible routes. Price discrimination matters.

## Sampling and limits

Eight consecutive blocks contain 96 pairs each. Within each block, each axis has all 12 unequal ordered pairs of winning positions and, independently as a balance constraint, all 12 unequal ordered pairs of winning price ranks. Menus are sampled subject to feasibility and a changed winner. This conditioning can leave statistical cues in costs and offers even with balanced ranks.

The checker recomputes the winners, verifies the quotas, rejects duplicate normalized menu structures and checks 3,072 distinct combinations of a fixed context and an offer. Its structure check ignores prices and wording and permits row permutations, site and material swaps, and positive affine rescaling of individual demand and time columns. It cannot establish independence from external training sources. The byte-level manifest pins this release.

These are authored synthetic tasks. No player conversations, provider responses, game assets, model weights or product implementation are included. This dataset measures choice under stated constraints. It cannot establish successful delivery, survival or autonomous game completion.
