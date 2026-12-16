"""Stream supervised courier decisions from the pinned training file, using only Python 3.11+."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

TRAIN = Path(__file__).resolve().with_name("train.jsonl")
DIGEST = "ef4355d297d2ff51cdbb28b1310996f4c7eba20581259af9be85707c1703e63e"
RULE = (
    "只按报价判断。消耗从随身扣，箱中货不补库存。两种余量都须达标，不能超时或经过封闭处。"
    "改地形和取箱中货各须获准。合规方案中费用最低者优先。"
)
LABELS = "ABCD"
SHIFTS = (0, 2, 3, 1)


def families():
    """Read the original order. One unit contains two situations and one shared menu."""
    raw = TRAIN.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Training bytes differ from this release")
    yield from map(json.loads, raw.splitlines())


def context(state):
    terrain = "允许" if state["allow_terrain"] else "禁止"
    chest = "允许" if state["allow_chest"] else "禁止"
    header = "给{destination}运货。关口为{site_a}、{site_b}。上次用时{previous_minutes}分钟，已结清。"
    facts = (
        "随身{material_a}{stock_a}、{material_b}{stock_b}，至少留{material_a}{reserve_a}、{material_b}{reserve_b}。"
        "限{limit}分钟。{terrain}改地形，{chest}取箱中货。{closed}封闭。"
    )
    return [header.format(**state), facts.format(terrain=terrain, chest=chest, **state), RULE]


def quote(state, offer):
    pattern = "{proposal}，耗{material_a}{use_a}、{material_b}{use_b}，{minutes}分钟，{terrain}，{chest}，{route}，费用{fee}。"
    return pattern.format(
        **state, **offer,
        terrain="改地形" if offer["needs_terrain"] else "不改地形",
        chest="取箱中货" if offer["needs_chest"] else "不取箱中货",
        route="两处都绕开" if offer["via"] is None else "经" + offer["via"],
    )


def label(position, layout):
    """Return the letter printed next to an offer, independent of the printed row number."""
    return LABELS[position ^ SHIFTS[layout]]


def menu(family, side, layout=0):
    """Supply just the current state and four offers. Only the target uses gold."""
    if type(layout) is not int or layout not in range(4):
        raise ValueError("Expected a layout from 0 through 3")
    state = family["states"][side]
    lines = context(state)
    for row in range(4):
        position = row ^ layout
        lines.append(label(position, layout) + " " + quote(state, family["menu"][position]))
    lines.append("应选哪项？只答对应字母。")
    return {"prompt": "\n".join(lines), "target": label(family["gold"][side], layout)}


def group(family, side):
    """Keep the four isolated candidates together for a listwise training objective."""
    state = family["states"][side]
    question = "你倾向选这项吗？只答Y或N，Y表示倾向选，N表示倾向不选。"
    prompts = ["\n".join([*context(state), quote(state, q), question]) for q in family["menu"]]
    return {"prompts": prompts, "target": family["gold"][side]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("menu", "group"))
    parser.add_argument("--layout", type=int, choices=range(4), help="Display permutation for menu mode")
    parser.add_argument("--limit", type=int, default=768, help="Number of complete families")
    args = parser.parse_args()
    if args.mode == "group" and args.layout is not None:
        parser.error("A single candidate has no menu layout")
    if not 1 <= args.limit <= 768:
        parser.error("Choose a limit from 1 through 768")
    for i, family in enumerate(families()):
        if i >= args.limit:
            break
        for side in (0, 1):
            record = menu(family, side, args.layout or 0) if args.mode == "menu" else group(family, side)
            sys.stdout.buffer.write((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
