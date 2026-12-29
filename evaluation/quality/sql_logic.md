# SQLite 常量投影和行数

[sql_logic](../../jstring/sql_logic.py) 只读当前源码快照中的一条查询。选中完整的外层投影表达式或整条语句，分析是否有一行结果，以及该行的值。它与已有的 [state](../../jstring/sql_state.py) 分开，原有标量和列来源查询保持原样。

| 查询 | 过滤真值 | 行数 | kind | value |
| --- | --- | ---: | --- | --- |
| `SELECT NULL = NULL;` | `absent` | 1 | `null` | `null` |
| `SELECT 7 / 2 FROM (SELECT 0) WHERE -1;` | `true` | 1 | `integer` | `3` |
| `SELECT NULL FROM (SELECT 8) WHERE NULL;` | `null` | 0 | `no-row` | 无该字段 |
| `SELECT 7 FROM (SELECT 9) WHERE FALSE;` | `false` | 0 | `no-row` | 无该字段 |
| `SELECT 7 FROM (SELECT 9) WHERE width;` | 无该字段 | 未知 | `unknown` | 无该字段 |

前四例都有完整证明，`complete=true`，`rowCount` 为 0 或 1。`filterTruth` 区分没有条件、真、假和 SQL 的空值。只有最后一例 `complete=false`，`reasons` 给出证据不足的原因。`evidence` 包含语句和投影的文件、行号及 UTF-8 字节范围，存在输入或过滤条件时增加相应位置。角色为 `statement`、`projection`、`input`、`filter`。唯一携带原始结果的字段为 `value`。

## 语义依据

