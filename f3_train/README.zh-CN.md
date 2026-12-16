# 有限资源留存教学集

[English](README.md)

这是用于四选一监督训练的小型合成课程。每组两张独立作答的题使用相同项目和菜单。一张可以放心用料，额外留料会付出代价。另一张只变一个条件，有时必须留料，有时提前留料能省掉高价补救，少数情况下只有撤回才能履约。

**训练只用本目录生成的 train 流。** 请把相邻的 `f3/` 留给最终评测。那里的 192 个物理事件、各种外观、提醒、投影、选项换序和其他改写全部排除在教学之外。校准集用于调试与选取设置。不要把校准行、解释、审计文件或评测包拼入训练。也不要对两个目录做递归文本采集。

## 开始使用

仅需 Python 标准库，语法最低 Python 3.10。冻结复核使用 CPython 3.14.3。所有命令均从 `f3_train/` 目录执行。不同平台使用相应的 Python 可执行文件即可，无需安装依赖。常规生成和校验不需要相邻的评测包。

```text
python -I -B -S -X utf8 test_teach.py
python -I -B -S -X utf8 verify.py
python -I -B -S -X utf8 teach.py train --out train.jsonl
python -I -B -S -X utf8 teach.py calibration --out calibration.jsonl
```

`--out` 使用独占新建，已有文件会报错。省略时输出 UTF-8 JSONL 字节流，适合直接交给数据加载器。`--pairs` 按整组取数，一组必出两行。建议以 32 的倍数取组，便于保持课程和选项平衡。小规模试用可从以下命令开始。

```text
python -I -B -S -X utf8 teach.py train --pairs 32 --out demo-train.jsonl
python -I -B -S -X utf8 teach.py calibration --pairs 32 --out demo-calibration.jsonl
python -I -B -S -X utf8 teach.py explain --split train --pairs 32 --row 1 --choice A
```

`explain` 的行号从 1 开始，按生成时的集合和组数定位。它只查本教学集。会给出当前可用量、每个分支的最优后续、作答失误发生在哪一步。对无法完成的选择列出失败分支九种后续的首个失败点与具体缺口。不要把解释喂给被测端。

|集合|默认组数|默认题数|最大组数|最大题数|
|---|---:|---:|---:|---:|
|train|4096|8192|8192|16384|
|calibration|512|1024|1024|2048|

两个规模是嵌套前缀，不能把默认版与最大版相加。导出顺序每 32 组混排一次，最后一个不满块的内部行序可能随取数变化。固定版本、集合、组数即可重建。不同集合的记录数可独立选择。无需在仓库中保存大文件。

## 文件与接口

|入口|用途|
|---|---|
|`teach.iter_train(pairs)`|逐行产出 `messages`。仅含一个用户输入和一个严格 JSON 的监督目标。|
|`teach.iter_calibration(pairs)`|逐行产出 `id`、`user`。无标签、无分组、无干预标志。|
|`teach.parse(raw)`|校验格式并返回大写单字母，无效返回 `None`。|
|`teach.evaluate(records, pairs)`|只收本次校准的 `id`、`choice`。按行和成对全对两种口径评分。|
|`teach.feedback_at(split, row, choice, pairs)`|单条教学反馈。仅接受 `train` 和 `calibration`。|
|`verify.py`|对默认全集回读、反推、核验指纹和字节摘要。加 `--max-size` 检查最大前缀。|
|`reference.py`|可选。若公开仓有相邻 `../f3/`，从两个固定版本的原始生成源码重建排除指纹。|
|`examples/`|各两组微型样本和训练错答证据。它们已包含在默认集合中。|

更多内容见 [教学与校准说明](TRAINING.zh-CN.md)、[独立性与校验方法](INDEPENDENCE.zh-CN.md)、[离线复核表](REPORT.zh-CN.md)。机器可读的复核结果为 `verification.json` 和 `verification-max.json`。`exclusions.json` 只含无序化的摘要集合，缺失或变更时生成器拒绝工作。

本目录仅生成数据、运行确定性程序和本地计分。没有模型、训练框架、服务调用、网络操作、私有代码依赖或预先采集的回答。
