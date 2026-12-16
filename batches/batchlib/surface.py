"""Four counterbalanced presentations of one isolated inventory decision."""
from hashlib import sha256
from itertools import permutations

from .design import Draw
from .rules import FORMS, Order, number

MATERIALS = "甲乙丙丁戊"
LETTERS = "ABCD"
SHIFTS = (0, 2, 3, 1)
ACTIONS = ("够用，直接制作", "只缺1件，补一件料", "至少缺2件，批量补", "类别随库存变化，先清点")
MAPS = tuple(permutations(range(4)))


def menus(seed, size):
    """Draw base-menu permutations in full shuffled blocks independently of stock."""
    if type(seed) is not bytes or len(seed) != 32:
        raise ValueError("invalid display seed")
    number(size, 1, 4096)
    draw = Draw(sha256(b"BatchMenus/1/" + seed).digest())
    blocks = [row for _ in range((size + 23) // 24) for row in draw.shuffle(MAPS)]
    return tuple(blocks[:size])


def validate_menu(menu):
    if (type(menu) is not tuple or len(menu) != 4 or any(type(i) is not int for i in menu)
            or menu not in MAPS):
        raise ValueError("expected a menu permutation")


def decode(menu, view, letter):
    """Recover the semantic decision from the displayed letter in one view."""
    validate_menu(menu)
    number(view, 0, 3)
    if type(letter) is not str or len(letter) != 1 or letter not in LETTERS:
        raise ValueError("invalid choice")
    return menu[LETTERS.index(letter) ^ SHIFTS[view]]


def context(card, form):
    """N gives raw counts, B usable intervals and demand, T also a demand-free table."""
    if type(card) is not Order or type(form) is not str or form not in FORMS:
        raise ValueError("invalid context")
    rows = ["要完成订单。每批按方括号分格，每格任选其中一种材料用1件，不可重复用同一件。每批的同一格可换用其他允许的材料，新补的材料全部可用，无须再扣预留。",
            "配方" + "".join("[" + "".join(MATERIALS[i] for i in row) + "]" for row in card.slots)]
    if form == "N":
        rows.append(f"目标成品{card.target}，已有{card.held}，每批产{card.output}，不足一批也做整批。")
        stock = " ".join(f"{MATERIALS[i]}{lo}~{hi}留{r}"
                         for i, (lo, hi, r) in enumerate(zip(card.lower, card.upper, card.reserved)))
        rows.extend(("库存 " + stock, "各库存独立取区间内整数，扣除预留后最低为0。"))
    else:
        rows.append(f"需做{card.batches}批。各可用量独立取区间内整数。")
        lo, hi, _ = card.stock_key()
        rows.append("可用 " + " ".join(f"{MATERIALS[i]}{a}~{b}"
                                     for i, (a, b) in enumerate(zip(lo, hi))))
        if form == "T":
            values = " ".join(f"{q}批{a}~{b}" for q, (a, b) in enumerate(card.curve(), 1))
            rows.append("各批数的最少补料范围 " + values)
    rows.append("按最少需补的可用材料总件数选择，所有可能库存都要成立。")
    return "\n".join(rows)


def views(card, form, menu):
    """Vary row and letter for each action while holding the prompt fixed."""
    validate_menu(menu)
    body = context(card, form)
    displays = []
    for v, shift in enumerate(SHIFTS):
        rows = [LETTERS[row ^ v ^ shift] + " " + ACTIONS[menu[row ^ v]] for row in range(4)]
        displays.append("\n".join((body, *rows, "只选一个字母。")))
    return tuple(displays)
