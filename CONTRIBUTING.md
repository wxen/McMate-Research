# Contributing to McMate Research

Use English for repository maintenance, code comments, issues, pull requests, commit messages and release notes. Keep the English guide at `README.md`. Use `README.zh-CN.md` for Simplified Chinese and link it near the top of the English guide. Keep a single canonical English entry point when adding translations.

## Preserve the experiment

1. Give the dataset, revision, Python version and command needed to reproduce the behavior. Share the smallest synthetic example that demonstrates it.
2. Treat a change to a prompt, label, action order, randomization procedure, solver, stopping rule or unit of analysis as a possible change to the benchmark. Describe the effect and version the changed protocol.
3. Preserve the original language and bytes of registered inputs, preregistrations and generated evidence. Label any translation of a fixed analysis plan as a reading aid. Keep releases and old tags reproducible.
4. Report the independent sample count separately from rows, views, replays and model calls. Document exclusions, incomplete responses and calibration or training exposure.
5. Keep private game traces, account data, credentials, redistribution-restricted outputs and product source files out of submissions. Check the [license](LICENSE) before sharing material.

## Check a change

Run the [root checks](README.md#reproduce-a-result) and the checks for each affected suite. Inspect the actual changes in the index. Document-only changes should leave the task inputs, reference answers and executable results unchanged.

The F3 and F4 build manifests include their respective English READMEs. If either guide changes, rebuild that suite in an empty directory and compare every output. Preserve the original registered documents. Regenerate the repository's `SHA256SUMS` from the reviewed files, with LF line endings and paths sorted in ascending order. Exclude the checksum file itself.

Run `python -I -B -X utf8 verify.py` from the repository root and check that every tracked release file appears in the manifest, apart from the manifest itself. A checksum verifies bytes against a known value. Use a trusted reference for the expected revision and digest.
