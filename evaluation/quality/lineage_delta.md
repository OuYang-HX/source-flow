# 0.111 按列名穿过通配投影

完整列头已知时，`sql_lineage` 按源码顺序展开星号。物理表列头未知时，允许外层点名读取穿过单来源、单通配项，保留物理表的源码位置与实际引用位置。整表星号、给未知列按位置换名、混入其他未知列，仍需目录信息。示例 `WITH p AS (SELECT * FROM ink) SELECT p.red FROM p` 可追到 `ink` 的 `red`。外层改成 `SELECT *` 就无法确认输出宽度。

还支持两段式表名、带括号的 UNION 分支、DISTINCT 和部分[标量子查询](https://www.postgresql.org/docs/18/sql-expressions.html#SQL-SYNTAX-SCALAR-SUBQUERIES)。无 FROM 的单表达式继承外层作用域。带 FROM 时限单列、无分组的普通 MIN、MAX、SUM、AVG 或 COUNT 聚合，外层有来源时内部字段须显式限定，避免猜测跨层同名列。条件是 PostgreSQL 的普通标量与内置聚合语义，过滤和行数影响仍不在问题范围。延迟分析保留 CTE 定义当时可见的名字。范围与预算沿用[首版说明](public_lineage.md)。

## 复用定位结果

[登记的复核脚本](https://github.com/OuYang-HX/source-flow/blob/08212f70d91b93f9d37c470e5cb5238d8394a86b/evaluation/quality/lineage_delta.py)使用同一文件摘要、105 个输入、原始字节范围、标签、分组和评分。未重跑定位。依赖校准组的未解语法类别做开发，留出组只读汇总，这是重复评估，不是新留出集。

| 分组 | 集合一致，旧 → 新 | 新版有误 | 未知，旧 → 新 | 新版 TP / FP / FN | 新版未解边 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 校准 80 | 36 → 47 | 1 | 44 → 32 | 79 / 2 / 2 | 66 |
| 留出 25 | 11 → 14 | 0 | 14 → 11 | 20 / 0 / 0 | 18 |
| 全部 105 | 47 → 61 | 1 | 58 → 43 | 99 / 2 / 2 | 84 |

原先 47 个精确集合都保留。新增 15 个已解集合中有 1 个错误，给出 2 个多余端点并漏掉 2 个预期端点。校准复核表明该处无别名函数调用的标签约定不同。工具依 [PostgreSQL 的默认列名](https://www.postgresql.org/docs/18/queries-select-lists.html)取函数名，上游标签摘要和整个调用表达式一致。保留原分数与 SQL 语义，不为对齐该标签调整行为。没有给定目标列的 INSERT 仅提供逻辑列名。

Linux 单次同口径求解由 89.3 ms 至 94.9 ms（+6.3%），旧定位耗时 69.6 ms 在复核时省去。这是小样本的单次耗时，不能排除性能退步。未解 84 条预期边照常保留，其中包含解析失败。结果与真实项目问题率无直接对应关系。

离线重算 `python -m evaluation.quality.lineage_delta`。原样采集使用 `python -m evaluation.quality.lineage_delta --fixtures DIR --capture NEW_DIR`，素材同[首版](public_lineage.md)。仅存答案摘要，位置来自首版记录。
