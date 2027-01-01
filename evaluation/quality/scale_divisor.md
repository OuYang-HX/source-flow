# 除数是否能等于零

`guarded_range` 支持 `selection="divisor"`。选择整个二元表达式，可位于调用实参或[局部右值、返回值](range_locations.md)。支持除法 `/`、求余 `%` 和 Python 的 `//`。输入使用显式给定的闭区间。仍可启用[辅助函数](range_helpers.md)和[调用方](range_callers.md)。

```python
from jstring import Inspector, Request

src = b"def draw(x):\n    emit(24 / (6 - 3*x))\n"
term = b"24 / (6 - 3*x)"
start = src.index(term)
req = Request("scale.py", start, start+len(term), "guarded_range",
              dict(selection="divisor",minParameter=-12,maxParameter=15))
fact = Inspector({"scale.py":src}).decide(req).answer["facts"]["guarded_range"]
assert (fact["zero"],fact["firstZero"]) == (1,{"input":2})
```

两个操作数都须能解释。实际求解的是右操作数能否恰好为零。例如 `2*x+1` 可以从负值变为正值，却不可能在整数输入上等于零。`below` 和 `above` 为负值、正值的输入数，`zero` 单独给出零值计数。`firstZero` 为按路径、输入升序找到的第一例或空值。多条路径按各路径及输入配对计数。

此题对应 [CWE-369](https://cwe.mitre.org/data/definitions/369.html) 的算术条件。分析不会实际计算商或余数，也不判断异常、溢出、无穷大或调用行为。全不可达、存在无法解释的表达式或证据不一致时保留复核。

## 冻结练习

[输入计划](scale_divisor_plan.md) · [采集摘要](results/scale_divisor/checks.json) · [逐语法证据](results/scale_divisor/layer.json) · [额外回归](../../tests/test_range_divisors.py)

20 个手工模板分别渲染成 10 种语法。校准和留出各 100 个标注点，各有 40 个零值可达、40 个零值不可达和 20 个未知保护。Linux、Windows 评分相同。全部 160 个可判实例与手工标签一致，40 个未知全部保留。Java 沿用已有的独立计分。

原规则定位二元节点，另命中 720 个未标注位置。未标注点一律保留。全量复核由 920 条降到 840 条，降幅约 8.7%。仅计标注点是 200 条降到 120 条。这里没有以分母较小的结果代替整个队列的变化。
