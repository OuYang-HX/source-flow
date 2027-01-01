# SQL 投影中的整数关系

`argument_relation` 也能从 SQL 最外层 SELECT 的完整函数调用出发，倒查显式输入列和中间投影。无需连接数据库或执行语句。

```sql
WITH items AS (SELECT x + 2 AS w FROM paper AS sheet(x,y))
SELECT brush(w, 5-w, 5) FROM items;
```

选择整个 `brush(w, 5-w, 5)`，按 `--match --facts argument_relation --queue argument-relation` 检视。窗口问题的契约示例如下。

```json
{"model":"window","minParameter":0,"maxParameter":3,"entry":"sheet","dialect":"postgresql","nulls":"excluded"}
```

`entry` 明确命名输入边界。调用者承诺这些列是给定范围内的非空整数。上例两次读 `w` 都到达同一个输入，故起点与数量之和恒为 5。若单看两个区间，可能把上界相加得到 8。实际行数、执行顺序、隐式类型转换或数据库函数含义不在结论内。

`index`、`window`、`storage`、`linear`、`multiaffine` 和 [`tail`](pen_tail.md) 共享相同的整数求解器。SQL 使用普通未加引号的名字，每层单个来源，允许有序 CTE 与派生表，最多 8 个投影块和 8 个声明输入列。来源不唯一、未知运算或缺少明确的非空输入约定时不能据此暂缓。

## [同题对照](pen_sql_plan.md)

将前一组 32 道绘图题搬到 SQL。规则命中 32 个位置，24 个常规判断和位置证据符合手工标签，8 个保护位置保持未知。队列从 32 减至 20。保留的 12 个常规问题中 9 个位置不足，3 个需求为负。后者单列。只增加一个有条件的语言单元，未新增编号或独立题目。

[Linux 记录](results/pen_sql/checks.json)复用同一组命中后，求解约 30 ms，队列编码约 3 ms。先前独立定位约 65 ms。Windows 单独定位约 509 ms，求解约 134 ms，队列编码约 21 ms。两端计分摘要相同。时间均来自小批次单轮观察。[核对脚本](pen_sql_study.py)及[规则](results/pen_sql/positions.yml)可供复现。
