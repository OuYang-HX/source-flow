# 从选中表达式确定布尔输入

从 0.74 起，查询 `boolean_outcomes` 时可以只指定输入顺序和取值前提。仍须提供契约并选中完整表达式。省略契约时，普通 `at` 查询返回未知，`decide` 返回 `invalid_input`。

| 契约 | 输入顺序 | 调用者确认的前提 |
| --- | --- | --- |
| `{"inputs":"parameters"}` | 函数声明中的全部形参，包括没有读取的形参 | 每个形参独立取原始布尔值 |
| `{"inputs":"columns","nulls":"absent"}` | 所选 SQL 表达式中各列首次出现的顺序 | 每列独立取布尔值，均不可空 |
| `{"inputs":"columns","nulls":"possible"}` | 同上 | 每列独立取布尔值或 NULL |

## 按形参声明顺序

```python
from jstring import Inspector

source = "def paint(violet, ink): return not ink"
start = source.encode().index(b"not ink")
view = Inspector({"draw.py": source})
fact = view.assess("draw.py", start, len(source.encode()),
                   fact="boolean_outcomes",
                   contract={"inputs": "parameters"})["facts"]["boolean_outcomes"]
assert fact["inputOrder"] == "parameters"
assert fact["inputCount"] == 2
assert fact["essential"] == [1]
assert fact["witnesses"]["false"] == [False, True]
```

第一个形参没有影响结果，但它的两种取值都参与计数。四种组合中各有两种使表达式为真、为假。

沿用 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、Rust、C 和 C++ 已支持的函数、声明及入口表达式限制。对于 JavaScript、Python 等没有类型标注的形参，调用者须保证实参是原始布尔值。分析不会检查调用现场，也不会把一般对象的真值转换当作布尔输入。

## 按 SQL 列首次读取顺序

在 `SELECT shade FROM dots AS s WHERE S.violet OR ink AND s.VIOLET` 中选中整个 WHERE 条件。按 PostgreSQL 的标识符折叠和别名绑定规则，三个读取位置依次对应下标 0、1、0。投影列不计入条件。若选用 `possible`，九种组合中真、假、NULL 各占三种。若选用 `absent`，四种组合中真、假各占两种。

只支持现有单表查询中的完整条件或单一投影表达式。分析不连接数据库，也不从语法推断实际列类型和可空性。调用者须确认这些读取确实绑定到布尔列，且使用 PostgreSQL 内置运算符并关闭 `transform_null_equals`。只有 TRUE 通过 WHERE。各列可空性不同时仍使用显式列表，例如 `{"inputs":[{"name":"violet","nullable":true},{"name":"ink","nullable":false}]}`，按列表顺序解释结果。

## 结果与限制

推导成功后，事实中增加 `inputOrder`、`inputCount`，SQL 还增加 `nulls`。按 `evidence` 中从零开始的下标和源码位置核对输入。事实不回显参数名、列名或表达式文本。见证按输入顺序排列，最后一项变化最快，依次尝试假、真及允许时的 NULL。显式列表的返回字段保持不变。

每次须有 1 至 16 个独立输入，真值表最多 65,536 行，因此统一可空时最多 10 列。原有语法、文件和嵌套限制继续适用。`decide` 对缺少可空策略或多余字段返回 `invalid_input`，对不适用的语言、无输入或不支持的绑定返回 `unsupported`，超出推导数量或真值表预算时返回 `exhausted`。
