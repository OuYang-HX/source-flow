# 哪些输入让条件成立

选中完整的 `if` 语句，或 Rust 的 `if` 表达式。`condition_state` 的 `property` 可选 `always-true` 和 `always-false`。`present` 表示命中请求的性质，`absent` 表示存在反例，`unknown` 表示无法确认。队列名为 `condition-state`。

```python
from jstring import Inspector, Request

src = b"""def paint(x):
    if x < 1:
        return
    if x < 0:
        emit(x)
"""
term = b"if x < 0:\n        emit(x)"
start = src.index(term)
policy = dict(property="always-false",minParameter=-10,maxParameter=10)
req = Request("paint.py", start, start+len(term), "condition_state", policy)
f = Inspector({"paint.py":src}).decide(req).answer["facts"]["condition_state"]
assert (f["reached"],f["trueCount"],f["falseCount"]) == (10,0,10)
assert f["comparison"] == "present" and f["firstFalse"] == {"input":1}
```

只把到达选中条件的输入计入分母。前缀会处理局部写入、嵌套条件与提前返回。可以添加 [`helpers="locals"`](range_helpers.md) 和 [`callers="locals"`](range_callers.md) 来追索本文件的返回值及调用方。若没有输入到达，则保留复核。路径上的任意未解释效果、预算超限或无法核对的证据也保留。

SQL 选中完整 `WHERE`，在契约中额外给出 `column`。假设该列为非空 PostgreSQL int4。按 [SQL 三值逻辑](https://www.postgresql.org/docs/current/functions-logical.html) 将真、假和未知分别计数。例如 `x NOT IN (2, NULL, 3)` 在 −10 到 10 上有两个假值、十九个未知值。此条件没有真值，但也不恒为假。`unknownCount` 仅记录 SQL 真值中的未知。求解器不支持时由 `complete=false` 和 `reasons` 表达。

## 条件恒定练习

[登记计划](tone_condition_plan.md) · [原始计数](results/tone_condition/checks.json) · [证据层](results/tone_condition/layer.json) · [回归](../../tests/test_condition_state.py)

| 性质 | 每组正例 | 每组反例 | 每组保护 | 两组合计保留 |
|---|---:|---:|---:|---:|
| [恒假](https://cwe.mitre.org/data/definitions/570.html) | 44 | 44 | 22 | 132 |
| [恒真](https://cwe.mitre.org/data/definitions/571.html) | 44 | 44 | 22 | 132 |

每一行都分校准和留出两组。40 个结构模板渲染为 11 种语法，440 个标注位置全部定位，352 项可判实例全部吻合，88 项保护全部留队，共保留 264 条。Linux 与 Windows 的评分摘要一致。只对登记的整数域和所选条件作答，不据此推及所有调用方或判定程序存在缺陷。
