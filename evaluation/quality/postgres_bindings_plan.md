# PostgreSQL 列绑定的回归范围

在 `sql_output_segments` 请求上显式加入 `{"dialect":"postgresql","sources":"bindings"}`。保留 [0.147](projection_segments.md) 默认行为及首份 [SQLLineage](public_lineage.md) 的位置、输入、80 与 25 分组、端点提取与评分。对同一批 105 条交错请求两种模式，原模式逐项回读。使用列端点口径，不将 COUNT 的行集另计为列。较早的讨论已涉及未决题面，本次不把这些题视为盲测。

投影中的[双引号列名](https://www.postgresql.org/docs/18/sql-syntax-lexical.html)保留大小写，单引号仍是字符串。对普通内置类型转换只读取源表达式。按[连接列规则](https://www.postgresql.org/docs/18/queries-table-expressions.html)理解 USING，以两侧声明的共同列作为未限定合并列的结构来源。即使在外连接中，也不据此断言匹配成功或某次输出使用两侧的值。限定名称仍指向各自一侧。没有完整列头时不展开合并星号。对 [INSERT](https://www.postgresql.org/docs/18/sql-insert.html) 和 [CREATE TABLE AS](https://www.postgresql.org/docs/18/sql-createtableas.html) 的单层括号查询仅在保留字节位置与原选区的条件下使用独立解析视图。无连接条件的普通 JOIN、被别名隐藏的原表名和列数不同的 [UNION](https://www.postgresql.org/docs/18/sql-select.html) 不自动修复。

[题目与统计](postgres_bindings_study.py)的手写组各 11 道常规题、6 个保护项。常规题逐项比对物理列来源，保护项须维持未知。辅助题单列，不加到公开断言或 CWE 计分。
