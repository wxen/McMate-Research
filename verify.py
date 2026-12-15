"""核对仓库清单。请从可信版本标签或独立记录取得清单本身的摘要。"""

import hashlib
import re
from pathlib import Path


def verify(root):
    root = root.resolve()
    entries = (root / "SHA256SUMS").read_text("utf-8").splitlines()
    verified = set()
    for line in entries:
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_./-]+)", line)
        if not match:
            raise ValueError("清单格式错误")
        expected, name = match.groups()
        path = root / name
        if (
            name in verified or name == "SHA256SUMS" or path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or path.relative_to(root).as_posix() != name or not path.is_file()
        ):
            raise ValueError(f"路径异常 {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"内容变化 {name}")
        verified.add(name)
    if not {"LICENSE", "README.md", "DATA_CARD.md", "verify.py"} <= verified:
        raise ValueError("清单缺少核心文件")
    return verified


if __name__ == "__main__":
    print(f"已验证 {len(verify(Path(__file__).parent))} 个文件的 SHA-256")
