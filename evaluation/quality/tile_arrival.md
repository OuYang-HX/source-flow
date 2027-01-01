# 在给定输入域内有没有调用路径

选择独立、直接的调用，使用 `condition_state` 的 `property="unreachable"`。只有在约定的输入域内能够确认没有任何输入抵达时才回答 `present`。有一个输入抵达即可回答 `absent`。语法、数据流或预算无法确认时保留复核。`condition-state` 队列保留不可达与未确定的记录。

```python
from jstring import Inspector, Request
src = b"""def draw(x):
    if x < 2:
        return
    if x <= 1:
        emit(x)
"""
term = b"emit(x)"
start = src.index(term)
opt = dict(property="unreachable",minParameter=-12,maxParameter=15)
req = Request("p.py",start,start+len(term),"condition_state",opt)
f = Inspector({"p.py":src}).decide(req).answer["facts"]["condition_state"]
assert (f["reached"],f["notReached"],f["comparison"]) == (0,28,"present")
```

`pieces` 记录到达的输入区间，`firstReached`、`firstNotReached` 分别给出第一个能到达和未到达的输入。开启[本文件调用方](range_callers.md)时按入口路径和输入值的组合计数。同一个输入从不同调用方抵达可分别计数。可以组合[循环后的局部值](range_loops.md)和[数值辅助函数](range_helpers.md)。

使用[`condition-change`](../docs/integer-change.zh.md)检查两版到达集合是否相同，可以发现可达数量没变但可达输入发生变化的情况。原有范围和断言问题仍要求有实际到达的输入。

## 冻结练习

[计划](tile_arrival_plan.md) · [采集](results/tile_arrival/checks.json) · [逐语法记录](results/tile_arrival/layer.json) · [回归](../../tests/test_condition_arrival.py)

20 张结构卡分别渲染为 10 种语法。校准和留出各 40 个不可达、40 个可达，判断全部吻合。每组 20 个保护例保持未知。另有 40 个未标注位置全部保留，复核队列从 240 条缩至 160 条。Linux 和 Windows 的评分摘要相同。题目只涉及 [CWE-561](https://cwe.mitre.org/data/definitions/561.html) 的局部到达条件。若入口范围、调用方或运行环境改变，不能沿用该结论。
