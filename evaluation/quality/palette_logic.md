# 将源码条件与预期逻辑逐行比较

当检视者已经知道某一规则应该满足的条件时，`boolean_contract` 能区分等价改写和改变结果的运算符变化。它不会猜测作者意图。`boolean-contract` 队列只在核验完整表达式和输入范围之后暂缓等价结果。

```python
from jstring import Inspector, Request

source = b"def paint(red, blue):\n    return red or blue\n"
expr = b"red or blue"
i = source.index(expr)
policy = dict(inputs="parameters", relation="truth",
              expected=["and",["input",0],["input",1]])
item = Request("paint.py", i, i+len(expr), "boolean_contract", policy)
f = Inspector({"paint.py":source}).decide(item).answer["facts"]["boolean_contract"]
print(f["rows"],f["different"],f["added"],f["removed"])  # 4 2 2 0
```

`added` 与 `removed` 是相对指定条件新增和减少的 TRUE 组合数。`firstDifference` 给出选定关系下第一个不同的组合编号，从 0 开始，最后一个输入变化最快，依次为 FALSE、TRUE 和允许时的 NULL。上例的编号 1 代表红色关闭、蓝色打开。可以用 `review --plan` 指定完整匹配或捕获，例如以下 SQL 规则配置。

```json
{
  "show-ink": {
    "capture": "CONDITION", "fact": "boolean_contract", "queue": "boolean-contract",
    "contract": {
      "inputs": "columns", "nulls": "possible", "relation": "where",
      "expected": ["input", 0]
    }
  }
}
```

当源码为 `ink IS TRUE` 时，`ink` 为 NULL 的那一行，表达式返回 FALSE，参考逻辑为 UNKNOWN。`different` 为 1，`whereChanged` 为 0。`relation="truth"` 将这种差别留队，`relation="where"` 只检查 TRUE 集合。SQL 投影若在意返回值应选择 `truth`。SQL 使用 PostgreSQL 内置布尔运算假设，`nulls` 取 `possible` 或 `absent`，列按首次读取顺序绑定。变更打乱列顺序时先核对角色是否仍成立。

- 非 SQL 按布尔形参声明顺序绑定，`relation` 仅接受 `truth`。选点沿用 `boolean_outcomes` 的入口表达式条件。动态语言需要输入确为布尔值这一假设。
- 预期表达式由 `["input", i]`、`["constant", true]`、`["not", a]` 与二元 `and`、`or`、`eq`、`ne` 组成。SQL 额外支持 NULL 常量及 `["is", a, null]` 等真值测试。要求 1 至 16 个输入，真值表最多 65,536 行，表达式最多 512 个操作和 64 层嵌套。超预算、未知调用或缺少声明保留未决。
- 完整报告用序号和源码位置提供证据。上下文只给出差异计数、首个差异编号和输入位置等摘要。队列重算两份条件并核对读取次序。结论仅限给定的输入模型。

## 预先登记的绘图练习

[20 个手标结构](palette_logic_cards.py)各展开到 11 种语法。校准和留出各有 88 个可判实例、22 个未知调用。两次独立平台运行的评分一致。宽规则合计命中 770 个表达式，其中 220 个是预先标定的完整选点，550 个是未标注位置。可判位置 88 个逻辑不同、88 个等价，均与独立真值表一致。44 个未知调用和全部未标注位置留队。共保留 682 个位置，减少 88 个。

这只为 [CWE-480](https://cwe.mitre.org/data/definitions/480.html) 增补有显式逻辑规格时的条件事实。未知与未标注位置不计作正确判定。没有凭此推断真实项目准确率。[计划](palette_logic_plan.md) · [规则](results/palette_logic/positions.yml) · [校验](results/palette_logic/checks.json) · [逐格结果](results/palette_logic/layer.json)
