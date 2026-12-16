# Training Corpus for Resource Allocation Under Constraints

[简体中文](README.zh-CN.md)

The model chooses one of four ways to use resources in the next step. A single overly cautious choice can raise costs. Using too much in one step can block a later delivery. The two tasks in each pair differ in one condition. Give the model one record at a time. Keep the other task in the pair and any explanation out of the context.

## Selecting the data

| Purpose | File pattern | Count | How to use the data |
|---|---|---:|---|
| Training | `course/train/part-*.jsonl` | 8,192 | Each line contains one `messages` array. Apply supervision to the final assistant message. |
| In-distribution calibration | `course/calibration/part-01.jsonl` | 1,024 | Each line contains only `id` and `user`. Send only `user` to the model. |
| Independent resource evaluation | [F3](../f3/README.md) | 192 events | The main version and both variants use the same events. Group the versions by event and count each group once. |
| Path selection evaluation | [F4](../f4/README.md) | 192 events | Use independent graphs and reported event outcomes to measure the next choice. |

Restrict file matching for training to the `train` subdirectory. Exclude the instructional examples, audit files containing answers, evaluation inputs, and calibration inputs from the training set for the same experiment. Public ground truth makes verification easier. Disclose any exposure the model has had to the answers. A standalone generator produces the complete training files byte for byte. A solver generates the contents of every assistant field. The corpus contains no real player data, commercial software, third-party model outputs, or game footage.

Run these commands from the repository root with Python 3.10 or later. They use only the standard library and run offline.

```text
python -I -B -S -X utf8 verify.py
python -I -B -S -X utf8 course/check.py
python -I -B -S -X utf8 f3_train/verify.py
python -I -B -S -X utf8 f3/build.py --verify
python -I -B -S -X utf8 f4/build.py --verify
```

The first command verifies the entire release. The second recomputes the training and calibration shards line by line, checking the format, pair boundaries, shard contents, order, and labels. The third recomputes the contrasts for all eight factors, checks agreement between the two solution methods, and verifies that the splits share no fingerprints under any of the four definitions of equivalence. The last two commands rebuild the evaluations from their rules. See [Generation and scoring](../f3_train/README.md), [Training guidance](../f3_train/TRAINING.md), and [Scope of the independence checks](../f3_train/INDEPENDENCE.md).

## Supervision and measurement

The `content` field of the final message in each training record is a string. The string encodes a JSON object with a single key, `choice`, whose value is an uppercase A, B, C, or D. Mask the user text and role template tokens when computing the training loss. For calibration, follow the strict parsing protocol to extract the option index from the generated response. Do not use `id` to predict the answer. We recommend reporting item accuracy, the fraction of pairs with both answers correct, format errors, the truncation rate, and the fraction of pairs in which the model chose the same letter twice. Each shard contains 1,024 lines. Pairs never cross shard boundaries.

When comparing general advice with a summary of the specific state, fix the model, output budget, and unit of analysis before assigning tasks. Extra information can shorten reasoning or distract the model from a decisive condition. Report how many pairs received complete responses under both conditions, alongside results for the full sample with missing responses counted as incorrect. Do not use evaluation scores to select a template or budget after the fact. Assessing whether the actions are reliable also requires independent testing in an interactive world.

## License

The repository’s [noncommercial research license](../LICENSE) applies to the v0.2.0 additions listed in the data card. This course covers only a finite set of deliberately designed rules. Its results do not establish how well a model can play an actual game.
