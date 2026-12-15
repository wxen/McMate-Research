"""F3 只用标准库的确定性构建和逐字节复核，不调用外部服务。"""
from pathlib import Path
import io
import sys
import zipfile
if not __debug__:
    raise RuntimeError("不得使用优化模式")
sys.path.insert(0,str(Path(__file__).resolve().parent))

import allocate
import audit
import f3
import generate

SOURCES=("f3.py","generate.py","engine.py","independent.py","surface.py","allocate.py","audit.py",
         "score.py","test_f3.py","build.py","README.md","PREREG.md")


def build():
    events=allocate.cases()
    public,keys,mapping=allocate.compile_cards(events)
    diagnostics,audit_files=audit.diagnostics(events,keys,mapping)
    files={name:(f3.ROOT/name).read_bytes()for name in SOURCES}
    files.update({f3.EDITIONS[v]:b for v,b in public.items()})
    files.update(audit_files)
    files["audit/keys.jsonl"]=allocate.jsonl(keys)
    files["audit/ledgers.jsonl"]=allocate.jsonl(events)
    files["audit/checks.json"]=allocate.data(diagnostics)+b"\n"
    files["audit/counterfactual.jsonl"]=allocate.jsonl(dict(
        group=c["group"],factor=c["family"],case=generate.contrast(c["case"],c["family"]))for c in events)
    manifest=dict(design="F3-v1",seed=generate.SEED,events=192,arms=3,editions=[0,1,2],primary=0,
        primary_contrast="C-A",n_per_edition=576,n_total=1728,unit="event",max_utf8_bytes=3500,
        files={n:dict(bytes=len(b),sha256=allocate.digest(b))for n,b in files.items()})
    files["manifest.json"]=allocate.data(manifest)+b"\n"
    return files


def package(files):
    result=io.BytesIO()
    with zipfile.ZipFile(result,"w",compression=zipfile.ZIP_STORED)as archive:
        for name in sorted(files):
            item=zipfile.ZipInfo("f3/"+name,(2026,12,15,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            archive.writestr(item,files[name])
    return result.getvalue()


def deliver(files,write=False):
    folder=f3.BUNDLE
    assert folder.is_absolute()
    fixed=folder.parent.resolve()/folder.name
    if write:
        folder.mkdir(exist_ok=True)
    assert folder.resolve()==fixed and folder.is_dir()
    path=folder/"F3-offline.zip"
    bundle=package(files)
    # 解包后不要求外层归档也在文件夹内。
    expected={**files}
    if write or path.is_file():
        expected[path.name]=bundle
    for n,b in expected.items():
        target=folder/n
        assert target.resolve()==fixed/n and not Path(n).is_absolute() and ".." not in Path(n).parts
        if target.exists():
            if target.read_bytes()!=b:
                raise FileExistsError(n+" 已有内容与本版本不同，拒绝覆盖")
        elif not write:
            raise FileNotFoundError(n)
    for n,b in expected.items():
        target=folder/n
        if write and not target.exists():
            target.parent.mkdir(exist_ok=True)
            with target.open("xb") as stream:
                stream.write(b)
        if write:
            assert target.read_bytes()==b
    with zipfile.ZipFile(io.BytesIO(bundle))as z:
        assert len(z.namelist())==len(files)
        assert all(z.read("f3/"+n)==b for n,b in files.items())
    print("192 事件，1728 题，576 次三臂配对，全部公开题面双解及后续路径一致")
    print("文件数量",len(files),"归档字节",len(bundle))
    for name in ("PREREG.md","manifest.json",*f3.EDITIONS):
        print(name,allocate.digest(files[name]))
    print("F3-offline.zip",allocate.digest(bundle))


if __name__=="__main__":
    if sys.argv[1:] not in (["--write"],["--verify"]):
        raise SystemExit("可用参数 --write 或 --verify")
    deliver(build(),sys.argv[1]=="--write")
