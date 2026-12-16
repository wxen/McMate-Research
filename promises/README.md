# Promises

[Chinese guide](README.zh-CN.md) | [Data card](../DATA_CARD.md) | [License](../LICENSE)

Promises is a training-only task about allocating two materials. Each Chinese question asks for the fastest of four offers that fit both budgets after two outstanding orders and a reserve. Earlier deliveries have already been settled. Each target is one uppercase letter.

The **family** is the unit for grouping. A family has one menu and three related states. Each state has two presentations and four layouts. These 24 examples share a source. Keep them together when sampling, splitting, weighting or reporting results. Treat renamed or numerically rewritten versions as related too. The file contains 768 families. Neither the family count nor the example count establishes statistical independence.

This package checks and exports training data. It supplies no independent performance estimate and supports no claim about reasoning or behavior in a game.

## Run from the repository root

Use Python 3.10 or later with the standard library. The source is included at `promises/train.jsonl`. The tests use invented families and run without that file.

```sh
python -I -B -S -X utf8 promises/test_promises.py
python -I -B -S -X utf8 promises/test_controls.py
python -I -B -S -X utf8 promises/controls.py
python -I -B -S -X utf8 promises/promises.py verify
python -I -B -S -X utf8 promises/promises.py export --output grouped.jsonl
python -I -B -S -X utf8 promises/promises.py export --form N --flat --output natural.jsonl
python -I -B -S -X utf8 promises/promises.py export --form B --flat --output balances.jsonl
```

Both commands also accept `--stdin` for a complete binary source stream. `verify` prints a single JSON object with counts. `export` writes UTF-8 JSONL to standard output by default. Use `--output` to create a new file without shell transcoding. Existing files are refused. Check the exit status before using output. An interrupted write can leave an incomplete file.

Every export checks the entire source and reconstructs both presentations before writing any output, even with `--form`. Invalid input returns status 2 with a reason on standard error. The tool never repairs, reorders or deduplicates source records.

## Supervised output

By default each of the 768 lines has a `family` index and an `examples` array. The index is the zero-based position of the source line. It is stable only for that ordering. Examples are ordered by `form` (N then B), `side` (0, 1, 2) and `view` (0, 1, 2, 3). Each has exactly these five fields.

| Field | Meaning |
| --- | --- |
| `form` | N shows the ledger. B shows the two available quantities after deductions. |
| `side` | State within the family. Each question uses that state alone. |
| `view` | Layout of the four offers and their letters. |
| `input` | The complete Chinese question with LF between lines and no trailing LF. |
| `answer` | One of `A`, `B`, `C`, `D`. |

Use only `input` as the model question and `answer` as its target. Keep the other fields for grouping. `--flat` emits one example per line and adds the same `family` index to each. `--form N` or `--form B` retains 12 examples per family.

| Presentation | Examples | Distinct input strings |
| --- | ---: | ---: |
| N | 9,216 | 9,216 |
| B | 9,216 | 7,680 |
| Both | 18,432 | 16,896 |

The 1,536 extra occurrences in B are intentional. In `offset` and `steady`, states 0 and 2 have the same available quantities and the same answer for a given layout. Export preserves both occurrences. Dropping them changes the weight of those families. Conflicting answers and every other duplicate input are rejected.

Omit `--form` for both presentations. Repeating it is an error. A split by layout leaks the answer. A lookup table can store the winning offer text from layout zero, match the same offers after a reorder and read the new letter without checking any quantities. Keep the entire family on one side of a split.

Checking each example separately cannot detect a missing example. To verify delivery in the original format compare the entire received file with `export(source_bytes, form=form, flat=flat)`. For another format, check every expected combination of family, form, side and view exactly once against the same ordered source. Preserve intentional repeated texts.

## What a shortcut gets right

Run [controls.py](controls.py) on the source ledgers. Each rule selects the quickest offer from its own eligible set. Only a correct answer for each of the three states earns a family hit. A dynamic family has at least two different gold positions. There are 576 dynamic families and 192 steady ones.

| Rule | States / 2,304 | Families / 768 | Dynamic families / 576 |
| --- | ---: | ---: | ---: |
| Ignore all material requirements | 576 | 48 | 0 |
| Protect the reserve, ignore both outstanding orders | 586 | 49 | 0 |
| Enforce both orders and the reserve | 2,304 | 768 | 576 |

The fastest offer never changes within a family. It cannot follow a switch. Ignoring both orders can still respond to stock or reserve changes. Its zero dynamic hits describe this file only. The four feasibility counts are 1,106 states with one feasible offer, 895 with two, 273 with three and 30 with four. A rule that never checks time can still solve every single-offer state if it identifies feasibility correctly. Report results by the size of the feasible set as well as by kind.

B exposes a derived balance, shortens the question and changes its wording. A gap between B and N cannot isolate arithmetic. Treat the multiple layouts as correlated stress tests. No fitted score or model output appears in this table.

