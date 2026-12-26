# Data Card

[简体中文](DATA_CARD.zh-CN.md)

## Additions in v0.11.0

[Orders](orders/README.md) measures the effect of stack limits, arrivals that cannot be accepted later, compulsory losses and inclusive deadlines. All orders and transactions are synthetic. There are no game observations, model replies, user records or assets in this series. Each question contains its complete rules. The [generator and scorer](orders/orders.py) and [independent simulation tests](orders/test_orders.py) run on a CPU with the Python standard library.

The labeled training CSV contains 7,200 unique questions from 1,440 jobs, including 2,688 positive rows. The development CSV contains 6,720 unique questions from 1,344 jobs. Its 2,688 positives are recoverable through the public generator. Labels are omitted for convenience during evaluation. Parse multiline CSV fields exactly. For model evaluation keep development outside training, deduplicate by exact question and freeze replies before scoring.

Every job contributes five presentations, including a deadline veto. The panels have no shared question text or normalized quantity signatures. They share language, rules and event templates. Families within a panel deliberately overlap. Report eight separate complete-family fractions, the lowest fraction and the rate on constant-answer triplets. An always-negative prediction gets 60% of development rows. A template-based shortcut gets 98.10% but completes none of the 32 constant-answer triplets. A result on this constructed task cannot establish a policy for real play.

## Additions in v0.10.0

[Turnover](turnover/README.md) pairs inventory endpoints with a stated minimum incoming quantity and asks for the smallest feasible incoming and outgoing counts. The [observation table](turnover/observations.csv) has 796 bins derived from 23,522 item-intervals in 927 eligible windows of one closed survival experiment. Only five integer columns remain. The release omits event order, item names, clocks, identities, actions, game assets and provider content. The native log is private. The [independent audit](turnover/audit.py) checks the released bytes and conditional arithmetic.

The two public observation subsets reserve unordered endpoint pairs together. They share a run and can share source windows. Development contains 170 bins, 1,175 occurrences, 267 unique questions with masks and just two ordered families in which the original bins change whether departure is mandatory. An occurrence count is a weight. The per-tick maximum is a hypothetical lower bound that depends on crediting receipts across ticks. The raw sum provides a sensitivity check. Neither identifies what happened to individual items.

The [practice file](turnover/train.jsonl) has 512 separately generated endpoint groups with four bounds each. It excludes every observed endpoint pair in both directions. Use [the tool](turnover/tool.py) to emit Simplified Chinese examples or evaluation packets. Score unique questions once, preserve incomplete responses and report pair and group scores alongside frequency-weighted results. The optional challenge keeps one example per signed change and lower bound absent from both other subsets, including their masks. Its 22 development questions are already part of the ordinary schedule. A correct arithmetic result gives no evidence of successful independent game completion.

## Additions in v0.9.0

[Clearance](clearance/README.md) supplies 512 [training](clearance/train.jsonl) and 128 [public development](clearance/dev.jsonl) families of constructed routes in a plane. Four mutually exclusive farther threat positions give four labeled states per family. The correct answer is the set of routes with full-segment clearance of at least four units and endpoint clearance of at least 24 units from both threats. Equality passes. Two stationary points and straight segments define the entire problem.

[Construction](clearance/build.py) uses exact integer geometry. [Independent checks](clearance/audit.py) evaluate distance as a quadratic, verify every state and reject duplicate relative route layouts under translations, square symmetries or route swaps. Blocks of four related layouts stay together. Each split is balanced between cases decided at the destination and cases decided along a segment. The second group includes matched layouts with identical endpoints and different intermediate turns. Parameter templates recur across splits. They can reward shortcuts. Keep all four families together in resampling or partitioning.

[The reader](clearance/score.py) renders fixed Simplified Chinese questions in both route orders. Give only the system and question text to a model. The identifier is for joining predictions. Score with missing or invalid responses retained and report the denominators for presentations, states and families. Both files and all answers are public. There are no gameplay recordings, model responses, real player identifiers or claims of a survival improvement. The construction does not represent obstacles, motion of threats or feasibility in a particular game.

## Additions in v0.8.0

[Footing](footing/README.md) provides [first observations and health readings](footing/observations.jsonl) from 264 short controlled executions. Matched settings comprise 44 lane layouts and headings, 24 shield conditions and repeats, and 64 oblique approaches. Both negative controls and failures remain. Different series have different instrumentation and changes. Never infer general survival rates or single-change causal effects from the pooled rows.

