# SQL 输出表达式与未知宽度

[预先登记](projection_segments_plan.md) · [独立题目](projection_segment_cases.py) · [统计](results/projection_segments/checks.json) · [预热计时](results/projection_segments/warm.json)

选中单条完整外层语句，使用 `sql_output_segments`。保留原先 `sql_lineage` 对具名列和完整列头的要求。两者使用同一套语法检查和来源图。此项只读源码，没有连接数据库。

```sql
WITH p AS (SELECT red AS hue FROM ink)
SELECT p.*, t.*, t.mix * 2, COUNT(*) OVER () AS n
FROM p, studio.paper t
```

按照源文件顺序，得到具名列 hue、studio.paper 未知宽度的一组列、一个没有别名的表达式和具名列 n。对照 [PostgreSQL 的选择列表](https://www.postgresql.org/docs/18/queries-select-lists.html)。输出的 `widthKnown` 为假。不会用段数推算物理列数，也不把算术乘号算成星号投影。

- `outputs[i].kind` 是 `named`、`expression` 或 `wildcard`。标签用源码位置表示。表达式位置只作标识，不能推断服务器生成的列名。物理星号的 `sources` 含表和星号的位置。`COUNT(*)` 属于另一类[行集来源](row_lineage.md)。
- 允许通过公用表表达式和派生表整体传递混合列头。按名字读取混合列头、为未知宽度指定目标列或按序合并集合运算，均保留未知。只在有效绑定的假设下，从完整列头或唯一剩余的物理表解析未限定列名。
- 支持普通 [CREATE TABLE AS](https://www.postgresql.org/docs/18/sql-createtableas.html) 的目标和查询投影。对有 FROM 的[标量子查询](https://www.postgresql.org/docs/18/sql-expressions.html#SQL-SYNTAX-SCALAR-SUBQUERIES)，假定未限定列在内部绑定且至多返回一行。不能验证基数、关联子查询或真实表结构。不支持的语法和名称关系继续保留复核。
- 最多 8 个查询块、每块 8 个输入关系、32 个输出段、256 个表达式节点和 256 个输出来源预算。只发布位置，不附源码内容。

## 固定 SQLLineage 断言

每条均复用[原始登记](public_lineage.md)的外层选区。下表沿用整组端点相等评分。没有给出结果时，未复核的预期边另列。严格查询的 105 项状态和端点均与原始归档相同。

| 新问题 | 输入 | 完全一致 | 不一致 | 未知 | 已答边 TP / FP / FN | 未解边 |
|---|---:|---:|---:|---:|---|---:|
| 校准 | 80 | 69 | 5 | 6 | 132 / 5 / 5 | 10 |
| 留出 | 25 | 19 | 1 | 5 | 30 / 1 / 1 | 7 |
| 合计 | 105 | 88 | 6 | 11 | 162 / 6 / 6 | 17 |

原计分为 71 / 4 / 30。先前已解的 75 条端点全部保留。新增 17 条完全一致和 2 条不一致。后两条在校准组，都是在派生表或公用表表达式内同时投影一个具名列与星号，上游只登记星号。本题保留两段，新增两个多报端点。11 条未知中 6 条有解析问题，5 条超出当前支持范围。另按原先加入 COUNT 行集星号的读法为 89 / 5 / 11，边数为 163 / 7 / 5。两种口径独立保留。

独立教学题共 38 道，两组分别有 13 个完整答案和 6 个保护项，全部符合预先标注。没有把教学题与公开断言混合。

一次 Linux 交替测量中严格查询先执行，共 97.1 ms，新查询为 20.2 ms，包含首次加载。用独立小查询预热两种接口再交换顺序，严格模式为 20.1 和 17.6 ms，新模式为 18.8 和 18.6 ms。每轮 105 条，包含答案提取，均与归档逐项相同。不能用首次加载差异推断速度提升。

运行 `python -m evaluation.quality.projection_segments` 可离线核对。传入 `--fixtures 目录 --capture 新目录` 可重新测量。`python -m evaluation.quality.segment_timing 目录` 只额外检查预热计时。
