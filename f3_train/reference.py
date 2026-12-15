"""可选的原题隔离验证。仅从两份固定版本的生成源码在内存中构造无标签排除集合。"""
import hashlib
import json
from pathlib import Path
import sys
import types

ROOT = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
from invariants import KEYS, all_keys, digest
from ledger import Task, Op, solve, validate

SOURCES = {
    'engine.py': '19f429adae7b523f9bd3d4b402fcb59102ab71407539519e05ffede80939e6e8',
    'generate.py': '350cf16926cc92f49aa034360aa509864490a036b4e02160ae496c15c1fde41c',
}
FILE = ROOT / 'exclusions.json'
PIN = 'cb8a3766884ac87a7794343b6ad4f5a4c06b51def9a1c265bacb1587f730f36f'


def original_cases():
    """不走目录扫描和普通模块搜索，仅执行审定的两段 Python。"""
    src = {}
    for file, correct in SOURCES.items():
        text = (ROOT.parent / 'f3' / file).read_text(encoding='utf-8')
        if hashlib.sha256(text.encode()).hexdigest() != correct:
            raise ValueError('原题生成源码版本不匹配')
        src[file] = text
    engine = types.ModuleType('engine')
    gen = types.ModuleType('_fixed_ref')
    previous = sys.modules.get('engine')
    try:
        sys.modules['engine'] = engine
        exec(compile(src['engine.py'], 'engine.py', 'exec'), engine.__dict__)
        exec(compile(src['generate.py'], 'generate.py', 'exec'), gen.__dict__)
        return gen.generate()
    finally:
        if previous is None:
            del sys.modules['engine']
        else:
            sys.modules['engine'] = previous


def translate(raw):
    def op(row):
        return Op(tuple(row[:3]), *row[3:])
    choices = tuple(Op(tuple(q[:3]), q[3], q[4], i == 3, raw['can'][i],
                       i in raw['user'] and (not raw['locked'] or i == 0))
                    for i, q in enumerate(raw['now']))
    t = Task(raw['old'], raw['delta'], raw['hold'], raw['paid'], raw['early'], raw['due'],
             raw['late'], raw['floor'], raw['cash'], raw['branches'], choices,
             tuple(map(op, raw['supply'])), tuple(map(op, raw['close'])))
    validate(t)
    return t


def rebuild():
    sets = {k: set() for k in KEYS}
    n = 0
    for _, _, _, raw in original_cases():
        t = translate(raw)
        for name, value in all_keys(t, solve(t)).items():
            sets[name].add(value)
        n += 1
    if n != 192:
        raise ArithmeticError('参照题量不符')
    return {k: sorted(v) for k, v in sets.items()}


def load():
    raw = json.loads(FILE.read_bytes())
    if set(raw) != set(KEYS) or digest(raw) != PIN:
        raise ValueError('排除表缺失或摘要变化，拒绝生成数据')
    return {k: set(raw[k]) for k in KEYS}


def verify():
    expected = load()
    check = rebuild()
    if not all(set(check[k]) == expected[k] for k in KEYS):
        raise ValueError('重建指纹不一致')
    return {'reference_events': 192, 'sets_verified': len(KEYS), 'digest': digest(check)}


if __name__ == '__main__':
    print(json.dumps(verify(), sort_keys=True))
