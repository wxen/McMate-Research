# Training Set for Allocating Limited Resources

[简体中文](README.zh-CN.md)

This small synthetic curriculum is designed for supervised training on questions with four answer choices. Each pair uses the same projects and menu for two questions. Answer each question separately. In the less constrained case, you can safely use more of a material, and holding extra stock in reserve costs more. The other question changes just one condition. Sometimes you must reserve stock to meet a commitment. Sometimes doing so avoids a costly adjustment later. In a few cases, withdrawal is the only way to meet all commitments.

**Train only on the train stream generated in this directory.** Reserve the adjacent `f3/` directory for final evaluation. Exclude all 192 underlying physical events and every variant from training, including changes in presentation, reminders, projections, reordered options, and other rewrites. Use the calibration split to debug the pipeline and choose settings. Keep calibration rows, explanations, audit files, and the evaluation package out of the training data. Do not recursively collect text from either directory.

## Getting started

The scripts use only the Python standard library. The syntax requires Python 3.10 or later. The frozen verification run used CPython 3.14.3. Run all commands from `f3_train/` with the Python executable for your platform. You do not need to install any dependencies. Routine generation and verification work without the adjacent evaluation package.

```text
python -I -B -S -X utf8 test_teach.py
python -I -B -S -X utf8 verify.py
python -I -B -S -X utf8 teach.py train --out train.jsonl
python -I -B -S -X utf8 teach.py calibration --out calibration.jsonl
```

`--out` creates a new file and fails if the file already exists. Omit it to stream UTF-8 JSONL bytes directly to a data loader. `--pairs` counts complete pairs, each of which produces two rows. Requesting a multiple of 32 pairs helps balance the curriculum and the answer positions. For a small trial, run the following commands.

```text
python -I -B -S -X utf8 teach.py train --pairs 32 --out demo-train.jsonl
python -I -B -S -X utf8 teach.py calibration --pairs 32 --out demo-calibration.jsonl
python -I -B -S -X utf8 teach.py explain --split train --pairs 32 --row 1 --choice A
```

`explain` numbers rows from 1. Use the same split and pair count you used for generation. It can look up questions only in this curriculum. It shows the stock available now, the optimal continuation for each branch, and the step at which a choice goes wrong. If a choice leaves a branch with no solution, the explanation reports where the nine possible continuations first fail in that branch and gives specific shortfalls. Keep explanations out of the input to the system under evaluation.

|Split|Default pairs|Default questions|Maximum pairs|Maximum questions|
|---|---:|---:|---:|---:|
|train|4096|8192|8192|16384|
|calibration|512|1024|1024|2048|

The default and maximum sizes are nested prefixes. Do not add their counts together. The exporter shuffles rows in blocks of 32 pairs. The order within a partial final block can change with the requested count. Fix the version, split, and pair count to reproduce an export. You can choose the size of each split independently. There is no need to store large files in the repository.

## Files and interfaces

|Entry point|Purpose|
|---|---|
|`teach.iter_train(pairs)`|Yields one `messages` record per row with only a user input and a target response in strict JSON.|
|`teach.iter_calibration(pairs)`|Yields only `id` and `user` per row, with no labels, pair identifiers, or intervention flags.|
|`teach.parse(raw)`|Checks the format and returns a single uppercase letter or `None` for invalid input.|
|`teach.evaluate(records, pairs)`|Accepts only `id` and `choice` for the current calibration run. Scores individual questions and pairs with both answers correct.|
|`teach.feedback_at(split, row, choice, pairs)`|Returns feedback for one row. Accepts only `train` and `calibration`.|
|`verify.py`|Reads back both default splits in full, solves the tasks backward, and checks fingerprints and byte digests. Add `--max-size` to check the maximum prefixes.|
|`reference.py`|Optional. Rebuilds the exclusion fingerprints from two original generator source files at fixed versions if the public repository includes the adjacent `../f3/` directory.|
|`examples/`|Contains two sample pairs from each split and evidence for incorrect training choices. The samples already belong to the default splits.|

See the [training and calibration guide](TRAINING.md), [independence and verification methods](INDEPENDENCE.md), and [offline verification report](REPORT.md). The machine-readable verification results are in `verification.json` and `verification-max.json`. The file `exclusions.json` contains only sets of digests with the original record order removed. The generator refuses to run if the file is missing or has changed.

The tools in this directory only generate data, run deterministic procedures, and score responses locally. They use no models, training frameworks, service calls, network operations, private code dependencies, or previously collected responses.
