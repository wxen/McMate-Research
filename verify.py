"""Check the manifest. Obtain its digest separately from a trusted tag or release record."""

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
            raise ValueError("Invalid manifest entry")
        expected, name = match.groups()
        path = root / name
        if (
            name in verified or name == "SHA256SUMS" or path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or path.relative_to(root).as_posix() != name or not path.is_file()
        ):
            raise ValueError(f"Invalid path {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {name}")
        verified.add(name)
    if not {"LICENSE", "README.md", "DATA_CARD.md", "verify.py"} <= verified:
        raise ValueError("Core files missing from manifest")
    return verified


if __name__ == "__main__":
    print(f"Verified SHA-256 for {len(verify(Path(__file__).parent))} files")
