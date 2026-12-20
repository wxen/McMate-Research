# Rendezvous

[简体中文](README.zh-CN.md) · [Data card](../DATA_CARD.md) · [License](../LICENSE)

A hungry companion can wait for a player or walk three blocks down a slope. The player gives a landmark and an offset for the meeting. Can a model select the action that ends at the meeting point, explain the two positions and change its choice when the location changes?

For example, imagine the companion starts at (10, 9). A walk to the east ends at (13, 9). The marker is (16, 5). An offset of (−6, 4) puts the meeting at (10, 9), so the right choice is to wait. Changing only the offset to (−3, 4) makes walking correct. The example is illustrative. The actual inputs are in Simplified Chinese.

## Run a check

From the repository root, use Python 3.11 or later. The tools use only the standard library and require no network connection.

```sh
python -I -B -X utf8 rendezvous/tool.py verify
python -I -B -X utf8 rendezvous/test_tool.py
python -I -B -X utf8 rendezvous/tool.py export
python -I -B -X utf8 rendezvous/tool.py score responses.jsonl
```

The export contains 128 JSON lines with just `id` and `prompt`. The identifier is the lowercase SHA-256 of the prompt's UTF-8 bytes. The complete export uses LF endings and has digest `4e58bc9b0ea40191eb4ff726d598bd34bc71f4bd59a6eb85807e904d7e7e5579`. Send only the value of `prompt` to the model as a single user message. Reset context for each request. Keep the same model, settings, output limit and timeout in the two conditions. Preserve the first attempt, including failures. Record the provider, exact model, token cap, decoding settings, run date and prior exposure alongside the results.

Supply one UTF-8 JSON object per line to `score`. A hyphen reads standard input. The following example uses a placeholder ID.

```json
{"id":"replace-with-exported-id","status":"complete","text":"{\"choice\":\"B\",\"meeting\":[13,9],\"end\":[13,9]}"}
```

| Field | Meaning |
| --- | --- |
| `id` | The exact exported ID, once at most |
| `status` | `complete`, `cut`, `timeout` or `error` |
| `text` | A string containing the final answer. Use an empty string for failed requests |

An answer must fit in 640 Unicode code points. It must be one JSON object with exactly `choice`, `meeting` and `end`. The choice is `A` or `B`. Each position is an array of two JSON integers between −1000 and 1000. X increases eastward and Z increases southward. Framing text, extra fields, repeated keys, booleans and decimal coordinates invalidate the answer.

The reader rejects malformed records, unknown or duplicate IDs and lines above 65,536 bytes including the newline. It keeps unanswered IDs in the denominator. A failed status overrides any text in that record. A bad answer in an otherwise valid record earns zero. No answer text appears in the report.

## What was measured

[Motion records](motion.jsonl) cover four floor profiles crossed with four travel directions. Each family has two independent resets in a controlled game test. One executed the ordinary wait action. The other executed the ordinary walk action. The harness requested each branch separately. The records summarize block displacement, duration, health and food. The task adds a fictional meeting with the player afterward. No player handoff, free model choice or survival completion occurred in these 32 measurements.

| Profile | Heights at the start and three steps | Historical role |
| --- | --- | --- |
| first | 0, −1, −1, −1 | train |
| middle | 0, 0, −1, −1 | train |
| last | 0, 0, 0, −1 | validation |
| both | 0, −1, −1, −2 | test |

Each record uses relative coordinates. `turn` gives the starting yaw relative to the walking direction in degrees. Each branch has `delta` in X, Y, Z order, completion `ticks` and final state. The harness checked a further 20 ticks of stability after completion. Health stayed at 2.2 points, represented by 22 tenths. Food stayed at 11. Wait took 300 ticks. Walking took 34 to 69 ticks. These timings describe the controlled fixtures. Repeated runs can differ. The implementation uses the observed destination to score the horizontal choice. It gives neither the floor profile nor the observed timing to the model.

The reference grid uses artificial origins and markers. [The order file](order.json) stores the original interleaving as zero-based indices into the sorted families, then the target, order and endpoint flags, with the last flag changing fastest. The two target conditions change the offset. Reversing the menu swaps the letters. The second presentation adds both estimated endpoints without marking the correct one. All 128 prompts match the original controlled probe byte for byte.

## How to read a comparison

For each presentation, 16 families produce 64 questions. A full family requires both targets in both menu orders to pass together.

- `right_action` counts valid answers with the right letter.
- `right_coordinates` counts correct meeting positions and correct endpoints for the action the model actually selected. A model can explain the wrong action accurately.
- `joint` requires both checks on a single answer. The four order and target subcounts each have denominator 32.
- `complete_families` counts families with four joint successes. A gain is a family that passes only with the endpoint information. A loss is the reverse. The report shows both counts by floor and overall.
- `sign_two_sided` gives the exact two-sided binomial sign calculation for discordant families. With zero discordances it returns 1. Shared floor designs and reused prompts limit independence. Treat this as a descriptive summary.

Use `python -I -B -X utf8 rendezvous/tool.py demo wait` to generate artificial predictions in the response format. Other controls are `walk`, `first`, `second`, `oracle`, `bad-end`, `cut` and `empty`. Constant choices receive correct coordinates from the reference calculation. Even with that advantage they score 32/64 joint and 0/16 complete families per presentation. The oracle scores 64/64 and 16/16. The wrong-endpoint control selects every right action but earns zero joint credit.

## Original observation and limits

One controlled run used DeepSeek V4 Pro at high reasoning effort with a 1,536-token output budget for each request. All 128 requests returned. The native presentation completed 59/64 joint answers and 11/16 families. Showing both estimated endpoints yielded 64/64 and 16/16. All 123 completed answers passed both checks. Five native answers hit the output cap. This difference concerns completion under a fixed budget. It cannot establish an accuracy gain among completed answers. Five gains and zero losses give a descriptive two-sided sign value of 0.0625.

The scorer was checked privately against all 128 original per-request outcomes. This release omits the API records and all model text. It can reproduce the prompts, reference labels, controls and scoring procedure. Repeating the model experiment requires a new inference run. Public exposure makes every family a diagnostic. Keep the entire set out of held-out performance claims and treat the historical roles as provenance only. This release provides no training split or trained model.

The [repository license](../LICENSE) covers the published project materials. The package contains no application code, game assets, world saves, user chat or model weights.
