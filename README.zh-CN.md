# McMate Research

游戏智能体在资源有限、地点受限、操作会消耗已有物品时，怎样选出真正有用的下一步？

本仓库提供可在本地运行的评测程序、输入数据和核验工具。每个数据系列各有证据边界。商业应用、游戏 Mod 和它们的源码不在仓库内。

[English](README.md) · [数据卡](DATA_CARD.zh-CN.md) · [许可全文](LICENSE) · [GitHub](https://github.com/wxen/McMate-Research) · [Gitee](https://gitee.com/fruit-whisperer/mcmate-research)

## v0.8.0　火球应对与落脚点

[火球应对与落脚点](footing/README.zh-CN.md)收录 132 组实测设置。角色下降时，起点脚下的方块是否还在？火球消失和首次掉血是否同刻？按 59 道不同题面和 23 对交换题分别计分。运行 `python -I -B -X utf8 footing/test_tool.py` 可离线验证。

## v0.7.0　会合点选择

[会合点选择](rendezvous/README.zh-CN.md)提供 16 组受控场景中 32 次动作的实测结果，以及 128 条中文诊断题。改变交接地点、颠倒选项顺序，检查同伴能否一直选对动作并算对坐标。可运行 `python -I -B -X utf8 rendezvous/test_tool.py` 离线验证。

## v0.6.0　批量制作与替代材料

[批量制作训练集](batches/README.zh-CN.md)包含 768 组双订单，区分原始输入、预先换算和辅助读表。运行 `python -I -B -S -X utf8 batches/tool.py verify` 核对全部 12,288 个求解结果。另有新题生成、去重、无标签导出、配对计分和规则对照工具。

## v0.5.0　双物资履约与运货统计

[双物资履约训练集](promises/README.zh-CN.md)新增 768 组三情境任务。每组都有两套题面、四种布局，导出共 18,432 条监督记录。训练时保留整组。运行 `python -I -B -S -X utf8 promises/controls.py` 可重算规则对照。[运货配对统计](courier_stats/README.zh-CN.md)另行支持本地复算双情境数据，运行 `python -I -B -S -X utf8 courier_stats demo` 体验合成示例。

## v0.4.0　运货任务

[运货训练集](courier/README.zh-CN.md)新增 768 组、1,536 个情境，覆盖八种条件变化。每组只有一项条件发生变化，合规方案的最优选择随之改变。可按整张菜单或单项报价训练。使用 `python -I -B -S -X utf8 courier/examples.py menu --limit 1` 预览一组。本系列只发布训练数据。

## v0.3.0　几何感知与反事实对照

[几何实验](geometry/README.zh-CN.md)新增 864 对题目。只改动一个对象的几何信息，要求算法对同一对中的两个场景都判断正确。配套的[八视图评估](geometry/ray_equiv/README.zh-CN.md)和[线性读出复现](geometry/linear/README.zh-CN.md)可以检验原样高分是否依赖绝对尺度或遮挡位置。

在仓库根目录运行 `python -I -B -S -X utf8 geometry/check.py --full`。需要 Python 3.11 或更新版本，仅用标准库。测试在本地重建和核验数据。额外的 432 组位置对照只用于错误诊断。

## 四选一的训练与独立评测

训练题给出两种代价。现在把料用完，可能无法完成下一笔承诺。预留太多，也会让这笔任务付出额外成本。每组两行共享菜单，只改变一个条件。可以用这两行检查模型是否根据证据改变选择。

| 系列 | 规模 | 用途 |
|---|---:|---|
| [离线教学语料](course/README.zh-CN.md) | 8,192 条训练题，1,024 条校准题 | 直接读取 JSONL，监督标签由程序穷举得到 |
| [生成与核验程序](f3_train/README.zh-CN.md) | 8 类对照，默认 4,096 个训练组 | 重建训练流，核对每条解和集合间的重合 |
| [F3 库存履约](f3/README.zh-CN.md) | 192 个事件，1,728 个独立输入 | 比较无补充、一般提醒与列出余量三种呈现 |
| [F4 路径判断](f4/README.zh-CN.md) | 192 个事件，1,728 个独立输入 | 研究跨层、折返、旧回执和未结算动作 |

**本节系列的训练只读 `course/train/part-*.jsonl`。** 两组评测各有三种条件和三个版本，九份呈现共享同一底层事件。主比较在各自的预注册中固定，重写题面不能扩大样本量。校准分片与训练分片的格式不同。请从[训练说明](course/README.zh-CN.md)开始。

## 闭合资源流

以井下采集为例，离开井底需要垫高。用刚采来的石料会消耗目标物品，用土又可能需要多次采集。哪条路径能在期限内同时满足库存和地点要求？每一步只给出当前可执行的动作，选择后环境更新，下一步的可用动作和排列也可能变化。

| 内容 | 数量 | 核验方法 |
|---|---:|---|
| 场景与条件 | 6 类、24 题、48 条配对任务 | 同题 A/B 交替先后，规则与初始状态相同 |
| 唯一状态 | 3,014 | 按题目、地点和规范化库存去重 |
| 有向转移 | 6,064 | 独立计算每条规则消耗、产出、清空与移动 |
| 未达标且存在解 | 1,569 | 正向与反向广度优先搜索核对最短距离 |
| 已达标 | 103 | 地点和全部物品要求同时满足 |
| 无法达标 | 1,342 | 穷尽可达子图后仍无满足目标的状态 |

### 快速复现

仅需 Python 3.10 或更新版本。以下命令在仓库根目录执行，不联网，不需要游戏、显卡或 API 凭据。

```sh
python -I -B -X utf8 verify.py
python -I -B -X utf8 -m unittest discover -s flow -v
python -I -B -X utf8 flow/flow.py step shaft0 A
python -I -B -X utf8 flow/flow.py step shaft0 A A
```

前两条分别核对文件和规则。第三条取得首题，第四条是假设首步选了 A 后的下一题。最后一个位置可传入累计字母，例如 `AC`。模型每次只看返回对象中的 `system` 和 `question`，不得把题号、历史正确率、参考标签或两组答题记录拼进输入。

```sh
python -I -B -X utf8 flow/flow.py labels
```

该命令向标准输出逐行写入精确参考答案，用于离线核验。[使用说明](flow/README.zh-CN.md)解释分支终止、费用口径、状态去重、标签和偏差。**这批题属于原创合成评测，不能由它推出真实游戏通关率。** 如果用公开题目或标签训练，请明确报告训练暴露，并使用新规则族另测。

## 使用与分享

非商业实验、开发、微调、闭源集成和免费演示可按[非商业研究许可](LICENSE)进行，无须回传源码、修改、训练结果或权重。免费再分发时随附许可，保留必要声明，简要说明改动。商业用途须另获书面许可。本项目使用自定义非商业条款，按 [OSI 定义第 6 条](https://opensource.org/osd)不属于 OSI 开源软件。

## 商业许可

如计划销售、收费托管、提供付费 API 或用于商业研发，可通过 [GitHub 议题](https://github.com/wxen/McMate-Research/issues) 或 [Gitee 议题](https://gitee.com/fruit-whisperer/mcmate-research/issues) 联系维护者。请只说明拟使用的系列、版本和大致用途，不要发布个人信息、凭据或商业秘密。提交申请不构成授权。

## 引用

McMate 项目作者（wxen），《McMate Research》，对应数据系列、标签和提交哈希见两个镜像的 Git 记录。报告分数时请标注数据版本、推理设置、完成率及分母、提前终止规则和训练暴露情况。
