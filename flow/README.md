# Closed Resource Flow 1

[简体中文](README.zh-CN.md)

## Inputs

Each line of `cases.jsonl` contains one problem identified by `code`. The `start` field gives the location and an ordered list of item–quantity pairs. The `finish` and `goal` fields specify the destination and the minimum quantities to hold, respectively. A solution must reach the specified destination with at least the required quantity of every item. Missing entries count as zero. The `budget` field sets the maximum number of steps, including the final step.

| Rule family | Main constraints |
|---|---|
| shaft | Ascending consumes materials, some stock must be kept in reserve, and leaving is irreversible. |
| bench | A tool is required, materials are shared, and crafting takes place at another location. |
| fuel | The same resource can be burned or converted. |
| cache | Carried and stored items are tracked separately. Items may be lost when crossing the bridge. |
| eyes | Trading, crafting a whole batch, and crafting one unit at a time have different opportunity costs. |
| water | Empty buckets and water buckets count separately. Water can be collected only at a fixed location. |

A rule’s `here` and `spend` fields determine whether the action is available. At each step, subtract `spend`, add `gain`, clear all stock of the items listed in `wipe`, and then move to the location specified by `to`. Each action costs one step. Keep only positive quantities and sort the inventory by item name. Only problems that use the bounded definitions supplied in this repository are supported.

`conditions.json` fixes the system message and task order. Each entry pairs a problem ID with a presentation condition. For a given problem, A shows only the rules, current inventory, location, and available actions. B also shows item shortfalls now and immediately after each available action. These shortfalls do not account for later consumption or location. Reset the environment between conditions. The problem ID, current state, and remaining steps determine the menu order. Only the last two actions taken are shown. For exact reproduction, we recommend using the same Python minor version throughout and recording a digest of the prompt at each step.

## Running and scoring

Run these examples from the repository root. At each step, concatenate the letters chosen so far in chronological order. When the status is `pending`, send only the returned system message and the question for the current step. Trim leading and trailing whitespace from the raw model output outside the program. The result must be a single valid uppercase letter. For an empty response, explanatory text, or multiple letters, pass a single `?` to record a format failure for that step. The Python method `World.evaluate(arm, answers)` also accepts a list of answers in step order, with one element per choice.

```sh
python -I -B -X utf8 flow/flow.py step water0 B
python -I -B -X utf8 flow/flow.py step water0 B A
```

| Status | Meaning |
|---|---|
| pending | The run is still in progress. The program returns the next question. |
| valid | All goals were met within the budget. |
| format | The response for this step could not be parsed as a valid option. |
| unsolvable | No goal state is reachable in the graph after this action. |
| out_of_budget | A solution still exists, but the shortest path takes more steps than remain. |

Supplying an answer after termination raises an error. Record request timeouts, network failures, and truncations at the generation limit separately. Do not substitute valid choices for any of them. Record the problem ID, condition, terminal status, model version and configuration, latency, and request volume. Compare the two conditions problem by problem. Do not use step accuracy as a substitute for the success rate on whole problems.

- `steps` counts attempts, including format failures. `moves` counts only executed actions.
- `oracle` is the shortest distance from the initial state to a goal. `first_detour` is the first step that fails to reduce that distance. A detour may use spare steps while leaving a solution available.
- `first_fatal` is the first step that makes the goal unreachable or puts it beyond the remaining budget. Step numbers start at 1. A null value means the event never occurred. A format failure causes no state transition.
- Each reference row gives the problem ID in `code`, the state in `state`, the shortest distance in `steps`, and the names of all optimal actions in `optimal`. A distance of 0 means the goal has been met. A null distance means no solution exists. In both cases the list of optimal actions is empty. Action labels are rule names. Menu letters vary with the state and the remaining steps.

## Independent verification

The program computes all distances in a single multi-source reverse search. The tests run a separate forward search from each state and use an independent implementation to determine available actions, their effects, and when to stop. The full reference label stream uses UTF-8, LF line endings, sorted keys, and no extra spaces. It contains 3,014 lines. Its SHA-256 digest is `6c998ee014bb58cc7c3da5852b669eebb4ce22e11fdb3697dc77fa9b33e256c9`.
