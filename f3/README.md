# F3 v1 — Material choices for the current order and the next commitment

[简体中文](README.zh-CN.md) · [Analysis plan in English](PREREG.en.md)

This original Chinese-language experiment uses a finite set of decision problems. It uses only abstract materials, fees, and additional costs. It draws on no external tasks, existing question banks, run logs, or outputs from systems under test. Generation, solving, scoring, and verification all use only the Python standard library. The request files have already been generated. The package does not include a request client.

## Getting started

| Edition | Request file | Events | Requests | Purpose |
|---|---|---:|---:|---|
| 0 | public/main.jsonl | 192 | 576 | Sole primary edition |
| 1 | public/surface1.jsonl | Same events | 576 | Retest with reversed ledger order and revised wording |
| 2 | public/surface2.jsonl | Same events | 576 | Retest with the terms presented first and revised wording |

**The caller needs only the public files.** Each line contains only `id`, a blinded ID of 24 lowercase hexadecimal characters, and `user`, a self-contained problem statement. Use the ID only to match records. Send only `user`. Process the cards in file order, with a fresh context for each card. The full package contains the answer key, so keep the collection process separate from the answer files. Blinding hides group labels during normal dispatch. It cannot prevent someone from inferring them from the public generation algorithm.

For the minimal interface, import `f3.py` from this directory. The generator `iter_requests(edition=0)` accepts the integers 0, 1, and 2 and never accesses the answers. Pass the original response string to `grade(uid, raw)`. It returns four fields, `id`, `valid`, `choice`, and `correct`. An unknown ID raises `KeyError`. The required response has the form `{"choice":"A"}`, with an uppercase A, B, C, or D. The grader allows JSON whitespace around the object. It rejects extra keys, duplicate keys, comments, escape sequences, code blocks, lowercase letters, and explanations. For an invalid response, `choice` is `null` and both booleans are `false`.

```python
import f3
from score import summarize

main_cards = f3.iter_requests(edition=0)
# 采集由外部调用者独立完成。接收端可以只保留 grade 返回的最小记录。
# row = f3.grade(uid, raw)
# primary = summarize(records, editions=(0,))
# combined = summarize(records_all, editions=(0, 1, 2))
```

You can also keep just `id` and the normalized `choice`. Use JSON `null` for an invalid choice. You may omit identifiers for which you received no record at all. The command `score.py --stdin --editions 0` reads one record per line from standard input, accepts either the two fields or a full `grade` record, verifies the records, and writes aggregate JSON to standard output. For all three editions, use `--editions 0 1 2`. The interface rejects duplicate IDs, IDs outside the selected editions, and unknown IDs. It automatically fills in missing responses and scores them as incorrect. It never writes raw responses to disk. If you have run only part of a batch, `complete` is `false`. Check `missing_by_arm` and treat the results as incomplete.

`by_edition` reports each edition separately. `clustered` estimates performance by averaging the three editions within each event. `strata` reports counts for the 12 strata. `unlocked` reports events without a locked choice separately. `counts` contains raw counts. Divide ordinary counts by `observations_per_arm` and stress-test counts by `pressure_checks_per_arm`. `correct` means the choice is uniquely optimal. `legal` means it is immediately executable. `feasible` means every scenario has at least one feasible continuation. `both` means both deliveries can be guaranteed in every scenario. A withdrawal can be feasible and correct without securing both deliveries. In `contrasts`, `delta` always subtracts the second arm from the first. Lower values are better for error metrics. `same_underlying_route` checks whether all three editions led to the same underlying action for a given arm, counting only groups with valid responses in all three editions. `complete_route_groups` gives the corresponding denominator.

## How to evaluate one event

Each event starts with three materials. The four current options comprise three ways to make the same delivery and one option to withdraw. The middle and final windows each offer three follow-up actions. Add the adjustments to the previous stock to get the latest totals, then subtract the quantities still reserved for other orders. Settled quantities predate the previous stock balance, so do not deduct them again. Frozen materials cannot count toward the final reserve. All fees count against the budget. Additional costs affect only the comparison of options. The materials have no common unit of value. A negative material deduction adds to stock. Balances cannot go below zero. No purchases, conversions, or waiting are available beyond those listed.

1. Check any binding choice, instructions, eligibility, and ability to pay now. Choose one of the four options and pay immediately. Only a regular option fulfills the current order. If a choice is locked, you must still pay for it as specified. Withdrawal requires authorization and compliance with all other constraints. It leaves the next order due.
2. Receive the guaranteed early arrivals and the shipment specified by one of the published scenarios. Only then do you learn which scenario occurred. Choose one middle-window action and immediately deliver the next order in full. You cannot borrow against late arrivals.
3. Receive the late arrivals, choose one final-window action, and meet the final reserve requirements. Each material has its own minimum available quantity. Meeting a minimum exactly is sufficient.
4. A feasible continuation must exist for every published scenario. Give priority to fulfilling the current order. Then find the least total cost in each scenario and minimize the largest of those costs. Total cost is the sum of fees and additional costs across all three windows. The objective uses no scenario probabilities or additional tie-breaking rules.

