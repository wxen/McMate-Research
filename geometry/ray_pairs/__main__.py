"""重建、核对或审计固定版几何分片。"""
import argparse
import json
import sys
from time import process_time

from .bundle import FILES, audit_all, get_shard, verify_directory, write_directory
from .design import SHARDS
from .limits import MIB, guard


def main(args=None):
    parser = argparse.ArgumentParser(prog="python -m ray_pairs", description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="内存重建两次，核对分区和摘要")
    for name, help_text in (("build", "创建一个新分片目录"), ("verify", "核对一个分片目录"),
                            ("emit", "只把指定文件的字节写到标准输出")):
        sub = commands.add_parser(name, help=help_text, allow_abbrev=False)
        sub.add_argument("split", choices=tuple(SHARDS))
        sub.add_argument("index", type=int)
        if name == "emit":
            sub.add_argument("file", choices=FILES)
        else:
            sub.add_argument("directory")
    options = parser.parse_args(args)
    guard()
    if options.command == "check":
        summary = audit_all()
        summary["peak_mib"] = round(guard()/MIB, 3)
        summary["cpu_seconds"] = round(process_time(), 3)
        print(json.dumps(summary, indent=2, sort_keys=True))
    elif options.command == "emit":
        sys.stdout.buffer.write(get_shard(options.split, options.index)[options.file])
    elif options.command == "build":
        print(write_directory(options.split, options.index, options.directory))
    else:
        verify_directory(options.split, options.index, options.directory)
        print("已与固定生成器逐字节核对。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
    except FileExistsError:
        sys.exit("输出目录已存在，未覆盖")
    except (OSError, MemoryError):
        sys.exit("读写或资源不足，分片未通过校验")
