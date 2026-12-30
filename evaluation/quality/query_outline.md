# SQL 外层 SELECT 的有限结构投影

`query_outline` 只回答一次精确选中的顶层 SELECT 在当前层直接出现了哪些关系、显式 JOIN 和直接子查询。所有输入均为普通绘图、尺寸或颜色的手写教学文本。只使用现有语法树，不执行 SQL，不打开任何数据库，不推断表结构或业务含义。

## 预登记的范围

- 选区覆盖完整顶层 statement 的字节区间，不含前后注释或结尾的分号。没有 FROM 时，最内层同跨度节点可能是 select，此时须核对它恰与其 statement 父节点同跨度。多语句文件可选一条。选中程序整体、子句、子查询、列或不完整字节区间均退让。
- 输出 `kind="query-outline"`、`scope="outer-select"`、行号和 UTF-8 半开字节区间。成功时 relations、joins、nested 各组依源码顺序排列，counts 给出三个列表的确切长度。各项只含位置、语法种类以及 JOIN 的 natural、condition 属性。关系区间包含别名，直接派生表同时有关系位置和子查询位置，分别计入各自列表。
- 外层表达式中的直接子查询按语法节点识别，包括选择项、函数实参、FROM、连接条件、WHERE、分组、HAVING 和排序。发现直接子查询时只核对其根是 SELECT 查询，记录包含括号的区间，在这里停止下探。其内部投影、连接、关系和更深子查询均无断言。标识符、注释和字面量文本不进入结论。
- 只接受结构能确证的普通外层选择、显式连接和关系。外层 CTE、集合操作、所选范围中的复杂来源、无法区分的语法层次、直接子查询根为集合操作以及语法错误都应保守退让。错误或超预算返回 complete=false、非空 reasons、counts=null 及三个空列表。无精确节点时沿用 Inspector 的未决格式。
- 复用 query_shape 的逐子节点预算 4096，包含标点和注释。外层最大深度 64，关系、连接与直接子查询合计最多 128 条输出。每个直接子查询只是一条位置记录，不构造其子块。原 syntax 的完整递归树、32 个查询块和其他工作量限制保持不变。两种查询均独立按需调用。

## 独立参考和对照

[评测脚本](query_outline.py)通过显式标记构造查询和预期位置。去掉标记时在 UTF-8 字节流上直接计算行和范围，不以分析结果决定标签。语法预检在首次测量前完成。一个末尾注释被放在语句范围外，保留为不精确选区对照，另有注释位于语句内的正侧。

- 104 个主选区中，74 个预期有完整结论。另 30 个分别为 11 个位置保护、6 个范围保护、5 个语法错误、4 个输出上限、2 个工作量上限和 2 个深度上限。
- 容量对照覆盖三类输出合计恰好 128 和超过 128。同一树形的 1,364 个纯数字选择项在 statement 下有 4,094 条子边，插入两个或三个直接注释分别达到 4,096 和 4,097。深度边界包含 64 和 65。另有不需要进入的子查询投影树、嵌套内部查询，以及外层压力的成对比较。
- 完整项必须逐字节匹配所选语句、每条关系、每个显式 JOIN 及其类型和条件、每条直接子查询和所有计数。错误确定、位置不符、证据缺失、未确认及保护退让分开保留。原 syntax 只核对共有字段，不要求旧入口在新契约的错误选区上退让。正反序均做即时复查。
- 附加比较只取已登记 semantic_exercises 的两处第 1049 项压力输入，保持原有字节区间、题面和判定。复核第一关系、显式 JOIN 和直接子查询三个位置列表。这里没有证明子查询内部没有其他查询，不能据此改判旧版的完整递归语义，也不新增任何课堂政策计分。
- 输入清单 SHA-256 为 `3ef9b8cba2b367910d0247107c2fc76b8790bc3fbd7c5c18a9d4155cc8ff5447`，人工标签为 `584dc0dee0e8c7a5ed6dfb0781e6d58cb8737af827dff743feef2ab6965a7bab`，均采用 UTF-8 键排序紧凑 JSON。

## 接口和复算

建议在独立按需入口传入 `jstring.query_outline.describe(flow, file, node, unit)`，不需要数据流实例。调度前可在精确节点上用同一签名直接取样。公开入口接入后脚本优先选择 `Inspector.at(file, start, end, facts="query_outline")`。已有 syntax 查询不依赖新模块。

```sh
python -B -m evaluation.quality.query_outline
python -B -m evaluation.quality.query_outline --mode syntax --engine "$DIGEST" --out baseline.json
python -B -m evaluation.quality.query_outline --mode query_outline --engine "$DIGEST" --out outer.json
python -B -m evaluation.quality.query_outline --rescore outer.json
python -B -m unittest discover -s tests -p test_query_outline.py
```

重采时请使用相应引擎的 SHA-256，反序用 `--reverse` 并另取文件名。复算可读取原始 JSON 或无损 gzip。时间字段按纳秒记录视图构造、选区首查及立即复查，取最近秩分位数。
