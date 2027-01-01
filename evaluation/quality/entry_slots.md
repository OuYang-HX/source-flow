# 从调用的几个实参倒查指定入口

`argument_dependency` 在已有 ast-grep 规则匹配到**整个直接调用**后，回答指定实参的值表达式里，是否出现了指定入口形参的传递路径。支持 Java、Python、JS、TS、TSX、ArkTS、Go、Rust、C、C++。只使用本次显式提供的源码。入口和位置由检视方给出。

```python
def sketch(x, y, z):
    edge = y + z
    showCard(edge, x, z)
```

假定展示的只有第一个和第三个位置，关心来自 `sketch` 的第一个输入。以下选项按从左到右的位图指定位置，第一位为 1，第二位为 2，第三位为 4。一次最多八个输入和八个实参。

```json
{"entry":"sketch","inputMask":1,"outputMask":5}
```

返回 `dependencies=[6,4]`。显示的第一个位置依赖 `y` 和 `z`，第三个位置只依赖 `z`，两者均无 `x` 的显式数据路径。`comparison=absent`。如果改查中间位置，`outputMask=2`，得到 `[1]` 和 `present`。常量的依赖位图为 0。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson \
  --match --facts argument_dependency \
  --contract '{"entry":"sketch","inputMask":1,"outputMask":5}' \
  --format context-pages --queue argument-dependency -- draw.py
```

两侧命中都应当选完整调用。跨文件时再指定 `entryFile`，把入口文件和中间文件一同传给 [review](../../docs/pr-guide.zh.md)。未指定文件就从命中所属文件中找唯一入口。条件事实只对该入口、给定快照和选择的位置有效。

需要追踪选择赋值的控制条件时可启用 [conditions=definitions](choice_slots.md)。下面描述默认显式数据模式。

## 判定边界

* 从选择的实参建一张共享有向无环图，沿单一定义、算术、原语辅助函数返回和直接调用位置反向传播。按需查找同名调用者。多处调用取可能路径的并集。在目标入口立即停止，避免把外层样例的常量误当成入口约束。
* `present` 表示存在结构路径。`x - x` 也会保留两次读取。要问实际值能否改变，可用 [input_influence](../../docs/input-influence.zh.md) 支持的有限域。这里没有求解可达性、隐式控制依赖、反射或并发效果。依赖保持名称的直接调用、普通原语和无隐藏别名的假设。
* 对缺失或重复入口、位置越界、其他未绑定参数、局部多重定义、未解析的值、递归等保留未知。超过 96 个图节点、128 条边或其他预算也保留。队列只在证据完整时延后否定答案。两侧问题、参数位置或图不一致时保留，复核时可在完整报告中核对每条边及其源码位置。

## 两个受控课堂问题

[题卡和人工标注](entry_slots_cases.md)冻结后，按 201（明信片展示给其他同学的字段）和 532（写入公开课堂日志的字段）分别计条件事实。字段的角色是约定，不推断真实权限、隐私、存储或部署状况。使用[原有选择器](results/entry_slots/calls.yml)，380 个候选中 240 个指定调用全部命中，其余 140 个未标注。

校准与留出各 120 题。每组 40 正、40 负、40 保护，常规答案逐项核对输出所依赖的所有输入位和根位置。合计常规正确 160，保护项保留 80，正例丢失 0。已标注队列 240 → 160，误留负例 80 → 0。预算状态修订后重放，原始回答和评分保持一致。Linux 单轮定位 78.3 ms，审查 211.6 ms，普通和队列页面生成分别 8.4、41.3 ms。含空页总字节数 156,840 → 147,564。用 `python -m evaluation.quality.entry_slots_study` 复核[归档](results/entry_slots/checks.json)。