The [reader](footing/tool.py) renders the two traces in each setting in both orders and groups identical Chinese prompts. There are 59 distinct prompts and 23 nontrivial reversal pairs. [Tests](footing/test_tool.py) check missing measurements, exact comparisons, grouping and malformed submissions. Answer keys are public. Scores support diagnostics, with no held-out performance claim. No model replies, private logs, product code, worlds or game assets are included. Earlier data and tools retain their original bytes.

## Additions in v0.7.0

[Rendezvous](rendezvous/README.md) pairs two controlled movement outcomes in each of 16 fixtures. Each uses one of four floor profiles and one of four headings. The published [measurements](rendezvous/motion.jsonl) use relative block displacements, timing, orientation and health and food indicators. The 32 skill executions occurred in separate resets. A synthetic task specifies where the player wants to meet. There was no in-game delivery.

The [reader](rendezvous/tool.py) reproduces 128 Simplified Chinese prompts. Each presentation crosses two meeting points with both option orders. Submit the model's final answers separately. Scoring distinguishes the choice, its supporting coordinates and complete success across all four variants. Missing replies count as failures. [Tests](rendezvous/test_tool.py) check arithmetic from the displayed positions, the original export fingerprint and controls that can succeed on single rows while failing every family.

This public diagnostic is unsuitable for unseen performance claims. It includes no API transcripts, private user messages, world saves, game assets, training examples from model outputs or model weights. Earlier series retain their original inputs and rules.

## Additions in v0.6.0

[Batches](batches/README.md) covers uncertain stock, reserves and overlapping ingredient choices. Each of the 768 training families contains two orders that differ in one field. The training set has 1,536 distinct net orders under material relabeling and slot permutation. It produces 6,144 Chinese prompts per form, 18,432 overall. A verifier compares maximum flow with subset enumeration for both supply endpoints and all four batch counts. The [unit tests](batches/test_oracles.py) include separate assignment checks.

There are 192 families per intervention and 48 per ordered action transition across interventions. The labels change in 576 pairs. Balancing quotas constrain the construction and do not estimate the prevalence of real inventory problems. The full recipe form N, the normalized form B and the sufficient table form T support different claims. Report first-view and all-view joint success separately by form and by whether the answer changes. Include fixed-rule scores. For example, treating slots independently solves 418 training pairs and greedy assignment solves 553.

The reproducible training file excludes an additional [reference archive](batches/reference.jsonl) of 768 older synthetic training pairs. The older archive has 60 pairs with equivalent effective graphs. Scores on either training file are self-checks. Use the [exporter](batches/tool.py) to present only one question at a time. The public generator excludes training orders by effective resource graph after clipping unusable excess, and accepts additional panels to exclude. Further draws share the construction logic. Keep whole families together, keep labels with the evaluator, and reserve separate tasks for transfer claims. There are no reader predictions or gameplay traces in this addition.

## Additions in v0.5.0

[Promises](promises/README.md) asks which order can be filled soonest after protecting two earlier commitments and a reserve of each material. The 768 families contain 2,304 states and produce 18,432 supervised examples in Chinese. There are 16,896 distinct questions. Families share offers across their states. In the balance presentation, two states of every steady and offset family have exactly the same question and label under a fixed layout. Repeats preserve weighting. Split by whole families and account for related rewrites.

Of the 768 families, 576 require a change of winner and 192 keep their winner. Choosing the fastest offer without checking any commitments solves 48 complete families. Protecting the reserve alone solves 49. Both shortcuts miss every dynamic family on this file. Run the [numerical controls](promises/controls.py) to recompute the counts. Comparing raw ledgers and displayed balances also changes wording and length. These counts describe a training distribution. The release supplies no independent Promises benchmark.

[Courier paired statistics](courier_stats/README.md) adds a separate numerical reader for two-state Courier comparisons. It checks the combinations of scores or counts that a caller supplies. It includes an artificial demonstration, conditional comparisons and small tests. No caller records are provided. A directional sign check is distinct from testing an interaction. Keep private records and block counts local.

These additions are original synthetic material and analysis tools contributed by the McMate project author under the [repository license](LICENSE). This release includes no application internals, private evaluations, real player records, provider responses or model weights.

