# F4.1 Analysis Preregistration

*English translation of the original Chinese preregistration [`PREREG.md`](PREREG.md).*

This local analysis plan was frozen before any system under test responded. It was not registered externally. The item set has been checked using custom rules, a shortest-path solver, and synthetic indices. The correct answer, stratum, ablation results, and difficulty of every item are known in advance. No responses from systems under test are included. The package provides the frozen manifest and file hashes.

## Primary question and experimental unit

For the same decision, does replacing general review advice with an equally long factual summary that can be verified from the history increase the rate of optimal first choices? Interpret the results only as evidence about this specific change to the interface. The summary adds no new facts. It may reduce the burden of replaying the history or distract the reader. The design cannot identify a specific cognitive process.

The sole confirmatory primary outcome is the difference in accuracy between C and B in edition 0, calculated as C minus B. The test is two-sided. The expected direction is positive. A is the baseline with no extra line, B adds general advice of matched length, and C gives the exact current state. The two secondary contrasts are C minus A, which measures the practical gain over the base prompt, and B minus A, which measures the effect of the general reminder.

If no primary system was specified in advance, report descriptive results only. For confirmatory comparisons involving multiple systems, designate a single primary system and its decoding settings before the first request. Treat the other systems as planned replications or exploratory evaluations. Do not select the best-performing system after seeing the results.

The units of analysis are 192 original events, with a fixed allocation of 6 factors × 2 levels of first-action sensitivity × 2 factual variants × 8 cases. Within an event, the three arms share the graph, action records, and menu. The counterfactual version of each event, called its shadow, is for auditing only. The main edition contains 576 items. Retest editions 1 and 2 each contain 576 items. Retests do not increase the number of independent events. The automated solver provides a reference. Its performance cannot establish the effect of the intervention on models.

## Freezing the protocol, collecting responses, and handling deviations

- Before the first item, freeze the item set hashes, system version, common context, inference settings, output budget, time limit, cache isolation, and failure handling. Keep them consistent across all three arms, all three editions, and all rounds for the same system. Present each item independently, without previous results, batch context, tools, indices, or extra instructions. Send only the item's `user` field.
- Follow the original order from `iter_requests`. Keep one final record per blind ID. Do not request another response if an answer has already appeared or if it is unclear whether the item was processed. Unless a separate transport retry rule was frozen in advance, do not retry. Do not replace failed items with new graphs or stop early based on the results. Do not inspect effects by arm or tune parameters until the complete main edition has been sealed.
- The original plan starts with edition 0 and reserves editions 1 and 2 for two independent retest runs. Completing only the main edition is allowed. If using retests, decide in advance whether to run both and keep the settings unchanged. Report every edition started. Do not choose editions based on retest performance or substitute a retest for a failed main edition.
- Accept only a JSON object with the single key `choice` and an unescaped letter from A through D as its value. Standard JSON whitespace is allowed. Count duplicate keys, extra keys, code fences, explanations, out-of-range indices, and missing responses as incorrect. Track missing and invalid responses separately. Each arm has a denominator of 192. Reject duplicate blind IDs, IDs from another edition, unknown IDs, and fabricated scores. Report statistics with the fixed denominator even if responses are missing. When `complete=false`, no confirmatory conclusion is allowed. If invalid and missing responses together exceed 5% in any arm, report interface or execution risks first.
- Report communication failures, shared context, extra assistance, and changes in version or order separately as deviations. If an ambiguity emerges after results have been seen, preserve the original scoring, publicly flag the affected condition, and recheck it under a new identifier. Do not delete items or change answers in place.

## Primary analysis

For each event, subtract the indicator of a correct response in B from the indicator of a correct response in C. The point estimate is the mean of these 192 differences. Let g count events where C is correct and B is wrong, and h count the reverse. The primary statistic is (g−h)/192.

Use the exact two-sided McNemar test with a binomial distribution of g+h trials and probability 1/2. Double the smaller of the two inclusive tail probabilities and cap the result at 1. If there are no discordant pairs, use 1. The significance threshold is 0.05. Claim an advantage over the reminder of equal length only when the estimate is positive and the primary test is significant. Explicitly report harm when the two-sided primary test finds a significant negative effect.