## Source contract

`train.jsonl` has exactly 768 JSON objects, one per line, in the original order. Each line ends in one LF, including the last. There is no BOM, CR, blank line or surrounding whitespace. The maximum line length is 1,024 bytes before LF. The exact encoding of a family `f` is

```python
json.dumps(f, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
```

Duplicate keys, unknown or missing fields, floats, non-finite values and booleans in integer fields fail validation. The source and the supervised export have different schemas.

| Family field | Required content |
| --- | --- |
| `stage` | The literal `train`. |
| `kind` | `fork`, `offset`, `live` or `steady`. |
| `style` | `desk` or `orders`. |
| `axis` | Integer 0 through 7. Integer division by two selects `stock`, `reserve`, `first` or `second` in that order. The remainder selects the material. |
| `goods` | Two distinct indices into the 12 material names. |
| `clients` | Six distinct indices into the 16 group names. The first two represent outstanding orders. |
| `menu` | Four objects with `client`, `take` and `minutes`. The client slots are 2, 3, 4 and 5 in order. Demand pairs are distinct and times are distinct. |
| `states` | Three objects containing material pairs for `stock`, `reserve`, `first`, `second` and `settled`. |
| `gold` | Three zero-based menu positions. The solver recomputes all of them. |

All indices start at zero. Raw stock entries must belong to `STOCK` in `promises.py`. The other raw quantities, demands and times must belong to `AMOUNTS`. Derived balances may fall between listed values. Each balance is in 4 through 32 for state 0 and 1 through 32 for the other states.

## Audit rules

For each material, subtract `reserve`, `first` and `second` from `stock` once. A demand equal to the available amount fits. Each state must have a feasible offer. Across the family each material must block at least one offer on its own. The solver checks the feasible set by adding obligations to demand and separately comparing demand with the remaining budget. It takes the unique minimum time among feasible offers.

State 1 changes exactly the field and material specified by `axis` relative to state 0. Partner fields pair `stock` with `reserve` and `first` with `second` in either direction. Each active edit moves the balance by 1 through 8 and crosses a possible demand threshold. For ordered balances `lo < hi` there must be an allowed demand `d` with `lo < d <= hi`. The threshold need not occur in this menu.

| Kind | How to check state 2 | Winning positions in states 0, 1, 2 |
| --- | --- | --- |
| `fork` | From state 0 change only the partner field for the other material. | Three different positions. |
| `live` | From state 0 change only the partner field for the other material. | Change and return. |
| `offset` | From state 1 change only the partner for the same material and restore both starting balances. | Change and return. |
| `steady` | From state 0 change only the settled quantity of the other material. This edit does not affect either balance. | One position throughout. |

The checker also enforces the following constraints.

- The two consecutive blocks of 384 families are checked separately. Each contains 96 families of each kind. Each kind covers eight axes with 12 different time orders per axis, six per style.
- Within each kind all 24 time orders occur four times each, with a single style and all four winning positions per state for that order. The checker verifies rotations across axes and the common swap of menu positions linking the even and odd order classes.
- For each kind and axis, every pair of states covers all 12 ordered unequal pairs once when the winner changes. When it stays fixed, each diagonal pair occurs three times. Both menu positions and speed ranks must pass. Across the `fork` families in each block, each ordered triple of distinct positions and each such triple of ranks occurs four times.
- A menu identity ignores names, times and row order. Each demand column is shifted to zero and divided by its range using exact fractions. A constant column becomes zero. Swapping materials preserves identity. Repeated identities fail across the entire file, including copies under separate positive affine changes in the two columns. This check cannot identify every semantic rewrite.
- For original menu position `k` and view `v`, the printed row is `k ^ v` and the letter is `"ABCD"[k ^ (0, 2, 3, 1)[v]]`, where `^` is bitwise XOR. A separate reader decodes the printed rows, ledger or balances, material names, clients, quantities and times. It solves the displayed problem and checks the letter.

Structural checks cannot authenticate the source or recover its original shuffle. For example, swapping two complete lines within a block preserves the constraints while changing their family indices. Use a trusted release and check the file against the [manifest](../SHA256SUMS) with `python -I -B -S -X utf8 verify.py`. Compare the file byte for byte with an independently retained original when exact identity or order matters.

## Python interface

When the repository root is on the Python import path, use `from promises.promises import verify, export, solve, render, check_example`.

- `verify(data)` accepts the complete source as `bytes` and returns a dictionary of aggregate counts.
- `export(data, form=None, flat=False)` returns supervised JSONL as `bytes`.
- `solve(family)` checks one source object and returns its three recomputed winners.
- `render(family, side, form)` returns the four verified question strings in view order.
- `check_example(family, example)` checks one five-field grouped example and returns the verified answer letter.

The single-family helpers cannot establish block balance or uniqueness across families. Use `verify` or `export` for the full audit. Validation errors raise `Invalid`, a subclass of `ValueError`.
