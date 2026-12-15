"""F3 离线接口。导入不加载题、标签或外部服务。"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
_locator = ROOT / "result_dir.txt"
BUNDLE = Path(_locator.read_text("utf-8").strip()) if _locator.is_file() else ROOT
EDITIONS = ("public/main.jsonl", "public/surface1.jsonl", "public/surface2.jsonl")
ID = re.compile(r"[0-9a-f]{24}")
FORM = re.compile(r'[ \r\n\t]*\{[ \r\n\t]*"choice"[ \r\n\t]*:[ \r\n\t]*"([ABCD])"[ \r\n\t]*\}[ \r\n\t]*')


def parse(raw):
    """仅接受单个 ASCII 字母、单键对象、JSON 结构空白。"""
    if not isinstance(raw, str):
        return None
    m = FORM.fullmatch(raw)
    return m[1] if m else None


def _read(name):
    manifest = json.loads((BUNDLE / "manifest.json").read_bytes())
    b = (BUNDLE / name).read_bytes()
    if sha256(b).hexdigest() != manifest["files"][name]["sha256"]:
        raise ValueError("F3 文件校验不一致")
    return b.splitlines()


def iter_requests(edition=0):
    """每版 576 个独立请求。只把 user 发给被测端。"""
    if type(edition) is not int or edition not in (0, 1, 2):
        raise ValueError("edition 只接受整数 0、1、2")
    seen = set()
    lines = _read(EDITIONS[edition])
    if len(lines) != 576:
        raise ValueError("题数错误")
    for b in lines:
        q = json.loads(b)
        if (set(q) != {"id", "user"} or not ID.fullmatch(q["id"]) or q["id"] in seen
                or not 0 < len(q["user"].encode("utf-8")) <= 3500):
            raise ValueError("题面格式错误")
        seen.add(q["id"])
        yield q


@lru_cache(maxsize=1)
def _answers():
    records = [json.loads(line) for line in _read("audit/keys.jsonl")]
    answers = {r["id"]: r["gold"] for r in records}
    if len(answers) != len(records) or len(answers) != 1728:
        raise ValueError("标签数错误")
    return answers


def grade(uid, raw):
    """未知盲码抛 KeyError。格式不合规计错，不返回真值、处理臂或输入原文。"""
    if not isinstance(uid, str) or not ID.fullmatch(uid) or uid not in _answers():
        raise KeyError("未知 F3 盲码")
    choice = parse(raw)
    return {"id": uid, "valid": choice is not None, "choice": choice,
            "correct": choice == _answers()[uid]}
