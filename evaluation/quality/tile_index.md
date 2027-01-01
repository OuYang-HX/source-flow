# 零基色号索引

`guarded_range` 增加 `selection="element"`。选择直接调用或[赋值和返回处](range_locations.md)的完整下标表达式，例如 `emit(b[t + 1])` 的 `b[t + 1]`，由源码中的数组决定允许区间。可叠加[辅助函数](range_helpers.md)和[调用方](range_callers.md)。不接受由调用者另填的长度或允许范围。

```python
from jstring import Inspector, Request

src = b"""def paint(t):
    a = [2, 4, 6, 8]
    b = a
    if t >= -1 and t <= 3:
        emit(b[t + 1])
"""
term = b"b[t + 1]"
a = src.index(term)
policy = dict(selection="element",minParameter=-12,maxParameter=15)
req = Request("panel.py",a,a+len(term),"guarded_range",policy)
fact = Inspector({"panel.py":src}).decide(req).answer["facts"]["guarded_range"]
assert (fact["extent"],fact["reached"],fact["below"],fact["above"]) == (4,5,0,1)
```

长度来自受支持的完整局部初始化式，最多 64 个元素。可通过普通绑定追溯到分配位置。无法解释的重绑、其他读取和写入、复杂下标或无法确认的调用都留待复核。报告列出分配点、绑定、初始化元素的位置及下标位置。队列重放分段计算，并核对长度、选区和位置证据。

这里检验的是 [CWE-129](https://cwe.mitre.org/data/definitions/129.html) 相关的零基索引约定。Python 负数下标[可能有效](https://docs.python.org/3/reference/expressions.html#subscriptions)。Rust 的 `beforeUsize` 表示使用[显式转换](https://doc.rust-lang.org/reference/expressions/operator-expr.html#type-cast-expressions)之前的整数值。不预测越界访问、异常或进程行为，也未验证外部输入是否可控。

## 冻结练习

[计划](tile_index_plan.md) · [原始计数](results/tile_index/checks.json) · [逐语法条件](results/tile_index/layer.json) · [回归](../../tests/test_range_elements.py)

| 拆分 | 命中 | 应保留 | 可排除 | 未知保护 | 最终复核 |
|---|---:|---:|---:|---:|---:|
| 校准 | 100 | 40 | 40 | 20 | 60 |
| 留出 | 100 | 40 | 40 | 20 | 60 |

20 个手工模板各用 10 种语法表达，未编译或执行目标。两个系统的评分摘要一致。160 个可判实例均吻合，另有 40 个未知全部保留。原来的 200 条 AST 命中缩至 120 条。Java 已有独立计分，新增层只纳入其他 9 种语法。这些结果只适用于该练习。

[初次登记](https://github.com/OuYang-HX/source-flow/commit/53a748cd218a0da82b27831dbdb2ced8f1def985)后仅修正了历史证据关联。9 种语法原先均有语法对照，层记录的 `previous` 由默认的 `open` 改为 `pair`。重新采集后核对了引擎、输入集、定位规则、原始回答及评分摘要，均与修正前相同。
