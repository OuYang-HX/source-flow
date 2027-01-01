# SQL 投影中的输入选择

沿用[联合实参](dial_choice.md)的整数域、掩码和输出等价类，在契约中增加 `"selection":"columns","entry":"src"`。选择完整的 PostgreSQL 语句，不含分号。

```sql
WITH panel AS (
  SELECT u, p, CASE WHEN u = 0 THEN 1 ELSE u END AS w
  FROM lesson AS src(u,p)
)
SELECT w, p FROM panel WHERE u <> 1;
```

```json
{"model":"finite-choices","domains":[[0,1,2],[0,1]],"inputMask":1,
 "outputMask":1,"selection":"columns","entry":"src","allowedTuples":[[1]]}
```

每次给 `src` 一行非空整数，按显式列名绑定各层。过滤掉 `u=1` 时的两行。固定 `p=0` 并将 `u` 从 0 改到 2，所选投影从 1 改到 2，后者不在允许集中。输入行号为 0、4。只解析文本，不执行查询或连接数据库。

复用单源 CTE、派生表及别名约束。支持带 ELSE 的[搜索 CASE](https://www.postgresql.org/docs/18/functions-conditional.html#FUNCTIONS-CASE)、小整数、加减乘、比较、逻辑组合及最外层 [WHERE](https://www.postgresql.org/docs/18/queries-table-expressions.html#QUERIES-WHERE)。按 [PostgreSQL 优先级](https://www.postgresql.org/docs/18/sql-syntax-lexical.html#SQL-PRECEDENCE)拒绝分组含混的操作。最多 8 个查询块，最多 128 行输入，列值按语法位置缓存，合计最多 32768 个表达式与行组合。空值、不明转换、连接、内层过滤、未知函数、无行到达及超限保留。

[固定的 48 个同源选点](choice_column_plan.md)两端逐项一致。各组每区 5 个命中、5 个排除和 2 个未知，合计 40 个常规选点正确、8 个保护题留队。加上 109 个未标注位置，候选 157 → 137。单批 Linux 复用位置，复核 40 ms、入队 3 ms。Windows 定位 604 ms、复核 196 ms、入队 26 ms。这是[给定列角色的条件证据](results/choice_column/layer.json)，不推断实际数据库边界。
