# Training and Calibration Guide

[简体中文](TRAINING.zh-CN.md)

## Why the questions come in pairs

Each question states all the task rules. You must commit to a first action before you learn which delivery branch occurs. Three regular projects and one withdrawal option share a budget. Withdrawal still requires you to meet all subsequent commitments. Only one consequential condition changes within a pair. All other values, table headings, and menu entries stay the same. The optimal answer letters always differ. The generator also checks that both regular actions being compared are immediately affordable in both questions.

|Factor|Change from the less constrained case to the more constrained case|
|---|---|
|Mandatory delivery|Increase the next quantity due for one material.|
|Correction|Reduce the available quantity through a correction to the recorded balance.|
|Stock on hold|Increase the quantity that cannot be used.|
|Delivery timing|Move part of the same shipment from the early delivery to the late delivery, keeping the total quantity constant.|
|Branch|Reduce one delivery quantity in just one possible branch.|
|Minimum final stock|Raise the minimum balance required at the end.|
|Budget|Reduce the total amount available to pay fees over the entire task.|
|Labor hours|Increase the hours for one reallocation row without changing its material requirements or fees.|

In the less constrained case, the optimal action uses more of one particular material than the alternative regular action, yet has a lower total cost. In each block of 32 pairs, the generator also requires that action to cost more up front in 8 pairs. It still pays off because it avoids replenishing another material later. Having no need to reserve stock means only that keeping more of this particular material does not justify switching to the alternative. Other materials still matter.

Now consider the more constrained question in each of the 32 pairs. In 16 pairs, using more of that material leaves at least one branch with no solution. In 12 pairs, it remains feasible but raises the worst-case sum of fees and labor hours. In 4 pairs, no regular project is feasible and an authorized withdrawal works. Negative controls also cover withdrawal that is unavailable, prohibited, unaffordable, or affordable initially but infeasible later. Maximizing the amount held in reserve is not an objective.

## Exact task definition

Let v be the vector of available quantities for the three materials. Compute v by adding the current correction to the recorded balance and subtracting stock on hold. The recorded balance already accounts for quantities settled before the opening entry. An action's material vector gives the net amounts paid out. Negative entries add to inventory. Cumulative fees must stay within a hard budget at every step. Labor hours count only toward total cost.

1. Choose one of four first actions. It must be available, authorized, and affordable. The choice is irreversible. Let a be the vector of material payments for this action.
2. Add the early delivery e and then the delivery z from the branch that is revealed. Choose one reallocation row m and pay the mandatory delivery d. Every component of the remaining balance v−a+e+z−m−d must be nonnegative.
3. Add the late delivery l and choose one completion row c. Each final balance must meet the corresponding minimum in f. A late delivery cannot make up for a negative balance at the previous step.
4. For each branch, enumerate all 3×3 continuations and select the one with the lowest sum of fees and labor hours over the entire task. A first action is infeasible if any branch lacks a solution. Feasible regular projects take priority over feasible withdrawal. Within a category, take each project's highest branch minimum. Choose the project with the lowest such cost.

There must be a single strictly optimal first action. For that action, the minimum-cost continuation must also be unique in every branch. In a branch that does not determine the worst-case cost, a more expensive continuation might leave the worst-case value unchanged. The worked solution still uses the cheapest continuation in each branch. The task gives no probabilities, so the solver does not use expected values. Only requirements stated in the question apply.

## Using the training data

`examples/train.jsonl` contains four message records in two pairs for direct inspection. Each row contains only `messages`, with the user message first and the assistant message second. The assistant content is a JSON string with a single key, such as `{"choice":"A"}`. Use one of the four uppercase answer letters. Do not expand the response into prose or append an explanation. The generator already permutes material names, coordinates, menus, branches, and continuation rows. No additional presentation variants are needed.

Run this Python snippet from the current directory to read one record at a time. You can connect the iterator to your own trainer. The snippet writes no files and makes no external requests.

```python
from teach import iter_train, iter_calibration, parse

for row in iter_train(pairs=32):
    user, target = row["messages"]
    assert user["role"] == "user" and target["role"] == "assistant"
    assert parse(target["content"]) in ("A", "B", "C", "D")

assert all(set(q) == {"id", "user"} for q in iter_calibration(32))
```

- Use the trainer's native message template and process each row independently. Compute supervised loss only on the assistant target. Mask the user input and padding. Preserve the full tables, rules, final option, and target without truncation. Determine the required context length with the tokenizer you use.
- Include both questions of a pair in the training split and have the model answer them separately. Keep each in its own conversation. You may shuffle rows in the trainer. Reading the same fixed prefix again adds no new events. Record the version, pair count, digest, and number of epochs.
- Training and calibration already have separate, intact pairs. Do not pool the splits and randomly divide individual rows again. Explicitly restrict the repository's training data source to the output of `teach.py train`. The miniature samples overlap with the full streams, so do not append them again.
- Reserve the adjacent evaluation directory exclusively for the final sealed evaluation. Never use it for further training, prompt tuning, generating preference pairs, creating synthetic variants, or selecting checkpoints. Running the duplicate checks grants no permission to train on the original questions.

## Calibration and failure checks

`examples/calibration.jsonl` also contains four rows in two pairs. Present only the `user` field, one question at a time, and keep `id` locally. The scoring interface accepts only normalized records with two fields. Use `parse` to convert each response to a single letter or a null value. The parser strictly rejects multiple keys, duplicate keys, letters outside the allowed uppercase choices, added explanations, and code fences. Submit `None` for a malformed response, using `null` in JSONL. Do not drop failed rows and recalculate the denominator.

```python
from teach import iter_calibration, evaluate

# 固定选第一项用于检查管道，完全离线。
pred = ({"id": r["id"], "choice": "A"} for r in iter_calibration(32))
result = evaluate(pred, pairs=32)
assert result["total"] == 64 and result["pairs"] == 32
```

You can also send these normalized records to the standard input of `python -I -B -S -X utf8 teach.py score --pairs 32`. The scorer rejects unknown identifiers, duplicate identifiers, and extra fields. The opaque identifiers serve only as join keys. Public source code cannot guarantee secrecy.

We recommend reporting both `share_correct` and `share_both`. The latter requires correct answers to both questions in a pair. Also report `low_correct`, `high_correct`, the missing response rate, and the invalid format rate. When analyzing differences, resample whole pairs. Do not treat the two questions in a pair as independent observations. Calibration is for development and cannot serve as an unseen external evaluation.

The records in `examples/feedback.jsonl` correspond one for one to the miniature training examples. Each deliberately tries the optimal action from the other question in the pair to show numerical evidence of the error. `explain` shows a feasible solution, budget overrun, shortfall, or loss computed by the program. It contains no actual responses or model reasoning. Consult explanations only after answering. The interface cannot look up evaluation questions.
