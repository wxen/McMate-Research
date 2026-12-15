"""标准库可重构包。无写入参数时只做内存演算。"""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
import audit
import f4
import report
from scenes import SEED

FILES = ('README.md', 'PREREG.md', 'DESIGN.md', 'audit.py', 'build.py', 'cards.py',
         'f4.py', 'horizon.py', 'independent.py', 'report.py', 'route.py', 'scenes.py',
         'score.py', 'test_f4.py')
ARCHIVE = 'f4-offline.zip'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build():
    generated, stats = audit.material()
    generated['REPORT.md'] = report.render(stats)
    for file in FILES:
        generated[file] = (ROOT / file).read_text('utf-8').encode('utf-8')
    manifest = dict(protocol='F4.1', seed=SEED, events=192, editions=3, arms=3, requests=1728,
                    primary='edition0 C-B paired correctness',
                    files={k: dict(bytes=len(v), sha256=sha(v)) for k, v in generated.items()})
    generated['manifest.json'] = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode()
    return generated


def package(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(files):
            entry = zipfile.ZipInfo('f4/' + name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, files[name])
    return buf.getvalue()


def outer(files):
    z = package(files)
    result = dict(files)
    result[ARCHIVE] = z
    result['SHA256SUMS.txt'] = ''.join(f'{sha(result[k])}  {k}\n' for k in sorted(result)).encode('utf-8')
    return result


def publish(items):
    target = f4.BUNDLE
    target.mkdir(parents=True, exist_ok=True)
    # 先核对已有文件，已存在且不同则停止。任何文件都不会原位覆盖。
    pending = []
    for name, data in items.items():
        fn = target / name
        if not fn.resolve().is_relative_to(target.resolve()):
            raise ValueError('路径越界')
        if fn.exists():
            if fn.read_bytes() != data:
                raise FileExistsError('目标已有不同文件 ' + name)
        else:
            pending.append((fn, data))
    for fn, data in pending:
        fn.parent.mkdir(parents=True, exist_ok=True)
        with fn.open('xb') as h:
            h.write(data)


def verify(items):
    for k, v in items.items():
        path = f4.BUNDLE / k
        if not path.is_file() or path.read_bytes() != v:
            raise ValueError('复算不一致 ' + k)
    if ARCHIVE in items:
        stream = io.BytesIO(items[ARCHIVE])
        with zipfile.ZipFile(stream) as z:
            if z.testzip() or set(z.namelist()) != {'f4/' + f for f in items if f not in (ARCHIVE, 'SHA256SUMS.txt')}:
                raise ValueError('压缩包目录或 CRC 错误')
            for member in z.namelist():
                if z.read(member) != items[member[3:]]:
                    raise ValueError('压缩包内容不符')


def main():
    cli = argparse.ArgumentParser(description='F4 离线重建和散列校验')
    cases = cli.add_mutually_exclusive_group()
    cases.add_argument('--write', action='store_true', help='仅创建缺少的产物，拒绝覆盖不同文件')
    cases.add_argument('--verify', action='store_true', help='重算并逐字节对照')
    args = cli.parse_args()
    contents = build()
    release = outer(contents)
    if args.write:
        publish(release)
        verify(release)
    if args.verify:
        full = (f4.BUNDLE / ARCHIVE).is_file() or (f4.BUNDLE / 'SHA256SUMS.txt').is_file()
        verify(release if full else contents)
    print(json.dumps(dict(status='verified' if args.verify or args.write else 'computed',
                          events=192, public=1728, archive_bytes=len(release[ARCHIVE]),
                          zip_sha256=sha(release[ARCHIVE]), manifest_sha256=sha(contents['manifest.json']),
                          prereg_sha256=sha(contents['PREREG.md'])), ensure_ascii=False))


if __name__ == '__main__':
    main()
