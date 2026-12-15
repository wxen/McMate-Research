"""离线核对六份几何分片与派生对照。可选跑完所有回归及三种线性模型。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
SOURCE = "2f909d317887562a03623ef1a61ef281d75236bcc424491c4f93307432e90bbc"


def verify():
    sys.path.insert(0, str(ROOT))
    from ray_pairs.bundle import verify_directory
    from ray_pairs import audit_all
    parts = []
    expected = set()
    for split, size in (("train", 4), ("holdout", 2)):
        for idx in range(size):
            path = ROOT / "data" / f"{split}-{idx:02}"
            expected.add(path)
            verify_directory(split, idx, path)
            parts.append(sha256((path / "manifest.json").read_bytes()).hexdigest())
    if set((ROOT / "data").iterdir()) != expected:
        raise ValueError("分片目录不同")
    fingerprint = sha256("".join(parts).encode()).hexdigest()
    if fingerprint != SOURCE:
        raise ValueError("六份清单的总摘要不同")
    audit_all()
    print(f"六份分片的内容与跨区约束已核对。{fingerprint}", flush=True)


def run():
    verify()
    if not sys.argv[1:]:
        return
    if sys.argv[1:] != ["--full"]:
        raise SystemExit("可选参数 --full")
    for isolated, entry in [
        (False, "-m unittest discover -s tests"),
        (False, "-m unittest ray_equiv.test_acceptance"),
        (False, "-m ray_equiv.example"),
        (True, "center/audit.py"),
        (True, "center/test_counter.py"),
        (True, "linear/test_reproduce.py"),
        (True, "linear/reproduce.py"),
    ]:
        print("运行", entry, flush=True)
        subprocess.run([sys.executable, "-I" if isolated else "-E", "-B", "-S", "-X", "utf8",
                        *entry.split()], cwd=ROOT, check=True)


if __name__ == "__main__":
    run()
