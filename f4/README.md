# F4 Two-Level Delivery Graph

[简体中文](README.zh-CN.md) · [Design](DESIGN.en.md) · [Analysis plan](PREREG.en.md) · [Audit report](REPORT.en.md)

This original Chinese-language experiment uses small graphs to study decisions about what to do next. Routes can loop back, stations can run out of parcels, passages connect two levels, and some accepted actions never take effect. Does a single, independently verifiable line summarizing the current state improve the next decision? The task uses only a graph, action records, integer time, and four buttons. Rules generate every scenario. The package contains no external data, networking code, account dependencies, or model outputs.

The main edition contains 192 events. Each event appears in three arms, A, B, and C, for a total of 576 items. Two equivalent retest editions contain 576 items each. Each event has a counterfactual version that differs in one record. It is reserved for auditing and never shown to the system under test. The 192 original events remain the units of analysis across all editions.

- [`DESIGN.md`](DESIGN.md) describes the causal question, sampling, counterexamples, and proofs behind the solvers.
- [`PREREG.md`](PREREG.md) specifies the primary contrast, limits on interpretation, and rules for inference.
- [`REPORT.md`](REPORT.md) covers only offline solutions and programmatic ablations.
- Each line of `public/main.jsonl`, `public/surface1.jsonl`, and `public/surface2.jsonl` contains only `id` and `user`.
- `audit/keys.jsonl`, `audit/events.jsonl`, and `audit/checks.json` contain group assignments or answers. Use them only for local audits.
- `manifest.json` lists byte counts and SHA-256 hashes for the source files, documents, item sets, and answer keys. The outer distribution also includes `SHA256SUMS.txt` and the extractable archive `f4-offline.zip`.

## Quick verification

The package uses only the standard library. The frozen interpreter version is CPython 3.14.3. Use a clean interpreter of the same version if possible. Text files use UTF-8 with LF line endings and no BOM. After extraction, enter the `f4` directory. The first command rebuilds the files in memory and compares them with the release. The second runs the project's unit tests. Use the third only to restore missing artifacts. It refuses to overwrite files whose contents differ.

```powershell
python -I -B -S -X utf8 build.py --verify
python -I -B -S -X utf8 test_f4.py
python -I -B -S -X utf8 build.py --write
```

The source code and three manually written documents are sufficient to rebuild the package. See `FILES` in `build.py` for the list. Running the script without options performs the computation in memory and prints a summary. Rebuilding requires no previous item sets or answers. The archive uses fixed filenames, entry order, dates, and permissions. It stores files without compression. The extracted directory need not contain the outer archive or the overall checksum list. Keep an independent copy of the trusted hashes through a separate channel. Internal checks alone cannot establish the package's origin.

## Interface

This example shows how to run the programmatic baseline entirely offline and in memory using only the standard library. Run it from this directory. In Python's isolated mode, add this directory to the module search path first.

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import f4
import score
from independent import program_choice

def program_records(edition=0):
    for request in f4.iter_requests(edition):
        raw = program_choice(request["user"])
        yield f4.grade(request["id"], raw)

stats = score.summarize(program_records())
assert stats["n_events"] == 192 and stats["complete"]
assert stats["by_edition"]["0"]["counts"]["C"]["correct"] == 192
```

| Function | Contract |
|---|---|
| `f4.iter_requests(edition=0)` | Accepts only the integers 0, 1, and 2 as edition numbers. Yields 576 dictionaries in a fixed order. Each blind ID consists of 24 lowercase hexadecimal characters. The function reads only the manifest and the selected item set. |
| `f4.parse(raw)` | Accepts only a JSON object with one key, such as `{"choice":"A"}`. Standard JSON whitespace is allowed. The value must be a single unescaped uppercase letter from A through D. Returns `None` on failure. |
| `f4.grade(uid, raw)` | Returns `id, valid, choice, correct`. An unknown blind ID raises `KeyError`. The result excludes the original text, answer key, and arm assignment. |
| `score.summarize(records, editions=(0,))` | Accepts an iterable of full grading records or dictionaries containing only `id, choice`. Normalize malformed responses to `None` first. The function rejects duplicates, fabricated scores, and submissions from the wrong edition. Missing responses remain in the denominator. |
| `score.compare(left, right, edition=0)` | Compares two systems item by item within one edition. Both inputs must contain normalized records. For each arm, the function classifies all 192 events by outcome. It distinguishes cases where both systems are correct, only one is correct, both are wrong with the same choice, both are wrong with different choices, or the pair is unusable. |
| `independent.program_choice(user)` | Runs the independent programmatic baseline. It receives only the item text, ignores the intervention line, replays the history, and performs an exhaustive search. The file uses only the standard library and can run on its own. |

If you already have normalized JSONL, you can pipe it to the standard input of `python -I -B -S -X utf8 score.py --stdin --editions 0`. The code never searches for response files automatically. With `--editions 0 1 2`, the blind IDs for each edition must match its item set. Inference across editions pairs observations by original event. Keep raw responses and unrelated fields out of the scoring input.

## Separate response collection from scoring

1. Fix the edition, settings, request budget, and run order. Send only the current item's `user` field to the system under test. Present each item independently, without conversation history, extra instructions, or tools. Preserve the bytes and line breaks. Do not include the blind ID in the prompt.
2. Keep blind IDs and answer keys with a separate administrator. Do not expose other arms, other editions, item file paths, generation seeds, solvers, or scoring information to the system under test. Blind IDs can be reconstructed. They conceal group assignments but offer no cryptographic secrecy.
3. Accept only one response per blind ID. Freeze the analysis before using the main edition and reserve the retests for the planned stage. The programmatic baseline requires only the text of one item at a time. Report closed-book models, conditions that allow programming, and the programmatic baseline in separate columns.
4. The primary contrast is `by_edition["0"]["contrasts"]["C-B"]["correct"]`. The `by_change` section separates events where the optimal first action changes under the counterfactual from those where it stays the same. The `by_cell` section covers 24 cells. The `paired` section reports jointly valid responses, gains and harms, different wrong choices, and excess time. When all three editions are complete, also inspect `clustered` and `same_underlying_route`. The denominator for the latter is in `complete_route_groups`.

## Implementation and scope

`scenes.py` samples events. `route.py` replays the history and solves the forward shortest-path problem. `cards.py` controls presentation and balancing. `independent.py` reconstructs each problem from the prompt and searches exhaustively. `horizon.py` checks the solutions separately using absolute time. `audit.py` shuffles and pairs items and computes the programmatic comparisons. `report.py` renders static tables in Chinese. `test_f4.py` uses synthetic indices and negative controls without reading past responses.

Publishers can move the extracted directory as a self-contained package. It contains no local development paths. By default, scripts read files relative to their own directory.
