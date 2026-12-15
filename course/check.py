"""按课程原始生成顺序核对每一行。只读取本仓库的公开文件。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'f3_train'))
from teach import encoded, iter_calibration, iter_train


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def check():
    data = json.loads((ROOT / 'course/manifest.json').read_bytes())
    source = json.loads((ROOT / 'f3_train/verification.json').read_bytes())
    require(data['version'] == source['version'] == 'keep-or-use-v1', '版本不符')
    require(set(data['splits']) == {'train', 'calibration'}, '分组不符')
    targets = Counter()
    for split, count, make in [('train', 8192, iter_train), ('calibration', 1024, iter_calibration)]:
        ledger = data['splits'][split]
        stream = iter(make())
        digest = sha256()
        size = 0
        seen = set()
        require(ledger['rows'] == count == len(ledger['parts']) * 1024, '行数不符')
        for i, one in enumerate(ledger['parts'], 1):
            name = f'course/{split}/part-{i:02d}.jsonl'
            path = ROOT / name
            require(name == one['file'] and not path.is_symlink()
                    and path.resolve().is_relative_to(ROOT), '分片路径不符')
            b = path.read_bytes()
            require(sha256(b).hexdigest() == one['sha256'], '分片散列不符')
            lines = b.splitlines(keepends=True)
            require(len(lines) == one['rows'] == 1024, '不完整的分片')
            digest.update(b)
            size += len(b)
            for raw in lines:
                expected = next(stream, None)
                require(expected is not None and encoded(expected) == raw, '生成内容或次序有变')
                if split == 'train':
                    u, a = expected['messages']
                    require(u['role'] == 'user' and a['role'] == 'assistant', '角色顺序异常')
                    m = re.fullmatch(r'\{"choice":"([ABCD])"\}', a['content'])
                    require(m, '训练标签异常')
                    targets[m[1]] += 1
                    user = u['content']
                else:
                    require(set(expected) == {'id', 'user'}, '校准字段异常')
                    user = expected['user']
                require(user not in seen, '出现重复输入')
                seen.add(user)
        require(next(stream, None) is None and size == ledger['bytes'], '集合长度不符')
        require(digest.hexdigest() == ledger['sha256'] == source['sets'][split]['sha256'], '整体校验失败')
        print(split, count, size, digest.hexdigest())
    print('labels', dict(sorted(targets.items())))


if __name__ == '__main__':
    check()
