# McMate Research

This repository contains a reproducible benchmark for game agents. The first release asks how an agent can reach a destination while retaining enough resources for several objectives. A legal action can make every remaining solution impossible.

[中文](README.md) · [Data card](DATA_CARD.md) · [License](LICENSE) · [GitHub](https://github.com/wxen/McMate-Research) · [Gitee](https://gitee.com/fruit-whisperer/mcmate-research)

## Closed resource flows

The six families cover ascent, crafting, fuel allocation, caching, conversion and water collection. There are 24 independent puzzle definitions, each presented under two conditions. The Chinese prompts share the rules, state and available actions. Condition B also shows the immediate item deficits after each option. It does not account for travel or future costs.

The complete graph has 3,014 case-specific states and 6,064 action edges. Of these states, 103 already meet the goal, 1,569 can reach it and 1,342 cannot. These are synthetic puzzles with simplified rules. Scores do not estimate in-game completion rates.

Run with Python 3.10 or later, using only the standard library.

```sh
python -I -B -X utf8 verify.py
python -I -B -X utf8 -m unittest discover -s flow -v
python -I -B -X utf8 flow/flow.py step shaft0 A
python -I -B -X utf8 flow/flow.py step shaft0 A A
```

Pass the case identifier, condition and the cumulative sequence of chosen letters. Expose only the returned system message and question to the agent. Use the `labels` subcommand for offline verification. Any training exposure to these cases or labels should be disclosed. Use unseen rule families for subsequent evaluation.

## License

The [noncommercial research license](LICENSE) allows noncommercial training, closed-source integration and free redistribution subject to its terms. No publication of modifications, source code or trained weights is required. Commercial activity, including paid services, needs separate written authorization. Contact the maintainer through [GitHub](https://github.com/wxen/McMate-Research/issues) or [Gitee](https://gitee.com/fruit-whisperer/mcmate-research/issues) without posting confidential information.

The commercial application, game mod, their source code and game assets are outside this release.