## Additions in v0.4.0

[Courier](courier/README.md) adds one training file, a reader, a checker, deterministic controls and tests. The McMate project author contributed this original synthetic material under the repository [LICENSE](LICENSE). The file contains 768 pairs in eight contiguous blocks. Every pair contains four offers, two states, a changed-field index and two solver labels. A single rule input differs between states. The least expensive feasible offer must change. No provider output, real player data, application source, adapter weights or evaluation split is distributed in this addition.

The four menus and four isolated offers per state are alternative renderings of 1,536 situations. A fixed cheapest-offer policy gets 384 states and zero pairs right by construction. Even with a perfect rule engine except for the time check, none of the 96 deadline pairs is solved on both sides. Keep whole pairs together, audit by changed field, and include unchanged-winner controls when evaluating new readers. The task omits pathfinding, execution, world perception and long-horizon planning. See the [sampling notes and schema](courier/README.md) for exact limits.

## Additions in v0.3.0

The author of the McMate project (wxen on GitHub, fruit-whisperer on Gitee) contributed [geometry](geometry/README.md) in this release. The repository [LICENSE](LICENSE) applies to the original generator, the pairing scheme, the numerical data shards, the original documentation, the experiments, and the tests to the extent that the author holds the rights to license them. The first clause of the license addresses individual facts and mathematical methods. The splits for earlier data series remain unchanged. All entries in the following table use programmatically generated integer geometry. They contain no responses from external models or content from real players.

| Material | Quantity | Uses and limits |
|---|---:|---|
| `geometry/data/train-*` | 4 × 288 rows, 576 pairs | Training on individual items or pairs and developing geometry algorithms |
| `geometry/data/holdout-*` | 2 × 288 rows, 288 pairs | One-time evaluation. The fixed problems are public and cannot serve as a confidential test. |
| `geometry/ray_equiv` | Eight views per observation | Reuse the same problem to check equivalent transformations. Do not count the eight views as independent samples. |
| `geometry/center` | 432 groups of four records | Designed to investigate failures already observed. Use only for interpretation. Exclude these records from fitting and parameter selection. |
| `geometry/linear` | Three fixed readouts | Fit on the training shards and recompute performance on the holdout problems and the controls designed to explain failures. |

Each row describes a camera, a marker, and three closed boxes. The target class is L, C, R, or N. The [directory guide](geometry/README.md) explains the classes and shows how to verify them by hand. The training and holdout splits use different interventions. Observations, answers, and pairings are in separate files. Give the model only the current observation. The published exact algorithm can recover the ground truth directly. Batch inputs may also reveal which observations form counterfactual pairs. First report the number of correct individual answers and the number of pairs with both answers correct. Then report joint results across views for each task. Do not interpret scores on inputs that already specify occlusion as evidence that a model learned three-dimensional perception from images.

## Additions in v0.2.0

The licensor is the author of the McMate project (wxen on GitHub, fruit-whisperer on Gitee). The repository [LICENSE](LICENSE) covers the original programs, the arrangement of problems and answers, the shards, the manifests, the documentation, and the verification code added in this release. The version tag and commit identifier define the exact snapshot. Closed Resource Flow from v0.1.0 remains unchanged.

| Directory | Source | Uses and limits |
|---|---|---|
| [course](course/README.md) | Generated from rules and solved exactly. Training contains 4,096 pairs and calibration contains 512 pairs, with two rows per pair. | Only the training directory contains `messages` ready for direct supervision. Calibration records contain `id` and `user`. The answers remain in the generation and scoring programs. |
| [f3_train](f3_train/README.md) | Original application scenarios, generator, independent verifier, distribution tables, and tables documenting exclusions based on equivalence | The format examples in `examples` may duplicate records in the default stream. Use feedback only for diagnosis. Do not append it to training records. |
| [f3](f3/README.md) | Original resource allocation decisions for meeting delivery commitments, with 12 strata of 16 events each | Measures the current choice. The solver projects whether subsequent deliveries remain feasible. This does not establish that the model actually completed those deliveries. |
| [f4](f4/README.md) | Original graphs and state transitions covering 6 factors, two types of sensitivity, and two directions of change in the underlying fact, with 8 events per cell | Tests whether the model selects the optimal first move after receiving the event outcome. The tasks include no visual input or continuous movement control. |

