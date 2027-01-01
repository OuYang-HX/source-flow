# 从 SQL 输出列倒查指定输入列

用 ast-grep 定位 [`statement`](results/column_pass/columns.yml)。给出最外层完整语句的位置。选择 `argument_dependency` 和 `selection: columns`，选中位按书写顺序从最低位开始。下面的例子采用 PostgreSQL 的[非递归 WITH](https://www.postgresql.org/docs/current/queries-with.html)和[列别名规则](https://www.postgresql.org/docs/current/queries-table-expressions.html#QUERIES-TABLE-ALIASES)。

```sql
WITH palette (ink, rim, size) AS (SELECT a, b, c FROM samples),
     sheet (tone, width) AS (SELECT p.rim, p.size + p.ink FROM palette AS p)
SELECT tone, width FROM sheet;
```

```json
{"entry":"palette","selection":"columns","inputMask":1,"outputMask":3}
```

`dependencies` 为 `[2,5]`。第一列来自 rim，第二列由 size 和 ink 组成。只关心第一列时令 `outputMask` 为 1，此时没有到 ink 的结构路径。也可以在 `FROM samples AS palette(ink,rim,size)` 处声明输入。输入边界之前的来源不再展开。

只绑定简单未加引号的名称、显式输入列、非递归 CTE、单一来源的派生表、整数常量和部分算术。先按层建立列头，按需倒查选中值，报告中保留列定义与引用位置。支持一次最多八个查询块、每层八列、96 个图节点、128 条边。星号、同名歧义、未知函数、无声明的来源、连接或过滤等不据此排除。只回答值表达式有没有结构路径，不判断返回行数、隐式转换、权限或物理表的真实结构。无需连接数据库。

## 课堂运行记录

[36 条手标题](column_pass_cases.md)按发给同学的卡片、课堂日志、擦除个人练习色三种用途单独计数，与 [201 和 532](entry_slots.md)、[212](cell_flow.md) 的条件问题对应。SQL 本身不证明调用方真的发送、记录或清除了某个值。

ast-grep 共命中 66 处，外层 36 处全部到达，30 处嵌套命中无独立标注。常规 24 项中，20 项位置及依赖位正确、4 项未知、确定答案错误 0。12 个保护项均未知。待审 36 → 26，误留负例 12 → 2。正例误排除 0，其中 2 个正例依靠未知保留。

| 分组 | 常规正确 | 常规未知 | 保护保留 | 待审 |
|---|---:|---:|---:|---:|
| 校准 | 12 | 0 | 6 | 12/18 |
| 留出 | 8 | 4 | 6 | 14/18 |

四项未知在卡片和日志中各两项。没有根据留出源码改写规则，目录在对应格保留未知与误留计数。Linux 单轮定位 63.0 ms、审查 58.8 ms，普通与筛选页面生成 1.2 和 26.4 ms，含空页字节数 23,593 → 22,944。用 `python -m evaluation.quality.column_pass_study` 复核[原始结果](results/column_pass/checks.json)。
