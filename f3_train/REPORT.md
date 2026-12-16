# Offline Verification Report for the Limited Resources Curriculum

[简体中文](REPORT.zh-CN.md)

The frozen version is `keep-or-use-v1`. All figures come from finite tasks designed for this curriculum, exhaustive enumeration by the verification programs, and synthetic interface tests. No model was trained or asked to answer questions. The verification used no application data. The default counts were recomputed with `verify.py` and the maximum counts with `verify.py --max-size`.

## Default prefixes

|Measure|Training|Calibration|
|---|---:|---:|
|Pairs of contrasting questions|4096|512|
|Questions|8192|1024|
|Pairs per factor|512|64|
|Occurrences of each correct answer letter on each side of a pair|1024|128|
|Pairs in which using more material is optimal in the less constrained case despite a higher immediate cost|1024|128|
|Pairs in which using more material becomes infeasible in the more constrained case but another regular action works|2048|256|
|Pairs in which using more material remains feasible in the more constrained case but costs more|1536|192|
|Pairs in which only withdrawal is feasible in the more constrained case|512|64|
|Questions with two possible delivery branches|4626|596|
|Questions in which the optimal first action requires different optimal continuations in the two branches|1014|131|
|Questions in which withdrawal is restricted or unaffordable at the first step|2112|250|
|Questions in which withdrawal is possible at the first step but cannot meet all later commitments|460|63|
|Questions with restrictions on the scope of authorization|2344|324|
|First actions checked|32768|4096|
|Combinations in the Cartesian product of first actions, branches, reallocation rows, and completion rows|461448|58320|
|Feasible policies for responding to the branches|489196|62230|
|Longest user input in UTF-8 bytes|1515|1513|
|Bytes in the exported JSONL stream|13311356|1610815|

The verifier checks all four first actions. The Cartesian product includes combinations whose first action has already been ruled out. Those combinations require no further individual calculations. A feasible policy specifies one valid continuation for each branch after committing to a first action. The verifier checked 551426 feasible policies across the two splits. The forward and backward calculations agreed exactly on the feasible continuations in each branch, the fees, and the objective values.

## Gains, losses, and simple strategies

|Comparison between two regular actions with a strict cost difference|Pairs|Minimum loss|Median loss|Maximum loss|Total loss|
|---|---:|---:|---:|---:|---:|
|Training, reserving too much in the less constrained case|4096|1|4|19|18482|
|Training, costly recovery in the more constrained case|1536|1|5|15|8185|
|Calibration, reserving too much in the less constrained case|512|1|4|20|2401|
|Calibration, costly recovery in the more constrained case|192|1|5|16|990|

For each action, take the minimum total cost in each branch and then the maximum of those minima. The loss is the difference between the two actions on this measure. The report lists infeasible actions separately without assigning an arbitrary penalty. In the less constrained case, the comparison uses a feasible regular action that reserves more material and the regular action that uses more of it. The same comparison applies even when withdrawal is the only feasible choice in the other question.

The simple strategy chooses the regular project with the lowest immediate sum of fees and labor hours among those executable now. In training, 8054 questions had a unique cheapest first action, and that action was correct in 3810 of them. Across all 8192 training questions, the strategy scored only 3888 correct answers even when every tie that included the correct answer counted as a hit. The corresponding calibration counts were 1008, 483, and 493 across 1024 questions. This baseline tests a single short-sighted rule. It cannot establish how much a model learns.

## Independence

|Canonical fingerprint|Distinct keys in the original evaluation|Distinct training keys|Distinct calibration keys|Training ∩ calibration|Training ∩ evaluation|Calibration ∩ evaluation|
|---|---:|---:|---:|---:|---:|---:|
|Balance constraints|192|8192|1024|0|0|0|
|Material requirements of regular first actions|84|4096|512|0|0|0|
|Material requirements of subsequent actions|188|4096|512|0|0|0|
|Feasible cost spectra|166|8192|1024|0|0|0|

Each pair has exactly one menu structure and one material structure for subsequent actions. Its two questions differ in both their balance constraints and their feasible cost spectra. No byte digest of a user input appears in both training and calibration. The check against the original evaluation used only the rules that generate the underlying physical events and read no responses to the original questions.

The default run attempted 15051 candidate pairs. Of these, 8727 failed to produce the required strict contrast, 3 failed the coarse equivalence check, and 1713 were rejected as duplicates. The generator accepted 4608 pairs. Against the original evaluation, the menu fingerprint matched 270 times and the cost spectrum fingerprint matched 200 times. Against previously accepted curriculum pairs, the corresponding counts were 1084 and 284. One candidate can match several fingerprints, so adding the match counts does not give the number of rejected pairs.

Verification of the maximum prefixes covered 8192 training pairs and 1024 calibration pairs, totaling 18432 questions. All pairwise intersections among the three sets remained empty for all four fingerprint types. These checks cover only the defined equivalence classes. Duplicate exclusion neither establishes statistical independence nor eliminates biases toward particular question types.

## Reproduction record

The default training and calibration streams were hashed line by line through the actual command-line pipeline. The digests of the exported bytes matched those in the independent audit record exactly. The full datasets need not be stored in the repository. The frozen interpreter was CPython 3.14.3. The audit process had a peak working set of approximately 32 MiB for the default prefixes and 42 MiB for the maximum prefixes. Memory use and runtime vary by system and interpreter.

|Data|SHA-256|
|---|---|
|Default training stream|`ebcfeb53472deaf1d60966627794cbd2ebaa0407fb50b486718fbfab3374ef38`|
|Default calibration stream|`9c4e1739fabf918027e0155192e57dca3d62dd4f0c20537c91f6d15a9f4e6a46`|

The 20 tests in `test_teach.py` cover ledger boundaries, rejection of ties, fabricated optimal solutions, paired counterexamples, 144 permutations of materials and first actions, injected collisions for all four fingerprint types, miniature samples, missing calibration responses, and rejection of records from mixed splits. `reference.py` separately checks the original exclusion table against the approved versions of the adjacent generator sources. Routine generation and unit tests require no original evaluation package.
