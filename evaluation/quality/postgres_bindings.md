# PostgreSQL 投影中的列绑定

```python
from jstring import Inspector, Request

src = b'SELECT tone, a.tone FROM ink a LEFT JOIN wash b USING(tone)'
options = dict(dialect="postgresql", sources="bindings")
req = Request("Drawing.sql",0,len(src),"sql_output_segments",options)
decision = Inspector({"Drawing.sql":src}).decide(req)
fact = decision.answer["facts"]["sql_output_segments"]
assert [len(c["sources"]) for c in fact["outputs"]] == [2,1]
```

按照 [JOIN USING](https://www.postgresql.org/docs/18/queries-table-expressions.html)，第一列是两侧共同形成的列头，列绑定按两侧分别给出。外连接的某一侧可以没有匹配行。第二列的限定名称只引用左侧。`mergedColumns` 记录合并键及来源子句的字节位置。支持单个二元 USING 连接，拒绝重复键、已知缺列、未限定的合并星号以及多重合并。物理表结构仍需调用方保证有效。

- 支持[带双引号的列标识符](https://www.postgresql.org/docs/18/sql-syntax-lexical.html)及常规关系名。显式 `AS` 后的[输出标签](https://www.postgresql.org/docs/18/queries-select-lists.html)可与关键字同名，字段解析仍遵守原有限制。对 date、boolean 等内置类型转换，追踪其操作数。
- 对原始语法树无法解析的单条 `INSERT INTO … (WITH … SELECT …)` 和 `CREATE TABLE … AS (WITH … SELECT …)`，`Inspector.decide` 与 `assess` 可使用独立的解析视图。重新核对外层头部、左右括号、内部查询的首末记号及完整语句，只把这一对括号换成等长空白。`queryParentheses` 记录原始位置。未补齐缺失的记号，片段不可越界，原始文件仍保留其解析错误。其他查询和需要完整原树的 PR 流程不使用这棵树。
- 共享原有 SQL 片段上限，单文件 32 KiB，每个快照最多 16 份候选，另缓存最多 4 个括号视图。4096 个记号和 48 层括号以内。常规绑定继承[输出段](projection_segments.md)的范围和工作预算。

## 结果

复用 [SQLLineage 原始区间和评分](public_lineage.md)。按[预先登记](postgres_bindings_plan.md)的列端点口径回放，原查询保持逐题一致。新选项新增 5 道完全一致，原先已答的 94 道端点未变。未改变 6 个已有分歧。

| 组 | 一致 | 分歧 | 未知 | 已答边 TP / FP / FN | 仍未决的预期边 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 校准 80 | 72 | 5 | 3 | 136 / 5 / 5 | 6 |
| 留出 25 | 21 | 1 | 3 | 32 / 1 / 1 | 5 |
| 合计 105 | 93 | 6 | 6 | 168 / 6 / 6 | 11 |

仍未决的 6 条包括 3 条无连接条件的普通 JOIN、一条选区在语句中途结束、被别名遮蔽的原表名和两臂列数不同的 UNION。手写题单列，常规题 22 条符合，保护题 12 条全部保留。Linux 单轮交错执行，原查询累计 23.0 ms，列绑定累计 21.1 ms，仅作开销参考。运行 `python -m evaluation.quality.postgres_bindings_study` 核对[归档](results/postgres_bindings/)。
