# 显式计数星号的来源

[上次对照](lineage_windows.md)的校准组里，具名列来源不能表达对行集的读取。因此在没有改变 `sources` 的情况下给 `sql_lineage` 的每个相关输出新增可选 `rowSets` 字段。每条含 `kind=count-all`、星号的源码区间 `site` 和对应输入表的区间列表 `tables`。

例如 `SELECT COUNT(*) FILTER (WHERE visible) AS n FROM sketch`，具名列来源是 sketch 的 visible，行集来自 sketch。`SELECT COUNT(*)` 有星号位置，当前查询块没有读表。`SELECT 1` 两者都没有。`COUNT(v)` 仍只记录显式列。这里仅跟踪[计数星号](https://www.postgresql.org/docs/18/functions-aggregate.html)和当前查询块的 FROM 输入，不能据此推出其他表达式的完整行依赖或输出值。

沿查询块分别保存行来源。连接的两个输入都保留，即使只投影一侧的列。派生表、公用表表达式与 UNION 传递各层基础表。一个表的两次直接书写有各自的源码区间。重复引用同一计数表达式时只记一次。没有展开 `SELECT *` 的列头，也没有自行推断表结构。

## 固定输入的两种读法

[预先登记的补充解释](row_lineage_plan.md)受 0.131 校准结果启发。105 个断言的[原列级答案](results/row_lineage/answers.json)和求解状态没有变化。额外两处有显式星号。两种读法都对完整输入评分。

| 口径 | 完全一致 | 不一致 | 未解 | 已解边 TP / FP / FN | 未解预期边 |
| --- | ---: | ---: | ---: | --- | ---: |
| 原具名列 | 71 | 4 | 30 | 127 / 4 / 6 | 52 |
| 补充星号端点 | 72 | 3 | 30 | 128 / 5 / 5 | 52 |

补充口径在校准组多一个完整匹配，错误边同时也增加一条。留出组两种口径均为 16 一致、1 不一致、8 未解。没有按单条结果选择口径。Linux 单次求解与两类端点提取合计 96.77 ms，未重跑定位。运行 `python -m evaluation.quality.row_lineage` 可离线复算[两套计分](results/row_lineage/checks.json)。追加 `--fixtures 原始文件目录 --capture 新目录` 可重新求解。
