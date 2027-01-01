# 在 PostgreSQL 投影中核对浮点误差

选中最外层完整的 `statement` 节点，分号在匹配范围之外。使用 `--match --facts argument_policy --queue argument-policy`。

```sql
WITH pigments AS (SELECT CAST(0.1 AS real) AS x)
SELECT x - x AS diff, x AS tint FROM pigments;
```

```json
{"model":"binary-error","selection":"columns","dialect":"postgresql","index":0,"format":"binary32","tolerance":"0"}
```

第 0 列两次读取同一个值。减法两边共用同一证据步骤，误差抵消，得到 `absent`。改选第 1 列，存储值偏大，零容差下得到 `present`。`tolerance` 改为 `"1e-6"` 后仍会报告方向，但误差在限内。

- 使用[相同的有理数对照](precision.md)，只沿所选列的依赖求值。显式 `real` 配 binary32，`double precision` 配 binary64。假定其他投影正常求值，且使用内置类型和运算符、统一精度及逐步就近舍入。只给定源码，无需接入数据库。
- PostgreSQL 的[十进制字面量](https://www.postgresql.org/docs/18/sql-syntax-lexical.html#SQL-SYNTAX-CONSTANTS-NUMERIC)可以属于 `numeric`。因此要求有[明确的转换](https://www.postgresql.org/docs/18/sql-expressions.html#SQL-SYNTAX-TYPE-CASTS)。不推测表结构、附加类型转换或[服务器浮点行为](https://www.postgresql.org/docs/18/datatype-numeric.html)。混合精度、查询截断、外表、歧义列和解析树无法确认结合次序的 `::` 均保留。
- 至多 8 个查询块、每块 8 列、2048 次表达式访问、深度 32、256 条运算证据。超限保留。

## 固定教学对照

[登记脚本](precision_sql_study.py)沿用[上批同一组表达式及分区](precision_plan.md)。两种格式各 28 条。执行 `python -m evaluation.quality.precision_sql_study --capture NEW`。

两端的 44 个常规判断与每步舍入方向都符合独立参考。校准和留出各有 12 个正例、10 个负例和 6 个保护项。合计误报 20 → 0、漏报 0 → 0，12 个未知全部保留。外层 56 → 36 条，112 个无标签内层候选全保留，总计 168 → 148 条。选中位置的非空上下文由 40185 降至 29323 字节。Linux 和 Windows 单次求解约 49 和 219 毫秒，另计筛选约 4 和 31 毫秒，均不含定位。单次耗时只作量级参考。该对照不增加独立算式数量或新的 CWE 编号。
