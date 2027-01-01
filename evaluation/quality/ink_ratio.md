# 从 SELECT 表达式回看过滤条件

在 `guarded_range` 中选择完整的整数投影。`column` 是一列非空 PostgreSQL int4 的列名。按 [SELECT 的逻辑语义](https://www.postgresql.org/docs/current/sql-select.html)，仅把 `WHERE` 结果为 TRUE 的键纳入观察。区分 SQL 三值逻辑中的 UNKNOWN 和工具无法解释的条件。前者与 FALSE 一样不通过，后者需要保留复核。

```sql
SELECT 18 / (i.x + 1) FROM inks AS i WHERE i.x <> -1
```

```json
{"selection":"divisor","column":"x","minParameter":-5,"maxParameter":5}
```

选中 `18 / (i.x + 1)`，11 个可能的整数中 10 个通过过滤。分母从 −4 到 6，中间缺少 0。`zero=0`，`firstZero=null`。去掉过滤后，`x=-1` 使分母为 0。除法与取余只追踪两个操作数，绝不执行目标 SQL 或求商。

* `selection="value"` 配合 `minAllowed` 和 `maxAllowed`，检查通过筛选的投影值。
* `selection="formula"` 配合 `scale` 和 `offset`，逐个区间比较结果是否符合期望一次式。
* `selection="divisor"` 检查最外层的 `/` 或 `%`。可选 `arithmetic="finite"` 以支持小域上的嵌套整数运算。
* 限单表、单投影和一个输入列。支持限定列、表别名、常量比较、区间、集合和布尔组合。没有键通过、出现未支持函数、多表或其他不能确认的结构时保留复核。这里统计可能的键，不能推断真实行数、查询计划或执行效果。

[PR 对照](../../tests/test_range_sql_projection.py)对相同的完整投影和来源表保留逐键对照。两侧都是可确认的单表单列投影、同位置选区唯一、从开头到 WHERE 之前的字节一致时，同行编辑过滤条件也能配对。已由正常行映射配对的项优先。重复候选和无法验证的输入保留待复核。

## 教学结果

[冻结计划](ink_ratio_plan.md) · [源卡](ink_ratio_cards.py) · [评分](results/ink_ratio/checks.json) · [分层](results/ink_ratio/layer.json)

[CWE-369](https://cwe.mitre.org/data/definitions/369.html) 的 SQL 教学练习由 20 张单表卡组成。校准与留出各 4 个零分母、4 个非零分母和 2 个保护项。16 个常规项与独立枚举一致，4 个保护项保持未知。开放规则共命中 71 处，额外 51 处未标注全部保留，故总队列 71 → 63。Linux 和 Windows 评分摘要一致。这个结果只适用于所选单表投影，不代表 SQL 全部除法场景。
