# Offline audit of the Two-Level Delivery Graph

*English translation of the original Chinese report [`REPORT.md`](REPORT.md).*

This report covers a deterministic audit of the item set and programmatic ablations. It contains no responses from models under test, no estimates of model effects, and no conclusions about which system or condition performs better.

## Why test the intervention?

The pilot graph has just two branches. Both require pickup before delivery. Each of the four travel costs ranges from 1 to 4, and service costs 1. If the left station is empty, a courier who goes left must return to the start and then go right. The return trip costs 1. When the left station has a parcel again, the courier can complete either branch directly. Going right is strictly faster while the left station is empty. Across the 256 comparisons after the station reopens, 106 switch to the left branch, 106 still favor the right branch, and 44 end in a tie. The same state update can help correct a mistake or prompt a change to a choice that was already correct. The pilot graph is excluded from the formal item set.

Sampling under fixed quotas retained 192 distinct events from 3518 draws for the formal item set. Each event has a counterfactual in which one record changes. The system under test never sees this version. Always taking the counterfactual's optimal first action in the original event costs 320 extra time units in total. Applying the original event's optimal first action to the counterfactual costs 324 extra units. The number of disagreements is symmetric, but the costs need not be. These proportions reflect design choices and do not estimate natural frequencies.

## Event counts and difficulty

| Factor varied in the record | Events | First action flips | Already carrying a parcel | Staying is optimal | Wait for mode change | Leave despite available pickup | Optimal route crosses levels | Mode actually changes | Total excess time using the counterfactual action |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Availability at a previously visited station | 32 | 16 | 0 | 8 | 0 | 4 | 22 | 12 | 46 |
| Record of a move between levels | 32 | 16 | 12 | 7 | 4 | 0 | 26 | 14 | 95 |
| Pickup during a round trip | 32 | 16 | 16 | 3 | 3 | 0 | 20 | 20 | 52 |
| Whether stays count toward unfinished service | 32 | 16 | 0 | 16 | 0 | 16 | 20 | 13 | 19 |
| Current travel mode | 32 | 16 | 12 | 6 | 4 | 1 | 24 | 15 | 40 |
| Record of a move on the same level | 32 | 16 | 6 | 8 | 1 | 2 | 25 | 12 | 68 |
| Total | 192 | 96 | 46 | 48 | 12 | 23 | 137 | 86 | 320 |

A flip occurs when the same local action symbol ceases to be optimal after the record changes. Executing a move can change the current location, so the same exit can lead to different destinations. “Wait for mode change” counts only cases where staying cannot add service progress at the current location but is still strictly optimal. These cases are a subset of “Staying is optimal.”

In 59 events the courier is empty-handed at a station with a parcel available. Staying is optimal in 36 of them and leaving in 23. The counts for 0, 1, and 2 returns to the start are 20, 124, and 48 events, respectively. Within each factor, the two values of the changed record occur equally often. Flips and stable cases also occur equally often.

| Measure per event | Minimum | Median | Maximum |
|---|---:|---:|---:|
| History records | 8 | 12.0 | 20 |
| Moves executed | 1 | 4.0 | 9 |
| Optimal total time | 1 | 9.5 | 28 |
| Actions in the optimal sequence | 1 | 5.0 | 11 |
| Excess time for the second-best first action | 1 | 1.0 | 11 |

In 154/192 events, the best and second-best first actions differ by just 1 time unit. It is therefore useful to examine both cost and accuracy. The courier remains free to choose subsequent actions after a correct first action. The program verified that the complete shortest sequence is unique.

## Information ablations

| Program or rule | Can recommend an action | Unique first action | Strict hits | Hits allowing ties | Range of total excess time for valid recommendations |
|---|---:|---:|---:|---:|---:|
| Shortest path with the full state | 192 | 192 | 192 | 192 | 0–0 |
| Choose the optimal action for the counterfactual with one record changed | 192 | 192 | 96 | 96 | 320–320 |
| Compare only the duration of the first action | 192 | 88 | 30 | 112 | 95–349 |
| Treat acceptance as execution | 190 | 174 | 71 | 78 | 472–500 |
| Assume the courier is still at the start | 192 | 188 | 167 | 169 | 108–112 |
| Forget that the courier has collected a parcel | 192 | 188 | 168 | 171 | 91–115 |
| Discard accrued service progress | 192 | 191 | 183 | 184 | 11–15 |
| Assume all stations have parcels available | 192 | 188 | 162 | 166 | 92–105 |
| Assume the mode never changes | 192 | 192 | 178 | 178 | 39–39 |
| Apply the scheduled mode immediately | 192 | 192 | 177 | 177 | 44–44 |

Every row has a denominator of 192. Each ablation changes one input or selection rule. After the recommended first action, the courier follows an optimal continuation on the true graph. A strict hit requires a unique, correct recommendation. The more inclusive measure also counts a hit when the correct action is among tied recommendations. For each event with a recommendation, find the minimum and maximum excess time among the recommended actions. Sum the minima for the lower end of the range and the maxima for the upper end. Exclude events without a recommendation.

Treating acceptance as execution led the replay to conclude incorrectly that delivery had already occurred in two cases. When the assumption that the courier was still at the start changed the location, the program also cleared progress accrued elsewhere. These ablations measure sensitivity to deliberately introduced information errors. They do not estimate the effect of the prompt intervention.

## Prompts, blinded ordering, and solution checks

| Edition | Bytes in A | Bytes in B and C | Minimum difference in sequence positions for the same event |
|---|---:|---:|---:|
| 0 | 1760–1845 | 1875–1960 | 42 |
| 1 | 1765–1850 | 1871–1956 | 40 |
| 2 | 1750–1835 | 1859–1944 | 41 |

Each edition contains 576 items. In each arm, each of the four correct letters appears 48 times, and each of the 24 action permutations occurs twice with each correct letter. Each of the six orders of presentation applies to 32 events. Within every event, B and C have exactly the same UTF-8 byte count and character count. Each event has a different correct letter in each of the three editions. A lookup based on menu permutation alone yields only 48/192 correct choices in any edition.

Counting each event once, independent enumeration for the main edition covered 4516 reachable states and 17204 action edges. The shadow versions contributed another 4487 states and 17120 edges. Across all 1728 public prompts and 576 renderings of the shadow versions, the checks compared 9216 first-action costs and the corresponding counts of shortest continuations. There were 0 disagreements. A separate check using absolute time covered 384 state instances and processed 141310 nonempty combinations of time and state.

The machine-readable checks are in `audit/checks.json`. For each event, `audit/events.jsonl` contains the original graph, the replacement record, permutations for all three editions, solution proofs, and ablations. These files contain answers. Never provide them as inputs to the system under test.

## Limits on interpretation

Each graph calls for a single decision in the current state. Its cost assumes optimal choices thereafter. The task measures a local decision after an online state update. The results cannot establish how well a system carries out long sequences of actions autonomously, how well it adapts to stochastic environments, or what share of errors in real systems arise this way.

Matching prompt lengths does not guarantee matching token counts, attention, or information density. If C outperforms B but fails to outperform A, first investigate whether the general reminder interfered with performance. If all three arms score near chance or near the ceiling, the only conclusion is that this item set has limited ability to distinguish performance.
