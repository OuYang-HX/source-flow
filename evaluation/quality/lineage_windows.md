# SQL 投影内的窗口与聚合表达式

沿用 [0.110 的 SQLLineage 输入](public_lineage.md)与 [0.111 的同一评分器](lineage_delta.md)，只用之前登记的外层语句范围。没有执行 SQL。每条断言的答案是表和列的去重端点集合，要求集合完全相等。105 条全部到达。见[原始摘要](results/lineage_windows/checks.json)与[转换统计](lineage_windows.py)。

| 分组 | 原完全一致 | 现完全一致 | 不一致 | 未解 | 已解边 TP / FP / FN | 未解预期边 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 校准 80 | 47 | 55 | 3 | 22 | 103 / 3 / 5 | 39 |
| 留出 25 | 14 | 16 | 1 | 8 | 24 / 1 / 1 | 13 |
| 合计 105 | 61 | 71 | 4 | 30 | 127 / 4 / 6 | 52 |

0.111 给出答案的 62 条，其端点及状态全部不变。原来的 43 条未知中，10 条新答完全一致，3 条新答不一致。保留这 3 条新增差异。校准中两处涉及 `COUNT(*)`。此版只计具名列，星号没有指名某一列。原有无别名函数的分歧仍在。留出分歧只汇总数量。未解中 6 条有解析问题。Linux 一次求解耗时 98.34 ms，先前记录为 94.9 ms。已有的定位不再执行，单次计时无法区分实现差异与机器波动。

## 语义

`sql_lineage` 接受普通内联窗口，计入[窗口内分区和排序](https://www.postgresql.org/docs/18/tutorial-window.html)引用的列。聚合 `FILTER` 谓词另有显式读取，参见[值表达式](https://www.postgresql.org/docs/18/sql-expressions.html)。例如 `SUM(dye) FILTER (WHERE used) OVER (PARTITION BY page ORDER BY seq)` 会追踪 dye、used、page 和 seq。最外层的 WHERE 和 ORDER BY 不属于当前投影。允许固定字面量窗口界限，命名窗口、未知限定名与不确定的绑定保留未知。

常见[字符串连接](https://www.postgresql.org/docs/18/functions-string.html)、空值比较、[类型别名](https://www.postgresql.org/docs/18/datatype.html)和部分系统时间值也可以参与投影。显式别名优先，直接列或函数的名字可以穿过括号和类型转换，依据 [PostgreSQL 18 的列名推导](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/parser/parse_target.c)。仍限给定语法和普通绑定，不推断列的实际值、调用内部实现、查询返回的行数或所有方言的名字规则。输出 `sources` 为空不能推出恒定值。

用 `python -m evaluation.quality.lineage_windows` 离线复核。追加 `--fixtures 已固定的目录 --capture 新目录` 重新求解。
