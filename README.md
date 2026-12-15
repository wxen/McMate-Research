# McMate Research

游戏智能体在资源有限、地点受限、操作会消耗已有物品时，怎样选出真正有用的下一步？

本仓库提供可在本地运行的评测程序、输入数据和核验工具。每个数据系列各有证据边界。商业应用、游戏 Mod 和它们的源码不在仓库内。

[English](README.en.md) · [数据卡](DATA_CARD.md) · [许可全文](LICENSE) · [GitHub](https://github.com/wxen/McMate-Research) · [Gitee](https://gitee.com/fruit-whisperer/mcmate-research)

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

该命令向标准输出逐行写入精确参考答案，用于离线核验。[使用说明](flow/README.md)解释分支终止、费用口径、状态去重、标签和偏差。**这批题属于原创合成评测，不能由它推出真实游戏通关率。** 如果用公开题目或标签训练，请明确报告训练暴露，并使用新规则族另测。

## 使用与分享

非商业实验、开发、微调、闭源集成和免费演示可按[非商业研究许可](LICENSE)进行，无须回传源码、修改、训练结果或权重。免费再分发时随附许可，保留必要声明，简要说明改动。商业用途须另获书面许可。本项目使用自定义非商业条款，按 [OSI 定义第 6 条](https://opensource.org/osd)不属于 OSI 开源软件。

## 商业许可

如计划销售、收费托管、提供付费 API 或用于商业研发，可通过 [GitHub 议题](https://github.com/wxen/McMate-Research/issues) 或 [Gitee 议题](https://gitee.com/fruit-whisperer/mcmate-research/issues) 联系维护者。请只说明拟使用的系列、版本和大致用途，不要发布个人信息、凭据或商业秘密。提交申请不构成授权。

## 引用

McMate 项目作者（wxen），《McMate Research》，对应数据系列、标签和提交哈希见两个镜像的 Git 记录。报告分数时请标注数据版本、推理设置、完成率及分母、提前终止规则和训练暴露情况。
