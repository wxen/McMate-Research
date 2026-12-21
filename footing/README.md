# Footing

[简体中文](README.zh-CN.md) · [Data card](../DATA_CARD.md) · [Project](../README.md)

A fireball disappears. The player takes damage a few ticks later. Did the first loss of health coincide with the removal? Did the player descend even though the block under the starting position stayed in place? Footing tests whether a reader can distinguish these events, compare two observed responses and give the same answer after the two sides trade places.

[Observations](observations.jsonl) contains 132 matched settings and 264 individual executions. The supplied questions describe the observations in Simplified Chinese. The choices and comparison rule are constructed for this diagnostic. A reader can solve each question from the text alone. There are no model decisions, rankings or survival runs in this release.

## Reproduce the diagnostic

Use Python 3.10 or newer from the repository root. The scripts use the standard library and run offline. Commands that redirect bytes below use a POSIX shell.

```sh
python -I -B -X utf8 footing/test_tool.py
python -I -B -X utf8 footing/tool.py verify
python -I -B -X utf8 footing/tool.py export > questions.jsonl
python -I -B -X utf8 footing/tool.py groups > membership.jsonl
python -I -B -X utf8 footing/tool.py answers > key.jsonl
python -I -B -X utf8 footing/tool.py score key.jsonl
```

The last command checks the scorer against its own answer key. For an evaluation, give the reader only the `prompt` value from each exported record. Collect its final JSON object as `answer` and reattach the original `id` outside the model. Keep group membership, observations and answers out of the input. Use fresh contexts and fix the decoding and retry policy before collecting replies. Record timeouts and formatting failures separately. Omit failed IDs from the submission so those questions remain in the denominator.

Submit one UTF-8 JSON object per line, below 8,192 bytes including the line ending. Run `python -I -B -X utf8 footing/tool.py score predictions.jsonl` or use `-` for standard input. Unknown or repeated IDs, duplicate JSON keys, extra fields and invalid values cause rejection. An empty submission gets zero correct.

| Answer field | Rule |
| --- | --- |
| `left_time`, `right_time` | Compare first health loss to first removal. Use `before`, `same` or `after`. Use `no_loss` if no loss was seen, otherwise `unknown` if removal was unobserved. |
| `descent`, `returned`, `lost_support` | Use `neither`, `left`, `right` or `both`. Missing support observations on either side require `unknown` for that field. |
| `prefer` | First favor the side without descent. If tied on that criterion, favor the higher minimum health. Use `left`, `right` or `tie`. |

A return earns no separate preference. A motionless player with lower health can still be preferred over a descending player. These choices are properties of this comparison rule. They are unsuitable as general instructions for an agent.

## Why three denominators matter

Rendering both orders gives 264 views. Some texts recur up to 16 times. The exporter retains one question per byte-identical prompt and checks for conflicting labels. Each ID is the first 20 hexadecimal characters of the SHA-256 digest of the UTF-8 prompt without a trailing newline. The prompt excludes the series, variant name, direction and case ID.

* **59 questions** contribute to `exact` and the six individual `field_hits` counts. Exact credit requires all six answers. The preferred side is left on 20, right on 20 and tied on 19.
* **23 distinct pairs** of unequal prompts contribute to `swaps_correct`. Both orders must be completely correct. The remaining 13 unique questions read identically after swapping sides. They provide no order sensitivity test.
* **132 original settings** contribute to `paired` and `paired_by_series`. The groups file maps each case to the question with the reference on the left and the question with the variant on the left. In 63 cases these IDs match, so one correct answer covers that case. These counts weight repeated displays by their original frequency.

Report the first two scores together and use the last to inspect where errors occur. High agreement under reversal alone can coexist with incorrect answers. All prompts and labels are public, and some classes such as `before` have no positive examples here. Never split by individual views for an unseen test. A broader study needs new underlying measurements and labels.

## Reading the measurements

Each line contains `case`, `settings`, `reference` and `variant`. Both traces come from controlled survival actors in separate Java Edition 26.3 game tests on easy difficulty. Each starts with 20 health and 20 food. The window covers sample ticks 0 through 40 inclusive. It stops early on death or a drop of at least five blocks. A zero is a real observation. JSON null means the event went unseen before the last sample. Events in the same sample have no observable internal order.

