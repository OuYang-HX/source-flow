# 读取指定的 SQLite 结果列

查询单条无表 `SELECT` 的某一列时，在 `sql_logic` 的显式 SQLite 契约中加入 `projection="selected"`。可以选中完整列（含 `AS` 别名）或完整的值表达式。复用现有 ast-grep 输入时，`term` 可定位整个投影项，`binary_expression` 可定位二元算式。后者也会选出嵌套表达式，求解前必须核对是否为整列值。

```python
from jstring import Inspector, Request

file = "view.sql"
data = "-- 画布\nSELECT 4 AS border, 7+2 AS width;".encode()
start = data.index(b"7+2")
model = {"dialect": "sqlite", "builtins": "standard", "projection": "selected"}
decision = Inspector({file: data}).decide(Request(file, start, start + 3, "sql_logic", model))
```

成功时 `ordinal` 从 1 开始，`columns` 是输出列数。上例第二列为 9。`evidence` 包括语句和所选值的 UTF-8 字节范围。`NULL` 的 `kind` 是 `null`，它仍然占一行。PR 比较默认不带具体值，依赖调用者契约的结论仍需复核。

## 范围

采用 [SQLite 单条查询](https://sqlite.org/lang_select.html)的无表单行语义和[表达式规则](https://www.sqlite.org/lang_expr.html)。只读源码，不连接数据库。沿用整数、NULL、比较、部分内置标量函数和 CASE 的受限模型。要求所有列都能独立求值，未被选中的列也不能含未解析的名字、聚合或子查询。禁止从相邻列的别名取值。

最多 16 列，8,192 字节，512 个语法节点，表达式深度上限 24。允许普通 ASCII 名字组成的显式 `AS` 别名，对保留字采取保守限制。支持语句外围分离的[注释](https://www.sqlite.org/lang_comment.html)，不拼接、改写后重解析。列值内部的注释、隐式别名、带表的读取、多个语句、非整数算术及超限输入留待复核。原单列契约与未指定契约的行为保留。
