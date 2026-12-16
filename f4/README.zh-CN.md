# F4 双层投递图

[English](README.md)

这是一个原创中文小图实验。它考察在有回返、失效站、跨层通道和未结算动作时，给出一行可独立复核的最新状态，能否让下一步选择更好。它只有图、回执、整数时间和四个按钮。全部场景由规则生成，无外部数据、联网逻辑、账户依赖或模型输出。

主版有 192 个事件，每个事件 A、B、C 三种呈现，共 576 题。另有两套等价复测，各 576 题。留作审计的单笔反事实不发给被测端。全部版本的统计单位始终是 192 个原事件。

- `DESIGN.md` 说明因果问题、抽样、反例和求解证明。
- `PREREG.md` 固定主对比、边界和推断口径。
- `REPORT.md` 仅汇总离线求解与程序消融。
- `public/main.jsonl`、`public/surface1.jsonl`、`public/surface2.jsonl` 每行只有 `id` 和 `user`。
- `audit/keys.jsonl`、`audit/events.jsonl`、`audit/checks.json` 含分组或答案，只供本地稽核。
- `manifest.json` 列出源码、文档、题本、键表的字节数和 SHA-256。外层另有 `SHA256SUMS.txt` 和可解压包 `f4-offline.zip`。

## 快速复核

标准库，冻结解释器为 CPython 3.14.3。建议在干净的同版本解释器中运行，文本是 UTF-8、LF 无 BOM。解压后进入 `f4` 目录执行以下命令。第一条只在内存重建并对照，第二条运行自编单测。第三条仅在需要补全缺失产物时使用，不会覆盖不同文件。

```powershell
python -I -B -S -X utf8 build.py --verify
python -I -B -S -X utf8 test_f4.py
python -I -B -S -X utf8 build.py --write
```

只保留源码与三份手写说明也能重建。`build.py` 的 `FILES` 给出清单。单独运行该脚本不加选项只做内存计算并显示摘要。重建无需旧题本或答案。压缩包固定文件名、条目顺序、日期和权限，使用无压缩存储。提取的目录不要求包含外层压缩包与总散列表。受信散列需通过独立渠道保存，包内自校验不能证明来源。

## 接口约定

下列代码只演示内存中的标准库程序基准，完全离线。在本目录下运行，若开启 Python 隔离模式需先把本目录加入模块搜索路径。

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import f4
import score
from independent import program_choice

def program_records(edition=0):
    for request in f4.iter_requests(edition):
        raw = program_choice(request["user"])
        yield f4.grade(request["id"], raw)

stats = score.summarize(program_records())
assert stats["n_events"] == 192 and stats["complete"]
assert stats["by_edition"]["0"]["counts"]["C"]["correct"] == 192
```

|函数|契约|
|---|---|
|`f4.iter_requests(edition=0)`|版次只接受整数 0、1、2。按固定顺序返回 576 个字典，盲码为 24 位小写十六进制。函数只查清单和所选题本。|
|`f4.parse(raw)`|仅接受单键 JSON 对象，例如 `{"choice":"A"}`。允许 JSON 普通空白，值必须是未转义单个大写字母 A 至 D。失败返回 `None`。|
|`f4.grade(uid, raw)`|返回 `id, valid, choice, correct`。未知盲码抛 `KeyError`。不会返回原文、答案键或臂别。|
|`score.summarize(records, editions=(0,))`|接受可迭代的完整评分记录或只有 `id, choice` 的字典。无效格式须先转成 `None`。拒绝重复、伪造和跨版投递。缺失保留分母。|
|`score.compare(left, right, edition=0)`|同版两个被测端的逐题分歧统计。两边都是规范化记录。各臂独立列出同对、单方对、同错、异错、不可用，共 192 个事件。|
|`independent.program_choice(user)`|独立程序基准。只接收题面，忽略干预行，重放旧记录再穷举。该文件只依赖标准库，可单独取出。|

已有规范化 JSONL 时也可将其送入 `python -I -B -S -X utf8 score.py --stdin --editions 0` 的标准输入。代码不自动查找任何答卷。`--editions 0 1 2` 要求三个版本的盲码均使用对应题本，跨版推断按同一原事件配对。不要将原始作答或无关字段写入计分输入。

## 如何隔离作答与评分

1. 固定版本、设置、请求预算和运行顺序，只把该题 `user` 交给被测者。每题独立、无对话历史、无额外说明、无工具。保留字节和换行，不在题面拼接盲码。
2. 单独的管理端保管盲码与键表。不得让被测端看到其他臂、其他版本、题本路径、生成种子、解题程序或评分信息。盲码可重建，作用是隐藏分组，并不提供密码学保密。
3. 一个盲码只接受一次作答。使用主版前先冻结分析，复测保留到预定阶段。程序基准只需一题文本。闭卷模型、允许编程的条件和程序基准应分栏。
4. `by_edition["0"]["contrasts"]["C-B"]["correct"]` 为主对比。`by_change` 细分翻转与稳定。`by_cell` 为 24 个小格。`paired` 报共同有效、得失、异错和额外耗时。完整三版另看 `clustered` 及 `same_underlying_route`，后者的分母见 `complete_route_groups`。

## 工程边界

`scenes.py` 抽样，`route.py` 重放与正向最短路，`cards.py` 负责表面与平衡，`independent.py` 从题面重建并穷举，`horizon.py` 另用绝对时刻校验。`audit.py` 打乱、配对和计算程序对照，`report.py` 绘制静态中文表。`test_f4.py` 使用合成索引与负控，不读取历史作答。发布者可把解压目录独立迁移。包不包含本地开发路径，默认从脚本所在目录读文件。