- 根据 [SQLite SELECT 处理规则](https://www.sqlite.org/lang_select.html#simple_select_processing)，无 `FROM` 的普通非聚合查询有一行输入。另一种可接受的来源是单个 `FROM (SELECT 常量表达式)`，内层即使投影 `NULL` 也提供一行。外层 [WHERE](https://www.sqlite.org/lang_select.html#whereclause) 只保留真值为真的行。
- [SQLite 布尔表达式](https://www.sqlite.org/lang_expr.html#boolean_expressions)把整数零视为假，非零视为真。`NULL` 在逻辑中单独传播。依据[运算符规则](https://www.sqlite.org/lang_expr.html#operators_and_parse_affecting_attributes)，`0 AND NULL` 为 0，`1 OR NULL` 为 1，`NULL = NULL` 为 `NULL`，`NULL IS NULL` 为 1。`IS` 和 `IS NOT` 只接受字面量右项。`2 IS TRUE` 为 1，`2 = TRUE` 为 0。结果中的布尔值以[整数 0 或 1](https://www.sqlite.org/datatype3.html#boolean_datatype)表示。
- [CASE](https://www.sqlite.org/lang_expr.html#the_case_expression) 选择第一个命中的分支。搜索式按条件真值判断，简单式按等号比较，所以 `CASE NULL WHEN NULL THEN 1 END` 返回 `NULL`。没有命中且未写 `ELSE` 也返回 `NULL`。SQLite 只求选中的结果，本分析还要求所有分支和被过滤的投影都属于封闭子集，避免遗漏未解析名称、聚合或不支持的类型。
- [整数算术](https://www.sqlite.org/lang_expr.html#operators_and_parse_affecting_attributes)支持一元正负号、加减乘、向零截断的除法和相应余数。`(-7) / 3` 为 -2，`(-7) % 3` 为 -1。[除数为零](https://www.sqlite.org/datatype3.html#operators)和[模数为零](https://www.sqlite.org/opcode.html#Remainder)均给出 `NULL`。十进制整数字面量最多 16 位，字面量及每个中间结果的绝对值均须小于 2 的 53 次方，以便 JSON 消费方精确接收。超出该范围保留未知。
- [SQLite 结果列命名](https://www.sqlite.org/pragma.html#pragma_full_column_names)可能采用表达式文本。[默认列名没有跨版本保证](https://www.sqlite.org/c3ref/column_name.html)。这里不解析列名，拒绝别名。若内层字面量为 `TRUE` 或 `FALSE`，外层又使用同一布尔名，可能存在名称遮蔽，返回未知。

只接受单列、无别名、无表的常量表达式，排除字符串、浮点数、函数、聚合、列引用、显式转换、集合运算、排序和行数限制。当前通用 SQL 语法树无法接受合法的 `SELECT 7 WHERE NULL`、`SELECT 3 WHERE 1=1` 和 `SELECT 2 == 2`，不改写源码来绕过解析。`NOT 0 = 2` 的语法树分组与 SQLite 的运算符优先级不一致，返回含 `precedence` 的原因。`NOT (0 = 2)` 和 `(NOT 0) = 2` 分别得到 1 和 0。按 [SQLite 分词规则草案](https://www.sqlite.org/draft/tokenreq.html)收窄字符范围，排除注释、竖向制表符、数字和关键字粘连等可能产生分词差异的写法。

在已有语法树上，每次查询最多检查 8,192 字节和 512 个语法节点。单个表达式从深度 0 开始最多递归到 24 层，每个 `CASE` 限 8 个 `WHEN`。检查词界和遍历表达式的工作量随源码字节数及节点数线性增长，额外内存受限于源码片段、语法深度及分支数。查询结果最多四个证据位置。

## 独立冻结与核验

[评测脚本](sql_logic.py)在实现前固定手写三值逻辑表、比较矩阵、条件分支、正负商余数和过滤结果。用相同表达式分别控制整数和 `NULL` 投影，预登记 194 项完整标签、24 项未知对照、3 项解析限制。每项输入包含一条普通教学查询和一个半开字节范围。脚本先只用输入预测，再按标签评分。重复输入、意外解析失败、位置错误、两次结果不一致和冻结清单变动都会中止评分。全过程不连接数据库，不编译、导入或执行输入。

旧查询用 `DataFlow.describe("state", ...)` 读取所选表达式的标量，比较时仅将布尔值转为 0 或 1。行数由新接口单独提供。旧值命中只统计实际保留一行的查询。新事实要求 `rowCount`、`filterTruth`、`kind`、`value` 的存在性、类型和值同时吻合。

| 分组 | 已标注 | 旧标量可知 | 旧值命中 | 新事实吻合 |
| --- | ---: | ---: | ---: | ---: |
| 三值逻辑 | 29 | 11 | 11 | 29 |
| 普通比较 | 59 | 25 | 25 | 59 |
| IS 和 IS NOT | 18 | 6 | 6 | 18 |
| CASE | 14 | 0 | 0 | 14 |
| 常量和算术 | 28 | 9 | 9 | 28 |
| 过滤 | 46 | 36 | 12 | 46 |
| 合计 | 194 | 87 | 63 | 194 |

按结果拆分，104 项整数、60 项 `NULL`、30 项零行均吻合。保留一行的 164 项里，旧查询给出 63 个吻合值，另有 101 项未解。零行的 30 项里旧查询能独立求出 24 个投影表达式的值，这些值没有对应的结果行。旧接口没有宣称返回行数。新接口在 24 个未知对照上均未确认结果，3 个原有解析限制不变。冻结集之外的[专项测试](../../tests/test_sql_logic.py)还覆盖 234 次小整数除法和余数核对、快照独立性、分词、名称歧义及资源预算。样例只反映这个常量子集，无法外推其他 SQL 方言或真实查询的准确率。

在同一隔离目录中先放置 0.12.0 版 `jstring` 与评测脚本，再切换到待验代码。输出文件采用独占创建。

```sh
python -B -m evaluation.quality.sql_logic --mode freeze --cases oracle.json
python -B -m evaluation.quality.sql_logic --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.sql_logic --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.sql_logic --mode logic --cases oracle.json --out logic.json
python -B -m unittest discover -s tests -p test_sql_logic.py
```

Linux、Python 3.13.5 上，计时覆盖 218 项可解析输入，排除三项语法限制。初查包含创建快照、定位和第一次求解，复查使用同一快照。0.12.0 旧查询单次累计为 29.27 / 0.27 毫秒。待验版本在同一进程中预热一轮后交替次序测量七轮，每轮对照冻结的预测。旧查询的初查和复查中位数为 19.73 / 0.24 毫秒，`sql_logic.describe` 为 16.41 / 5.32 毫秒。旧查询复用已缓存的结果，新函数直接调用会重新检查表达式。这里未计入公共入口的复查缓存。

- 输入摘要为 `31475154cf358a5beea6c101bca1b03f440e477ab9a8f7ee3c08e883d1abd980`。
- 含标签清单摘要为 `90424d22e38ceb147edfd3d3858af9a65ef1508ec9072bf9c0b839c8bd74d652`。
- 旧查询与重放摘要均为 `a19b1e93f50f2f7488b33fec1757df2de69b0daded85166682443bc1c648c468`。
- 新查询摘要为 `2de2b120d47db8b6ae57966caa7adfe42232cfaa8bbc0c65e1fd5edbfcbf0b91`。