Both evaluations use four-option questions in Chinese and score answers against fixed ground truth. The main version and both retest versions each present every event in three ways. Use paired analysis at the event level. Do not count different wordings of the same problem as independent samples. Strict scoring counts missing responses and format errors as incorrect. We recommend reporting invalid responses, truncations, and transmission failures separately, along with the number of samples with valid responses across all conditions being compared and interval estimates for the effects.

The teaching data, calibration data, and F3 reference events have no overlap under any of the four defined fingerprints. The checks cover equivalent representations at different levels of detail, including resource accounting, future feasibility, and menus. The [independence notes](f3_train/INDEPENDENCE.md) give the precise definitions. These checks cannot rule out semantic similarity or prior exposure to related material during model pretraining. The unit of splitting is the generated event. Keep pairs together when resampling and repeat the duplicate checks when splitting material across versions.

This release contains no player records, game textures, raw world saves, outputs from online models, reasoning traces, private source code, or model weights. All conclusions apply only to the discrete systems defined in the problems. Survival skills in an actual game and visual perception require separate experiments.

## Initial release

| Item | Details |
|---|---|
| Identifier | McMate Research v0.1.0, Closed Resource Flow 1 |
| Effective date | 2026-12-15 |
| Licensor | The author of the McMate project (wxen on GitHub, fruit-whisperer on Gitee) |
| License | [McMate Noncommercial Research License 1.0](LICENSE), in Chinese and English |
| Coverage | The materials the project owns and lists in the release manifest, including evaluation programs, tests, the arrangement of problems and rules, licensable forms of the reference labels, and the documentation and its organization |
| Input language | Simplified Chinese |
| Data files | [24 problems](flow/cases.jsonl) and [conditions and presentation order](flow/conditions.json) |
| Reference labels | Computed deterministically on the local machine by [flow.py](flow/flow.py) |
| Runtime | Pure Python with no game runtime dependency or remote calls |

The project created this series to study resource choices. The problems draw on familiar resource management situations. The evaluation defines the quantities, actions, costs, and locations. Choices are computed solely from the stated conditions. The problems and reference answers were developed independently of the service used to answer them. The files contain no model responses, user inputs, actual gameplay footage, saved games, personal information, account credentials, or private software implementations. The author’s account names serve only to identify the licensor and provide contact information.

## Samples and labels

Each problem has a specified starting point. A state within a problem consists of the location, item names, and positive inventory counts. To check that the rules form a closed system, the state graph retains every transition the rules allow, including actions that could in principle follow completion. Official scoring stops as soon as the goal is met. The key used to deduplicate states excludes the step limit. Depending on the path taken, a solvable state may therefore have too few steps left to finish. The reference table gives distances without a step limit and lists every first move tied for optimality.

Each of the six rule families has four parameter variants. Both presentation conditions share the same scenarios and answers. The 48 trajectories do not represent 48 independent worlds, and the 3,014 states cannot be treated as independent samples. For statistical inference, pair the results for each problem at a minimum. Also report results aggregated by rule family. Interpret confidence intervals cautiously because there are only six families.

## Training and evaluation

The initial release assesses multistep decisions, resource conservation, plan feasibility, and response parseability. The problem statements, shortest paths, and all reference labels are public. For noncommercial training on these materials, split by rule family. Keep reordered versions of the same problem, isomorphic variants, and their answers from crossing split boundaries. If training included these problems, test generalization on newly written rule families the model has never seen. The repository has no hidden test set.

## Limitations

Every step costs 1. The environment is fully observable and deterministic. An action can be repeated whenever its conditions are met. The environment has no movement physics, field of view, combat, or companion cooperation. The world stays fixed while the model responds. Inventory shortfalls may encourage greedy choices. Menu order, language, and strict single-letter parsing can all affect results. The scores do not generalize to actual gameplay.

## Rights and versions

The license excludes third-party games, models, trademarks, platforms, and the application itself. Clauses 1 and 5 of the license address the scope of use of individual facts and algorithmic ideas. Hosting platforms may acquire rights under their own terms. See [Section D of the GitHub Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) and the [Gitee Website Terms of Use](https://gitee.com/terms). Check [SHA256SUMS](SHA256SUMS) against the version tag. To report a data error, open an issue in the repository with the version and problem ID. Do not post private logs or access credentials.
