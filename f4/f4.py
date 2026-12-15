"""F4 离线接口。只提供题面、格式检测与本地计分，不做请求。"""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POINTER = ROOT / 'result_dir.txt'
BUNDLE = Path(POINTER.read_text('utf-8').strip()) if POINTER.is_file() else ROOT
EDITIONS = ('public/main.jsonl', 'public/surface1.jsonl', 'public/surface2.jsonl')
ID = re.compile(r'[0-9a-f]{24}')
FORM = re.compile(r'[ \r\n\t]*\{[ \r\n\t]*"choice"[ \r\n\t]*:[ \r\n\t]*"([ABCD])"[ \r\n\t]*\}[ \r\n\t]*')


def parse(raw):
    match = FORM.fullmatch(raw) if isinstance(raw, str) else None
    return match[1] if match else None


def _read(name):
    manifest = json.loads((BUNDLE / 'manifest.json').read_bytes())
    digest = manifest['files'][name]
    data = (BUNDLE / name).read_bytes()
    if len(data) != digest['bytes'] or hashlib.sha256(data).hexdigest() != digest['sha256']:
        raise ValueError('离线文件未通过校验')
    return data.splitlines()


def iter_requests(edition=0):
    """0 主版，1 和 2 留作复测。仅 user 可作单题输入。"""
    if type(edition) is not int or edition not in (0, 1, 2):
        raise ValueError('版次须为整数0、1或2')
    lines = _read(EDITIONS[edition])
    if len(lines) != 576:
        raise ValueError('题量不符')
    seen = set()
    for b in lines:
        q = json.loads(b)
        if (set(q) != {'id', 'user'} or not ID.fullmatch(q['id']) or q['id'] in seen
                or not 0 < len(q['user'].encode('utf-8')) < 3300):
            raise ValueError('题面不合规')
        seen.add(q['id'])
        yield q


@lru_cache(maxsize=1)
def _answers():
    key = {}
    for b in _read('audit/keys.jsonl'):
        row = json.loads(b)
        if row['id'] in key or row['gold'] not in tuple('ABCD'):
            raise ValueError('键表有误')
        key[row['id']] = row['gold']
    if len(key) != 1728:
        raise ValueError('键表长度错误')
    return key


def grade(uid, raw):
    if not isinstance(uid, str) or not ID.fullmatch(uid) or uid not in _answers():
        raise KeyError('未知 F4 盲码')
    choice = parse(raw)
    return dict(id=uid, valid=choice is not None, choice=choice, correct=choice == _answers()[uid])