Apply the Holm correction to the exact two-sided p-values for the two secondary contrasts within the main edition. A win for C over B does not establish improvement over the baseline without a reminder. State separately whether the summary helps relative to general advice and whether it also helps relative to the base prompt.

Recommend broader independent validation only if the primary contrast is positive and significant, C minus A is also positive and significant after the secondary correction, and the point estimate for C minus B in the stable group is at least −3 percentage points. The stable-group threshold is a screening rule. A net loss of 3 correct choices among 96 events fails the screen. This rule cannot substitute for a noninferiority test.

For every contrast, report the net difference, gains, harms, cases where both arms are correct, cases where both responses are valid, cases where the two valid choices differ, and cases where both are wrong and the choices differ. Provide a 95% stratified bootstrap interval at the event level. Use the fixed seed 410752 and draw 8 events with replacement from each cell. Resample all three arms and the relevant editions of each event together. Run 5000 replicates, sort the results, and use the 125th and 4875th values.

The interval describes variation across events under the fixed quotas. It does not cover variation from repeated generations by a single model. The exact test also assumes that, under the null hypothesis, the two directions of discordance are exchangeable independently for each event. If there is memory across items, drift between batches, or a shared failure, limit interpretation to descriptive results.

The number of discordant events determines the discrete threshold for significance. The table gives the smallest favorable counts that reach two-sided significance at 0.05. It helps identify when the evidence may be insufficient and makes no advance guarantee of power.

| Total events with a gain or harm | Minimum gains | Corresponding harms | Minimum net increase in correct choices |
|---:|---:|---:|---:|
| 6 | 6 | 0 | 6 |
| 12 | 10 | 2 | 8 |
| 24 | 18 | 6 | 12 |
| 48 | 32 | 16 | 16 |
| 96 | 59 | 37 | 22 |
| 192 | 111 | 81 | 30 |

## Prespecified checks for disagreements and harmful changes

1. For the 96 flip events and the 96 stable events separately, report gains minus harms, cases where both choices are wrong but differ, and excess time. In the flip group, also count selections of the shadow's optimal action as `twin_error`. Such a choice is consistent with another set of facts but does not reveal the reasoning used. In the stable group, count an event as a harm when B is correct and C is wrong. Apply the same rule when comparing C with A.
2. Record failures to stay when staying was optimal, unnecessary stays, the valid response rate, and the error rate. Only valid choices contribute to `missed_wait`, `extra_wait`, and `twin_error`. In each arm of each edition, staying is correct in 48 cases and another action is correct in 144. Divide all differences in the main table by the full arm denominator. For conditional rates, use the corresponding subgroup size separately. Report the six strata and 24 cells descriptively only. Do not screen individual cells for significance.
3. Loss on an item is the total time for the chosen first action followed by an optimal continuation, minus the true shortest total time. `loss` sums the excess time for valid choices. `valid_mean_loss` is the mean over valid choices. For a missing or invalid response, use 0 as the lower bound and the excess time of the worst first action for that item as the upper bound. Report the difference for events with valid responses in both arms and the worst- and best-case bounds on the difference using the full denominator. The lower bound of 0 is not an observed loss.
4. Report each retest separately. Report `clustered` only when all three editions are complete. Average the differences across the three editions within each event, then take the mean across the 192 events. Classify an event as positive or negative by the sign of the sum of its three differences. Do not test the 576 pairs as independent observations. Across editions, `paired` counts observations. The event counts are `correct.gain_groups` and `harm_groups`. Retest p-values are descriptive only. Do not report an additional binomial p-value that treats editions as independent.
5. To assess consistency across editions of the same event, first map each choice back to its internal action. Include only events with valid responses in all three editions in the denominator. Within one edition, `score.compare` classifies disagreements between two systems into mutually exclusive categories. Separate invalid and missing responses first. A pair qualifies as correct on just one side only if both responses are valid. Do not pool larger systems, smaller systems, and the program as extra independent events. Differences between systems are descriptive only.

Stop using an edition and retain its original hashes if the independent program disagrees with the solution, if byte or menu balance fails, or if the underlying facts of any item admit more than one interpretation. Passing the programmatic checks establishes reproducibility for the defined finite problem. It does not establish a real-world benefit from the reminder.
