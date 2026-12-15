# McMate Research

This repository contains a reproducible benchmark for game agents. The first release asks how an agent can reach a destination while retaining enough resources for several objectives. A legal action can make every remaining solution impossible.

[中文](README.md) · [Data card](DATA_CARD.md) · [License](LICENSE) · [GitHub](https://github.com/wxen/McMate-Research) · [Gitee](https://gitee.com/fruit-whisperer/mcmate-research)

## v0.3.0 · Geometry and paired controls

The [geometry experiment](geometry/README.md) includes 864 synthetic pairs. Each intervention changes one object, and a pair counts only when both observations are classified correctly. Four training shards and two evaluation shards keep their intervention types separate. A second set of 432 four-way controls serves as an exploratory diagnostic.

Run `python -I -B -S -X utf8 geometry/check.py --full` from the repository root with Python 3.11 or later. The standard library is sufficient. The command checks all six shards, tests invariance across eight views and reproduces three linear probes. Providing five precomputed occlusion flags raised held-out pair accuracy from 84 to 226 out of 288. Both probes still missed all 48 joint-occlusion pairs. These results describe synthetic geometry. They do not measure visual recognition in game footage.

## Training and evaluation

Start with [the course guide](course/README.md). For training, load only `course/train/part-*.jsonl`. There are 8,192 supervised examples in eight shards and a separate set of 1,024 calibration inputs. Each pair changes one condition while keeping the action menu fixed. Exhaustive solvers supply the labels. The [generator](f3_train/README.md) also produces counterexamples and checks overlap under four semantic fingerprints.

[Resource commitments](f3/README.md) and [route decisions](f4/README.md) each contain 192 distinct events. Three presentations and three surface variants produce 1,728 requests per suite. Keep all nine representations of an event together for inference. Each suite includes a predeclared primary comparison, executable scoring and a second solver. The public answer files are for audit. Disclose any training exposure before reporting scores.

## Closed resource flows

The six families cover ascent, crafting, fuel allocation, caching, conversion and water collection. There are 24 independent puzzle definitions, each presented under two conditions. The Chinese prompts share the rules, state and available actions. Condition B also shows the immediate item deficits after each option. It does not account for travel or future costs.

The complete graph has 3,014 case-specific states and 6,064 action edges. Of these states, 103 already meet the goal, 1,569 can reach it and 1,342 cannot. These are synthetic puzzles with simplified rules. Scores do not estimate in-game completion rates.

Run with Python 3.10 or later, using only the standard library.

```sh
python -I -B -X utf8 verify.py
python -I -B -X utf8 -m unittest discover -s flow -v
python -I -B -X utf8 flow/flow.py step shaft0 A
python -I -B -X utf8 flow/flow.py step shaft0 A A
```

Pass the case identifier, condition and the cumulative sequence of chosen letters. Expose only the returned system message and question to the agent. Use the `labels` subcommand for offline verification. Any training exposure to these cases or labels should be disclosed. Use unseen rule families for subsequent evaluation.

## License

The [noncommercial research license](LICENSE) allows noncommercial training, closed-source integration and free redistribution subject to its terms. No publication of modifications, source code or trained weights is required. Commercial activity, including paid services, needs separate written authorization. Contact the maintainer through [GitHub](https://github.com/wxen/McMate-Research/issues) or [Gitee](https://gitee.com/fruit-whisperer/mcmate-research/issues) without posting confidential information.

The commercial application, game mod, their source code and game assets are outside this release.
