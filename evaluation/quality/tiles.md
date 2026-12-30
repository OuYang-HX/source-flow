# 用固定行宽检查序列末尾与列关系

0.51 给 [`sequence_state`](palettes.md) 增加 `row-layout` 选项。已有的序列查询给出这次读取看见的最终整数序列。调用方知道数据如何分组时，可以在同一次请求里检查元素数、尾组和不同列的关系。原有选项和无选项查询保持原样。

## 一个最小例子

```python
from jstring import Inspector, Request

statement = b"SELECT 8, 8, 2, 7, 7"
view = Inspector({"drawing.sql": statement + b";"})
layout = {"require": "row-layout", "width": 2, "rows": 2, "equal": [[0, 1]]}
decision = view.decide(Request("drawing.sql", 0, len(statement), "sequence_state", layout))
assert decision.reason.value == "solved"
answer = decision.answer["facts"]["sequence_state"]
assert answer["comparison"] == "differs"
assert answer["layout"]["surplus"] == 1
assert answer["layout"]["trailing"] == 1
assert answer["layout"]["misses"] == [[1, 0, 1]]
```

期望 2 行、每行 2 个数，同一行两列应相等。实际有 5 个数。额外的 7 单独占了末行，第二行的 2 和 7 不相等。行号与列号都从零开始。SQL 用纯字面量的单行投影表达这段序列，不连接数据库。

- `width` 和 `rows` 分别是 1 到 64 的整数。`equal` 必填，可为空，最多 32 个互不重复的无序列对。列下标不能相同。列对按升序规范化。
- `shortfall`、`surplus` 以元素计数。`completeRows` 包含超额的完整行。`trailing` 是末尾不成行的元素个数。`misses` 为所有完整行上不相等的 `[行号, 左列, 右列]`，不会给末行填值。
- 仅在调用方确知行约定时附加。`solved` 表示可判定，`matches` 表示符合所给条件。未决、超额、语法无效时保留复核。程序侧继承[既有支持范围](palettes.md)，不推测运行时输入、实际边界检查或处理方式。

## 对照

[预先计划](tiles_plan.md)和[独立题面](tiles_cases.md)在不同提交中登记。沿用 [0.47 规则](results/palette/rules/)。ast-grep 与 Tree-sitter 均找到 1,831 个语法位置。所有 324 个登记点均命中，其中 288 道普通题的完整数据、计数和列关系全部精确，36 个保护点全部保留未决。旧引擎与新引擎的无选项结果逐字一致。新收益来自把行约定应用到已有求值结果上。

| 违反的条件 | 原始送审 | 精化后送审 | TP | FP | TN | FN |
|---|---:|---:|---:|---:|---:|---:|
| 元素不足 | 288 | 84 | 84 | 0 | 204 | 0 |
| 元素超量 | 288 | 96 | 96 | 0 | 192 | 0 |
| 尾组缺项 | 288 | 96 | 96 | 0 | 192 | 0 |
| 同行指定列不一致 | 288 | 179 | 179 | 0 | 109 | 0 |
| 任一条件 | 288 | 230 | 230 | 0 | 58 | 0 |

五行均使用相同的 288 道题。原始队列的 FP 分别为 204、192、192、109、58。未决留队，漏定位不送。按任一条件计算，待审减少 58/288，即 20.1%。这是结构化课堂数据的对照，不能作为实际项目的精度估计。

只有满足[双向证据及保护要求](tiles_plan.md)的 [CWE-231](https://cwe.mitre.org/data/definitions/231.html)、[CWE-238](https://cwe.mitre.org/data/definitions/238.html)、[CWE-240](https://cwe.mitre.org/data/definitions/240.html) 前提进入[目录](results/tiles/overview.csv)。记录的是可核对的超量、尾组缺项与不一致状态，没有判定实际产品对这些输入的处理有误。11 种语法新增 33 格。957 个现行编号中 7 个有公开教学计分、113 个有条件事实、79 个只有语法例对、758 个仍缺练习。各档互斥。公开组评分保持原样。

## 成本

每台设备 24 对交替测量。单位为毫秒，每个数是一轮中 324 次请求的总耗时统计。首查含构造 Inspector，复查复用对应 Inspector。比值按对计算，和两个中位数相除略有差别。分析与定位分开计时。

| 设备 | 首查中位数 | 首查 P95 | 首查成对比 | 复查中位数 | 复查 P95 | 复查成对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 57.219 → 60.229 | 69.932 → 68.377 | 1.057 | 8.126 → 10.282 | 9.351 → 11.762 | 1.266 |
| Linux B | 96.629 → 101.250 | 103.894 → 109.110 | 1.045 | 14.328 → 17.875 | 15.550 → 19.953 | 1.248 |
| Windows | 134.798 → 135.777 | 154.517 → 155.583 | 0.993 | 18.827 → 21.110 | 21.633 → 26.136 | 1.177 |

复查时校验选项和生成列表的相对成本更高，适合在有明确约定的位置按需查询。另在 Linux A 上比较一个 Python 文件中 100 个函数只改 1 个的 `state` PR 检视。192 对结果相同，中位数 19.322 → 19.388 ms，P95 为 24.077 → 23.664 ms。这组数据没有测全仓吞吐或模型成本。

[逐题输出](results/tiles/observations.json)、[覆盖依据](results/tiles/projection.json)、[计时与原件](results/tiles/)可离线复核。Linux 或 Windows 上运行以下命令。

```sh
python -B -m unittest tests.test_tiles_replay tests.test_tiles_release
```

如已配置 `AST_GREP` 和 `CWE_GRAMMARS`，可调用 `evaluation.quality.tiles_study.observations(binary=..., grammars=...)` 再做一次真实定位。
