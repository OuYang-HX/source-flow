# 只看整数行为的变化

两版都命中同一行时，上游的条件或计算仍可能变化。显式使用下表的变化队列，工具会对照同一输入在两个版本中的到达情况与结果。若还需要检视一直存在的问题，使用右列的常规队列。

| 事实 | 变化队列 | 常规队列 |
|---|---|---|
| [`guarded_range`](../evaluation/quality/shade_guard.md) | `range-change` | `guarded-range` |
| [`condition_state`](../evaluation/quality/tone_condition.md) | `condition-change` | `condition-state` |

例如在项目根目录配置好 ast-grep 和 Python 依赖后，用现有[示例规则](../examples/shade_capture.yml)扫描两个版本，然后查看调用方只改一个边界带来的差异。

```python
import json
from examples.shade_capture import run
from jstring.review_context import context_json

report = run()["groups"][0]["report"]
page = json.loads(context_json(report,queue="range-change"))
print(page["items"][0]["integerChange"])
```

原来的 8 个输入得到同样的结果，另有 1 个新输入到达。摘要中的第一处差异是输入 7，改动前没有到达，改动后得到 8。`null` 表示这一版没有到达，SQL 真值未知另记为 `"unknown"`。

| `integerChange` 字段 | 含义 |
|---|---|
| `added`、`removed` | 新增到达、不再到达的输入数 |
| `different`、`same` | 两版都到达时，选定结果不同或相同的输入数 |
| `neither` | 两版都未到达的输入数 |
| `first` | 最小差异输入、变化类型和该输入在两版的结果 |

也可以在 [review 计划](../examples/shade_capture.json)中把 `queue` 改为 `range-change`，或在有对应契约的 `review --format context` 中使用 `--queue range-change`。变化队列只影响简报。完整报告、原始判定和票数不变。

比较对象限于本次提问。下标比较零基位置，除数比较除数值，条件比较真值。在 SQL 中 `range-change` 比较 WHERE 放行哪些整数，`condition-change` 还区分 FALSE 与 UNKNOWN。选择哪一种取决于检视目标。即使原先也超出区间，两版对应输入的值和到达情况全部一致时，变化队列会延后这一项。

每侧先独立核对选区、契约和证据，再按一个普通整数形参、同一 SQL 列或能唯一对应的调用路径对齐。对齐单一路径时要求各层参数个数一致，假定两版入口整数具有相同含义。快照中有多条路径时可[逐层对齐](integer-callers.zh.md#无参入口和跨版对齐)。无法确定路径对应关系、选区角色变化、只提供单版、证据缺失、求解失败和预算受限等都保留复核。比较沿用两侧全部区间切分点，并检查两条一次式在整数域内的交点。即使两侧的最大最小值、越界数和可达数全部相同，逐输入差异也会保留。

参见[变化队列测试](../tests/test_integer_change.py)与[命令行、规则计划和独立枚举](../tests/test_integer_context.py)。
