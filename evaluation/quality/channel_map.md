# 按输出位置核对输入许可

同一组输入可能分别送往多个位置。比如一张三联画的左、中、右幅各有不同授权。一个全局掩码会丢掉这种对应关系。`argument_policy` 复用 [argument_dependency](entry_slots.md) 的多根依赖图，一次给出全部位置实际引用的输入位和超出许可的位。按需启用，入口、受检位置和许可由调用方提供。

```python
from jstring import Inspector, Request

source = b"def sketch(x, y, z):\n    draw(x + y, y, z)\n"
start = source.index(b"draw(")
contract = dict(entry="sketch", allow=[1, 2, 4], baseline=[3, 6, 5])
req = Request("art.py", start, len(source) - 1, "argument_policy", contract)
result = Inspector({"art.py": source}).decide(req).to_dict()
```

输入 x、y、z 依次占 1、2、4 位。左幅的 `x + y` 依赖 3，发送方的 `baseline` 允许 3，接收方的 `allow` 只允许 1。`blocked` 是接收方未许可的位，`baselineBlocked` 是发送方未许可的位，`disputed` 是发送方许可、接收方未许可的位。此例依次得到 `[2,0,0]`、`[0,0,0]`、`[2,0,0]`。只给 `allow` 时两方使用同一许可。零表示不接受任何入口位。任一方有超出项就保留检查。

每份许可向量必须依序覆盖全部 1–8 个写出位置，每项为 0–255 的整数，不能包含入口以外的位。可使用 `entryFile`、`storage`、`conditions` 或 `selection` 的相容组合。选 `return` 时只给一个输出，选 `columns` 时沿 [SQL 显式输入列](column_pass.md) 倒查。缺项、歧义和超出预算都无法自动延期。分析对象是普通值运算中的结构依赖，消去项仍计入。不会推断实际可见性、可达性、接收方身份或隐藏效果。`conditions="definitions"` 仅计入控制备选定义的条件。

已有 ast-grep 命中可传 `review --match --facts argument_policy --contract '{"entry":"sketch","allow":[1,2,4],"baseline":[3,6,5]}' --format context --queue argument-policy`。记录范围为完整调用。队列会从图重算依赖与两方许可。涉及前后两版时需要两侧都可核对、许可一致且均无超出项。证据不足继续交给人工或模型。

## 受控样例与计分

[手工题卡](channel_map_cases.md)和[评分](channel_map_study.py)先于求解器登记。每个模型在十种过程语法上各 12 个教学样本，校准和留出各半。模板跨语言复用，360 份源码共 36 张题卡。三组仅验证下列有明确前提的事实。

| 情景 | 条件性对应 | 能检验的事实 |
| --- | --- | --- |
| gallery | [CWE-213](https://cwe.mitre.org/data/definitions/213.html) | 指定发送与接收许可不同时，某列是否引用了仅发送方批准的色号 |
| board | [CWE-497](https://cwe.mitre.org/data/definitions/497.html) | 假定画室内部状态和各展板可见范围已经标注，检查每块展板的输入位 |
| trace | [CWE-1295](https://cwe.mitre.org/data/definitions/1295.html) | 假定调色诊断纸每栏的必要输入已知，检查是否引用额外色号 |

通用调用规则产生 570 项，包含 360 个目标，另 210 项无标签，不纳入精度。每组 40 正例均保留、40 反例均延期、40 保护项均为未知并保留。两份分组合计已标注待审 360 → 240，误留反例 120 → 0，丢失正例 0，保护项 120。常规 240 个答案逐列核对源位、根节点、发送和接收限制。该结论依赖题面声明，无法换算成真实项目的缺陷检出率。

Linux 一次合并定位约 91.2 ms。独立审查 360 份源码约 290.0 ms，普通上下文与带队列的上下文分别约 12.0、48.3 ms。按每题一页计，含空页总字节数 242,957 → 222,319。运行 `python -m evaluation.quality.channel_map_study` 可离线核对[原始回答和清单](results/channel_map/checks.json)。