The public set contains 104 events with two scenarios. In 37 events, the best continuation depends on the scenario. The 296 published scenarios have 4×3×3 combinations each, giving 10656 combinations in total, including those with an illegal first action. Each event has a unique optimal current option. For that option, each scenario has a unique least-cost continuation. In 64 events, at least two regular options are feasible throughout. In 32 events, withdrawal is the only way to meet the remaining obligation. In another 75, withdrawal is feasible but sacrifices the current delivery. In 15, withdrawal is affordable now but cannot guarantee a feasible continuation. In 70, the current rules or budget preclude withdrawal.

## Design and counterfactuals

We generate 16 ledgers independently for each stratum using a fixed pseudorandom seed and fixed rejection criteria. The predefined strata serve only to construct the events and break down the results afterward. Their names do not appear in the problem statements. Each counterfactual below is a design diagnostic and adds no observations.

| Stratum | Only change in the counterfactual |
|---|---|
| Temporary decreases and temporary increases | Set the current adjustment to zero to check the direction of errors from using the previous balance. |
| Stock reserved for another order | Ignore the outstanding reservation for one material. |
| Avoiding a second deduction for a settled delivery | Treat a completed delivery as if its materials still had to be reserved. |
| Arrival timing | Move one guaranteed shipment from before the deadline to after it, or vice versa. |
| Fee limit | Raise the budget by three units to test the ability to pay later. |
| Additional costs | Count only fees throughout to test actions with low fees but high additional costs. |
| Eligibility for substitution | Toggle the availability of the same regular option. |
| Explicit instructions | Remove the restriction imposed by the client and leave all other hard constraints in place. |
| Withdrawal as the only feasible choice | Increase the early-arrival vector uniformly to check whether withdrawal is necessary. |
| Binding choice | Remove the lock. The optimum changes in half the cases and stays the same in the other half. |
| Uncertain arrivals | Assume the first outcome is certain and ignore all other possibilities. |

Of the 192 events, 184 have a different optimum under their assigned counterfactual. In 88 counterfactuals, the optimum changes even though all three vectors in the balance line remain identical. In 41 events, the projected balance before deducting the current option has at least one negative component. In 33 of those events, follow-up actions can still secure both deliveries. In 36 events, the smallest balance component immediately after the selected regular option is exactly zero. Deliberate stratification affects problem difficulty, so these counts cannot establish natural frequencies. The presentation variants change wording, field order, material axes, and menu order together. Their effects cannot be attributed to any one of these factors.

## Algorithms and audit files

- `generate.py` creates the problems independently. `engine.py` evaluates each action in forward order. The function `solve_text(user)` in `independent.py` takes only the problem statement, works backward to find the minimum stock needed at the start of each step, and returns the unique answer letter, the parsed ledger, and the continuations for each option. For every card, `allocate.py` compares legality for all four options, the stage at which each fails, all feasible paths in each scenario, fees, and rankings. `surface.py` produces the three Chinese presentation variants.
- `audit/ledgers.jsonl` and `audit/counterfactual.jsonl` contain the canonical ledgers. The material axes are 0, 1, and 2. Current actions 0, 1, and 2 follow the original queue order. Action 3 is withdrawal. Read the four index fields in `assignment.csv` as strings. Each digit gives the canonical index used at the corresponding position in the problem statement. `group` identifies the event. Use `keys.jsonl` only for scoring. `contrast.csv`, `strata.csv`, and `checks.json` provide audit data on feasibility, changes in the optimum, and stratification.
- `audit/policies.csv` records the fixed rules for each event. `policy_totals.csv` gives the totals. `original` takes the first legal and affordable option in the queue. `latest` keeps that choice unless at least one component of the balance after guaranteed early arrivals is negative. Only then does it switch to the first currently legal regular option with all components nonnegative. `stale` applies the same check using the previous ledger. `over` incorrectly requires a minimum balance of 1 for each material at that point. `cheapest` considers only the current cost. `short` checks only through the next order. `reachable` takes the first regular option with a feasible continuation through the end, retaining the original choice if none exists. `optimal` solves the full objective. A rule's choice counts as feasible if a feasible continuation actually exists. These rules do not describe the behavior of the system under test.
- `audit/lock.csv` compares locking in a choice at the current decision point with locking it in earlier on the previous ledger. `audit/pressure.csv` contains independent recalculations for each event across three material axes and two levels of additional demand. Each test increases demand for just one material. The respondent never sees these demands.
- In the primary edition, the mean problem lengths for arms A, B, and C are approximately 1787, 1942, and 1941 bytes, respectively. The maximum across the full package is 2001 bytes. These lengths count the UTF-8 bytes of the decoded `user` string. The extra lines in B and C are similar in length, but neither their lengths nor their wording match exactly.

## Offline verification

Run the following commands from this directory with Python 3.10 or later. The package was created with CPython 3.14.3. If pseudorandom implementations differ across versions, the frozen files and the hashes in `manifest.json` take precedence. No dependencies need to be installed.

```powershell
python -I -B -S -X utf8 build.py --verify
python -I -B -S -X utf8 test_f3.py
```

`build.py --write` creates only missing artifacts and refuses to overwrite an existing file whose contents differ. To rebuild independently, copy all Python source files from the package root, `README.md`, and `PREREG.md` into an empty directory. A working copy of the source can use `result_dir.txt` to point to the artifact directory. The release package omits that file. The `manifest.json` file at the root of the full package lists the SHA-256 hashes of the programs, documents, request files, and audit files. See [PREREG.md](PREREG.md) for the statistical testing rules.
