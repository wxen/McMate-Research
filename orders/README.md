# Can the original order still be delivered?

[简体中文](README.zh-CN.md) · [Training rows](train.csv) · [Development rows](dev.csv)

A full bag can accept more units if they merge into an existing stack. A slightly larger stack can also leave a slot free for a later arrival. An item rejected too early is lost even if space opens later. This diagnostic asks when extra capacity changes delivery and when it makes no difference.

## Decision rule

The bag has five slots. Each holds one stack of one material. Wraps have their own stack limit. Pins, rings and tags share the ordinary limit. Pack equal materials into as few stacks as possible. Process events in increasing numeric time. Fill matching stacks first, then empty slots. Reject excess permanently. All removals are compulsory. The only simultaneous events remove different parts and commute.

At presentation, answer **1** if the bag still covers the original bill and its inclusive deadline has not passed. Otherwise answer **0**. Surplus is allowed. A separate live order for the same parts cannot extend the original deadline.

## One job at three limits

Start with five pins, five rings, fourteen wraps and two tags. Wrap stacks hold eleven. Add a tag, remove three wraps, offer five rings, remove five wraps, offer six pins, then discard four pins and three rings. Present a bill for seven pins and five rings on its deadline.

| Ordinary limit | Final pins | Final rings | Answer |
|---|---|---|---|
| 8 | 4 | 7 | 0 |
| 9 | 5 | 7 | 0 |
| 10 | 7 | 7 | 1 |

Removing three wraps frees one slot. At limits 8 and 9 the rings take it. At 10 all ten rings fit in one stack, so all six offered pins enter. The 8–9 pair is stable, the 9–10 pair flips, and the three jobs also score together.

## Matched families

Each split starts with 832 core jobs. Each job has five views. The reference, a different line order, an extra harmless tag and a one-step deadline extension share an answer. A one-step earlier deadline always gives 0. Every core family has equally many positive and negative reference answers.

| Family | Train | Dev | Jobs per family |
|---|---|---|---|
| `timing` of slot release | 32 | 32 | 12 |
| `merge` into a full bag | 48 | 48 | 4 |
| `surplus` after losses | 48 | 48 | 4 |
| `transfer` of a slot to a later lot | 16 | 16 | 4 |
| `capacity` flip | 320 | 224 | 2 |
| `stable_zero` | 144 | 144 | 2 |
| `stable_one` | 144 | 144 | 2 |
| `triplet` | 256 | 256 | 3 |

Test both neighboring ordinary limits for every core job. Keep every live flip. For timing jobs with a flip and all transfer jobs, keep both neighbors. Only the ordinary limit changes within a triplet. Read from low to high, each split has 112 triplets each of `001` and `011` plus 16 each of `000` and `111`. The flat triplets test both directions of stable change. Each stable edge scores separately. The 96 additional training flips from merge jobs remain pairs. Expanding merge jobs into triplets would introduce shared numerical signatures.

For each part, subtract the ordinary limit from both its initial plus offered quantity and its required plus discarded quantity. Sort the two pairs to remove part names. The resulting **42 training and 39 development signatures** are disjoint. Exact question texts are also disjoint. Individual numbers, event templates and phrasing recur.

## Reproduce and score

Use Python 3.11 or later with the standard library. From the orders directory run the following commands offline.

```sh
python -B test_orders.py
python -B orders.py train
python -B orders.py dev
```

The tests run in memory. An independent simulator parses the printed questions and packs one unit at a time. It checks the event states and all 1,664 neighboring limits per split. Each starts full, preserves positive quantities and covers the bill before the final losses.

The last two commands stream CSV to standard output. Training has 7,200 unique rows with `question,answer`. Development has 6,720 with `question` alone. Use a CSV reader for multiline fields. Shuffle independently, present one question at a time and freeze predictions before scoring.

Pass pairs of question text and integer predictions to `orders.grade_dev(replies)` or `orders.grade(split, replies)`. Unknown and duplicate questions raise errors. A missing, invalid or wrong answer fails every family containing that view. Each question appears once. A triplet requires all 15 answers. Its center can also belong to a core family and two pairs. Report `complete / families` for each of the eight rows and their minimum. Also check the 32 flat triplets separately. Memberships overlap, so pooling them would count some answers repeatedly.

### Score a file of predictions

Copy the development table and add an `answer` column. Keep both headers in the order `question,answer`. Use UTF-8 and a CSV writer so embedded newlines stay intact. Run `python -I -B -X utf8 score_orders.py replies.csv` from this directory. The scorer accepts exactly `0` or `1`. Other values count as invalid. Missing questions fail. Duplicate or unknown questions stop scoring.

The JSON report gives row totals, family counts, the lowest complete-family fraction and four triplet patterns in increasing order of the ordinary limit. For the flat-triplet rate, add the complete counts for `000` and `111` and divide by 32. The reports contain no raw predictions.

## Shortcut checks and limits

A 17-entry lookup uses five comparisons about wrap release, event timing, supply, requirements and lot sizes. It learns live answers at the most frequent ordinary limit for each training presentation time. All rules below reject expired orders. All pass the 144 core development families.

| Rule on live questions | Flip | Stable 0 | Stable 1 | Triplet |
|---|---|---|---|---|
| Ignore the ordinary limit | 0/224 | 144/144 | 144/144 | 32/256 |
| Invert the lookup at every other limit | 224/224 | 0/144 | 0/144 | 0/256 |
| Predict 0 below the usual limit and 1 above it | 224/224 | 128/144 | 128/144 | 224/256 |

The last rule gets 6,592 of 6,720 development rows right while missing every flat triplet. Family scores expose this error. The generator and templates are public, so labels can be reconstructed and other shortcuts may succeed. These results diagnose specific prediction patterns. They cannot establish which procedure produced a correct answer or prove general reasoning ability.