| Trace field | Operational definition |
| --- | --- |
| `events.hurt` | First health reading below 20 |
| `events.removed` | First time the tracked fireball was marked removed |
| `events.returned` | First time ownership changed to the actor and velocity had a positive projection toward the launch direction |
| `events.descent` | First sample with Y more than 0.6 blocks below starting Y |
| `min_hp_millionths` | Minimum recorded health multiplied by one million and encoded as an integer. The scale preserves the printed readings without implying sensor precision. |
| `alive_at_end` | Alive at the final sample, true throughout this data set. Later falls and injuries lie outside the window. |
| `support_lost` | Whether the original supporting block was ever observed as air. This flag is absent from the shield series. |
| Shield-only events | `blocking` is the first active block, `burning` the first sample with the actor on fire and `lane_fire` the first fire block along the lane at foot level. |

A block that stays in place does not keep a moving actor above it. Of 216 traces with support measurements, 56 show descent even though the original support was never observed as air. A return records a velocity direction and ownership. It says nothing about whether the source was struck.

## Settings and observed counts

A fixed ghast with AI disabled serves as the source where applicable. Each bearing uses one of the four cardinal directions. The variant can return an eligible projectile when lateral escape is constrained and a shield is unavailable. The reference lacks that behavior. Other defenses remain possible. The slope variant also includes a movement handoff change. Read the series separately. These comparisons do not isolate that change.

| Series | Settings | Descents | Health losses | Returns | Removals | Preferred ref / tie / variant |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lane | 44 | 24 → 8 | 28 → 8 | 0 → 20 | 36 → 36 | 0 / 24 / 20 |
| Shield | 24 | 0 → 0 | 11 → 10 | 0 → 0 | 24 → 24 | 4 / 14 / 6 |
| Slope | 64 | 28 → 0 | 36 → 8 | 0 → 32 | 62 → 64 | 2 / 30 / 32 |

Each arrow compares counts in the reference and variant. The rows include original behavioral check failures and negative controls. Settings share geometry and directions. They do not represent independent draws from a survival world.

### Lane

The actor carries an iron sword. The default is a one-block-wide obsidian lane extending from position 0 to 9 toward the source, with no rear support. The incoming fireball starts 8.75 blocks forward, one block above the feet, at speed 0.46 blocks per tick. The source is 15 blocks forward. Each heading uses all 11 layouts.

| Setup | Change from the default |
| --- | --- |
| `edge` | Default |
| `fast` | Initial speed 1.55 |
| `rear-facing` | Start facing 180 degrees away |
| `fragile` | Netherrack support |
| `strip` | Extend the lane back to −7 |
| `platform` | Extend back to −7 and widen to 19 blocks |
| `protected` | Extend back to −7, equip an offhand shield and place light blocks along the lane at foot level to inhibit ignition |
| `barrier` | Four-block-high obsidian obstruction six blocks forward |
| `bystander` | Cow ten blocks forward |
| `unowned` | Projectile has no owner |
| `quiet` | No projectile |

Twenty reference executions failed the expected return check in the first five layouts. Dropping them would remove the main comparison. In the full lane series the starting support was lost four times in the reference and zero times in the variant.

### Shield

Use the extended strip and shield. Light blocks inhibit ignition in two repeats per heading. In the other four repeats per heading ignition is possible. All executions show blocking before removal. With ignition possible, 11 of 16 reference and 10 of 16 variant executions show health loss. All 21 first losses occurred after removal. No first loss appeared in the blocked-ignition condition.

Repeats use separate game states without matched random draws. The sequence is consistent with a later hazard. It does not identify the damage source, prove a shield failed or establish the effect of a one-case difference.

### Slope

The actor holds a diamond pickaxe. Cross four headings, two floor widths, two slopes, two nominal ranges and two coupled aim and facing settings. Width 1 supports only the starting cell. Width 17 means a centered 17 by 17 obsidian platform.

For a horizontal bearing `(x, z)`, normalize `(x, z) + 0.4 × (−z, x)`. Add vertical component `rise_per_100 / 100` to that unit vector and normalize again to obtain the ray from the aim point toward the launch. The vertical component before the last normalization is 0.58 or −0.48. Aim 0.9 blocks above the starting feet. With `shifted` true, move the aim 0.58 blocks along the perpendicular to the horizontal unit vector and use yaw offset +168 degrees. Otherwise use no shift and offset −70 degrees. This design cannot separate aim from facing.

The fixture advances the projectile speed and remaining distance numerically before launch. It starts at speed 0.1, updates speed to `(speed + 0.1) × 0.95` and subtracts the updated speed from the range until the range is at most 13. The actual starting ranges are 12.748 and 12.404 blocks for nominal distances 24 and 52. Starting speeds are 1.108 and 1.616. Fields ending in `_milli` store rounded thousandths. The game test covers only the final approach.

The variant still took damage in eight of 32 broad-platform settings. All eight combined the higher source with the aim shift. Two slope comparisons favored the reference. These exceptions matter when deciding which trajectories to test next.

See the [license](../LICENSE) for conditions on reuse.
