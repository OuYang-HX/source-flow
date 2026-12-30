# 单表 SQL 谓词的三值表

## 预登记模型

假设 PostgreSQL 18、UTF-8、内建整数和布尔运算符、`transform_null_equals=off`。只看单个手写 SELECT 的单一简单表。显式提供列身份和全部待查整数或 NULL 值，不查询数据库，不建立或推断真实表结构，不执行语句。对每个指定的列取值组合计算一个结果。分母是组合数，无法由此推断表内的实际行数或分布。

- 根据 [PostgreSQL 逻辑真值表](https://www.postgresql.org/docs/18/functions-logical.html)，SQL 的第三个结果记为 UNKNOWN。它在逻辑与、或、非运算中按三值真值表处理。[WHERE](https://www.postgresql.org/docs/18/queries-table-expressions.html#QUERIES-WHERE) 只保留结果为 TRUE 的点。
- [比较与空值](https://www.postgresql.org/docs/18/functions-comparison.html)规定普通比较遇到空值时结果为 UNKNOWN。显式判空与 `IS [NOT] DISTINCT FROM` 返回二值。`BETWEEN` 等价于包含端点的两次比较的合取。对布尔表达式支持 `IS [NOT] TRUE/FALSE/UNKNOWN`。
- [成员关系](https://www.postgresql.org/docs/18/functions-comparisons.html)中，存在相等项即为 TRUE。无相等项且出现未知比较时，IN 结果为 UNKNOWN。NOT IN 对完整三值结果取反，重复列表项不改变结果。
- 按 [PostgreSQL 的优先级](https://www.postgresql.org/docs/18/sql-syntax-lexical.html#SQL-PRECEDENCE)解释已确认的词元。限定整数及 NULL 标量比较，不把整数隐式转换为布尔值，不做字符串、排序规则、函数、自定义运算符或任意方言推断。

## 查询契约

`SqlPredicateContract(file, node, columns)` 绑定当前快照的完整 WHERE 子句、完整 WHERE 条件，或无 WHERE 时唯一布尔投影的值表达式。每个轴用谓词中一次准确的列标识符节点和非空元组给定。支持 1–4 列，列名按 PostgreSQL 标识符语义匹配，限定名用末尾列标识符定位。锚点必须恰好覆盖全部列，不允许重复名称或列域重复值。域成员为绝对值不超过 32767 的整数或 None。最多 256 个输入点。按提交的列顺序和各列值的原顺序取笛卡尔积，最后一列最快变化。重复读取同一列共享取值。

`describe(flow, file, node, unit, contract=...)` 返回 `kind=sql-predicate`。公开入口约定 `Inspector.assess(file, start, end, fact="sql_predicate", contract={"columns": [{"start": a, "end": b, "values": [2, None, 0]}]})`。节点和锚点均使用 UTF-8 半开范围。

- 完成时 `status=exact`，`complete=true`，`reasons=[]`。每个组合在 `trueBits`、`falseBits` 和 `unknownBits` 三个位串中的对应位恰有一位是 1。`counts` 给出三类点数，`trueWitness`、`falseWitness` 和 `unknownWitness` 给出各自首个完整输入向量，无该结果时为 null。WHERE 的 `passed` 等于 TRUE 点数。投影只返回真值，`passed=null`。列证据只含序号、锚点、整数类型和调用者给出的域。
- 所有输入结果都为 SQL UNKNOWN 时，仍完整返回 `verdict=always-unknown`。分析器未决使用 `status=unknown`、`verdict=unknown` 和非空原因，清空输入、结果和证据。保护项包括空列域、重复或缺失绑定、错误限定符、非布尔表达式、未支持的作用域及超预算。

## 独立评测

[冻结清单](sql_predicate.py)共 103 个不同的源码、选区和列域组合。63 个完整真值表中有 54 个混合、3 个恒真、1 个恒假、5 个恒 UNKNOWN。40 个保护项应未决。表内共 584 个组合，组合数不作为独立样本量。单列和双列表人工标明每点结果，三列与四列表使用公开三值表直接组合。生成器不依赖候选解析器，源位置由文本标记展开。清单 SHA-256 为 `b09b31600c40257e4056275dbc3f79ebce78154bf229eaae93c4953f7e3db614`，以键排序的紧凑 JSON 计算。

基线包摘要 `de993b1ec5f046837862b3aa646e25d1dedf6e8df427a013103db44d2aaeb55a`，在相同选区查询公开的 `sql_logic`。它针对 SQLite 常量投影，只登记可获得的标量结论，不能替代显式列域的真值表。独立模块和接入后的公开查询分别复核选区、全部列、位串、计数、首个见证和筛选数量。公开入口提前拒绝非法域时单列。缺失、解析拒绝、错位、错误确定和不稳定保留在分母。每项新建快照并原位复查，逆序在独立进程运行。初测和后续复核分别留档。

```sh
python -B -m evaluation.quality.sql_predicate freeze --out inventory.json
python -B -m evaluation.quality.sql_predicate baseline --out baseline.json
python -B -m evaluation.quality.sql_predicate module --out first.json
python -B -m evaluation.quality.sql_predicate module --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_sql_predicate.py
```

可将 `module` 切换为 `public` 单独核对已接入的公开契约。所有命令均拒绝覆盖已有结果。
## 首轮与独立复查

冻结清单和协议正文后，先运行基线，再实现 [独立模块](../../jstring/sql_predicate.py)。模块结果由内部适配器给出，使用既有快照的精确选区、作用域与列锚点。下表均为单核单进程每次 103 项的耗时合计，计入每项创建快照和首次查询。复查耗时只含再次访问相同快照。基线与模块依赖不同的查询入口，耗时只作量级参考。

| 查询 | 结果 | 首查合计 ms | 复查合计 ms |
| --- | --- | ---: | ---: |
| 旧版 sql_logic 正序 | 103 未决 | 56.502 | 1.139 |
| 旧版 sql_logic 逆序 | 103 未决 | 47.091 | 1.031 |
| 独立模块首次 | 63 完整吻合，40 未决符合预期 | 63.438 | 7.672 |
| 独立模块复核正序 | 同首次 | 65.032 | 8.529 |
| 独立模块复核逆序 | 同首次 | 63.676 | 7.705 |

三次独立模块查询的逐项响应完全一致，未发生错位、缺失、错误确定或异常。模块首次引擎摘要为 `b1ae3aeb967d9f01fb0055f6cf3c2b2da99ebfb1cea798c8deed835d10455e8e`，有序完整响应摘要为 `2e9889362d18c20857fd0de66209d1cff1572c9f27946031f843280962be9cb2`。额外复核 AND、OR 及整体取反在九种真值对上的结果，均与 PostgreSQL 三值表一致。额外检查与 [九项单元测试](../../tests/test_sql_predicate.py) 不增加冻结分母。公开入口集成后的测量需独立运行 `public`。

## 支持边界

- 采用 PostgreSQL 的逻辑运算优先级，支持整数的相等与顺序比较、判空、普通 BETWEEN、显式短列表 IN、三值逻辑及前述 IS 谓词。列引用按快照、可见限定符、大小写折叠和引号区分。未加引号的名称仅支持保守的 ASCII 子集，双引号名称按 UTF-8 字节比较。若语法树将独立双引号名称标为 literal，该位置无法充当 identifier 锚点。
- 整数常量接受至多五位十进制数字，可带正负号，绝对值不超过 32767。没有隐式整数转布尔、文本比较、排序规则、算术、函数、跨表、嵌套查询或方言选择。假定目标列均为调用者给定的内建可空 int4，投影列和表实际存在性由调用者保证。
- 每次按需查询只读一个文件，限制 16 KiB、1024 个树节点、语法深度 64、谓词树深度 24、256 个表达式词元和 64 项 IN 列表。所有位集合至多 256 位。未决结果不保留部分表或列域。完整结果包含调用者提供的域和见证值，不含 SQL 原文、列名、表名或从源码摘录的常量。
