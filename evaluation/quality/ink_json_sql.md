# SQL 条件投影的 JSON 文本检查

[合并报告](ink_json.md)中的 SQL 栏独立使用[投影规则](results/ink_json_sql/positions.yml)。
按 PostgreSQL 的 searched CASE 顺序检查各项布尔输入得到的完整文本。
调用方须明确排除 NULL。对其他方言、外部表数据或未知的输入域不作推断。

[记录](results/ink_json_sql/checks.json)包含 50 个投影。40 个常规问题符合手工标注，10 个保护问题保留未知。
[分项证据](results/ink_json_sql/layer.json)与[调用实参](ink_json_fixed.md)分别入账。
[复现方案](ink_json_plan.md)列出共用的题卡与计分方法。
