# 共享调用路径

`transfer_graph` 从接收形参沿直接调用向上查找显式指定的入口形参。和 [`input_transfer`](transfers.md) 一样，只需当前快照中的源文本与两个精确位置。多个调用点共享上游时，图可以避免反复构造和返回相同的证据。需要直接阅读少数路线时，`input_transfer` 更简单。两项查询都需主动选用。

```python
from jstring import Inspector, Request

file = "drawing.py"
source = b"""def dot(ink): pass
def row(shade):
    dot(shade)
    dot(shade)
def canvas(cyan, blue):
    row(cyan)
    row(blue)
"""
view = Inspector({file: source})
def mark(word):
    offset = source.index(word)
    return dict(start=offset, end=offset + len(word))

q = Request(file, **mark(b"ink"), fact="transfer_graph",
            contract=dict(entry=dict(file=file, **mark(b"cyan"))))
result = view.decide(q)
assert result.reason.value == "solved"
graph = result.answer["facts"][q.fact]
assert graph["comparison"] == "mixed"
assert graph["relationCounts"] == dict(entry="2", other="2", literal="0")
assert graph["pathCount"] == "4"
assert len(graph["nodes"]) == 4
```

两个 `dot` 调用的来源都是 `row` 的形参。两个 `row` 调用分别传入了 `cyan` 和 `blue`。因此有四条调用路线，两条来自指定入口，两条来自其他位置。计数是语法路径的重数，不代表运行频率或可达性。依赖另一形参也不能自动证明它的值与指定形参不同。

## 读图和资源边界

从 `root` 开始，`nodes[id]` 存储一个状态。非终点的 `choices` 中，每个选项含一个目标 `to` 和若干 `steps`。第一步为一次完整调用，随后是实参在调用者中的局部复制。终点的 `origin` 是来源位置，`relation` 为 `entry`、`other` 或 `literal`。遇到字面量后更早的调用只有 `caller` 位置，不再声称那些实参与已知字面量有关。

按文件、函数、形参和已锁定的字面量位置复用状态。节点编号与拓扑顺序没有必然联系。每条边都计入子图的路径数，即使目标相同。`pathCount` 和 `relationCounts` 用十进制字符串表示，直接看根的计数即可。展示时只展开选中的几条路线，并限制展示总量。不要对大图完整枚举。

最多 64 个状态、256 个输出位置、256 次反向调用边遍历、32 个相关函数和 8,192 单位查询工作。每条路径至多 6 层调用、48 步。共享后缀记录最长剩余深度和步骤，复用时同时检查当前前缀与后缀涉及的函数能否形成递归。循环依赖、无关但未解析的调用或缺少入口等情况仍可能阻止求解。超限或不支持时节点为空，无根和计数。小型压力回归中 6 层、每层 14 个平行调用用 7 个节点和 84 条边表示 7,529,536 条路线。每层增至 15 个就超出位置预算。

## 独立核验

按[事先计划](graph_plan.md)先固定引擎，再打开[独立绘图登记](graph_cases.md)。每种语法复用 6 个主设计和 1 个保护设计。两接口各答对 60/60，另 10/10 个保护题都拒答。新题中的 50 个混合来源和 10 个未复制没有覆盖全复制这一类，继续用上一版 160 题核验。

* [新题](results/graphs/observations.json)共有 260 条路线，相关图共 530 个节点、560 条边。逐条比较来源、调用位置、多重集、复制步骤及顺序，相符。反序、同批复问及另一个公开入口的结果相同。真实 ast-grep 给出 820 个形参位置，140 个登记位置都在其中。其余 680 个保留在[完整命中](results/graphs/anchors.json)中。
* [旧题](results/graphs/original.json)有 130 个确定答复和 30 个未决。已解的 180 条路线展开后与 0.39 首答逐步一致。所有事实依赖显式输入快照和入口角色。本版没有给任何 CWE 新增计分项或条件证据。

## 计时与体积

[独立计时协议](graph_cost.md)交替先后顺序，使用 24 组输入，每组 2 对预热和 16 对实测。每次重新构造视图，分别计首次、原问题再问和换入口形参。保留三端[原始计数和完整事实的字节数](results/graphs/timings.json)。每端双方都能解的有 12 组，原版输出超限而图可解 6 组，另外 6 组均超过深度上限。后两类不进入同题速度对比。

下表为各组内部的配对时间比中位数，图耗时除以逐条耗时。前两列再对 12 个共同成功组取中位数。后两列仅取三层、每层两个调用点、无额外函数的同一组。

| 平台 | 首查 | 复问 | 三层两处分叉首查 | 三层两处分叉复问 |
|---|---:|---:|---:|---:|
| Linux A | 1.021 | 1.129 | 0.905 | 0.650 |
| Linux B | 1.024 | 1.141 | 0.893 | 0.642 |
| Windows | 1.018 | 1.125 | 0.903 | 0.632 |

三层两处分叉时的完整事实从 9,240 降至 2,267 字节。一层单调用则从 749 增至 792 字节。单链上可能同时增加体积和延迟。六层三处分叉的 729 条路线用 7 个节点、18 条边和 5,804 字节表示。无额外函数时图的首次查询中位为 1.561、2.849、2.563 ms。逐条版在这组无法完整作答。

[`state` PR](results/graphs/verification40.json)每种负载在 Linux A 顺序测量 192 对。0.39 到 0.40 中位数从 20.756 变为 20.580 ms，P95 从 25.474 变为 25.325 ms。`state,constraints` 首次中位为 138.821 → 138.564 ms，`reachability` 为 125.483 → 125.094 ms。第二项复问 P95 由 3.093 增至 3.562 ms。不能据此预测实际 PR 的加速。

## 重放

在仓库根目录运行 `python -B -m unittest tests.test_graph_cases tests.test_graph_cost tests.test_graph_release tests.test_transfer_graph tests.test_transfer_graph_public`。可以离线核验首答、逐边还原、摘要、计时、[之前的 323 份记录](results/graphs/prior40.json)和 0.39 的证据表。另设 `SG` 和 `CWE_GRAMMARS`，使用与 0.39 相同的 ast-grep 及解析库重新定位。

```python
import os
from evaluation.quality.graph_study import evidence
summary = evidence(live=True, binary=os.environ["SG"])
assert summary["structure"]["sameOrderAndSteps"] == 60
```
