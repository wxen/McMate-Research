"""教学行和校准行的离线流式接口。仅 Python 标准库。"""
import argparse
from collections import Counter
from contextlib import nullcontext
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import DEFAULT, examples
from feedback import explain
from ledger import ABC
from sheets import training, calibration, compact, parse


def iter_train(pairs=DEFAULT['train']):
    for ex in examples('train', pairs):
        yield training(ex)


def iter_calibration(pairs=DEFAULT['calibration']):
    for ex in examples('calibration', pairs):
        yield calibration(ex)


def encoded(row):
    return (compact(row) + '\n').encode('utf-8')


def feedback_at(split, row, choice, pairs=None):
    """行号从 1 起算。同一行须使用与生成时相同的分组数。"""
    if type(row) is not int or row <= 0:
        raise ValueError('行号须为正整数')
    for j, ex in enumerate(examples(split, pairs), 1):
        if j == row:
            return explain(ex, choice)
    raise ValueError('行号超过本次集合大小')


def evaluate(records, pairs=DEFAULT['calibration']):
    """仅校准盲码和规范化索引。缺失与格式错误分别计错，拒绝其他来源。"""
    if type(pairs) is not int or pairs <= 0:
        raise ValueError('校准组数须为正整数')
    gold = {ex.uid: (ABC[ex.target], ex.group, ex.side) for ex in examples('calibration', pairs)}
    seen = set()
    hits = Counter()
    group_hits = Counter()
    invalid = 0
    for row in records:
        if not isinstance(row, dict) or set(row) != {'id', 'choice'}:
            raise ValueError('只允许 id 和 choice')
        uid, value = row['id'], row['choice']
        if not isinstance(uid, str) or uid not in gold or uid in seen:
            raise ValueError('未知、异集或重复的校准标识')
        if value not in ('A', 'B', 'C', 'D', None):
            raise ValueError('仅接受四个大写字母之一或 null')
        seen.add(uid)
        expected, group, side = gold[uid]
        invalid += value is None
        if value == expected:
            hits[side] += 1
            group_hits[group] += 1
    both = sum(v == 2 for v in group_hits.values())
    return dict(pairs=pairs, total=2 * pairs, submitted=len(seen), invalid=invalid,
                missing=2 * pairs - len(seen), correct=sum(hits.values()),
                share_correct=sum(hits.values()) / (2 * pairs),
                both_correct=both, share_both=both / pairs, low_correct=hits[0], high_correct=hits[1])


def cli():
    parser = argparse.ArgumentParser(description='有限资源课程，离线生成新教学数据')
    commands = parser.add_subparsers(dest='mode', required=True)
    for mode in ('train', 'calibration'):
        writer = commands.add_parser(mode, help='逐行生成 ' + mode)
        writer.add_argument('--pairs', type=int, default=DEFAULT[mode])
        writer.add_argument('--out', type=Path, help='可选的新文件，缺省写标准输出')
    feedback = commands.add_parser('explain', help='查询本教学集某行某个选项的证据')
    feedback.add_argument('--split', choices=tuple(DEFAULT), default='train')
    feedback.add_argument('--pairs', type=int)
    feedback.add_argument('--row', type=int, required=True)
    feedback.add_argument('--choice', choices=tuple(ABC), required=True)
    score = commands.add_parser('score', help='从标准输入读本次校准集的规范化索引')
    score.add_argument('--pairs', type=int, default=DEFAULT['calibration'])
    args = parser.parse_args()
    if args.mode in DEFAULT:
        if args.pairs <= 0:
            parser.error('请至少生成一组')
        rows = (iter_train if args.mode == 'train' else iter_calibration)(args.pairs)
        # 在创建输出文件之前验证参数和隔离表。
        first = encoded(next(rows))
        with (args.out.open('xb') if args.out else nullcontext(sys.stdout.buffer)) as fp:
            fp.write(first)
            for row in rows:
                fp.write(encoded(row))
    elif args.mode == 'explain':
        sys.stdout.buffer.write(encoded(feedback_at(args.split, args.row, args.choice, args.pairs)))
    else:
        records = (json.loads(b) for b in sys.stdin.buffer if b.strip())
        sys.stdout.buffer.write(encoded(evaluate(records, args.pairs)))


if __name__ == '__main__':
    cli()
