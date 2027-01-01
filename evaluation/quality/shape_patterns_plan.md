# 有界名称与文本判定

在更改求解器前冻结[搜索语义的小型测试](../../tests/test_schema_patterns.py)。匹配范围取 [ECMA-262 正则语义](https://tc39.es/ecma262/multipage/text-processing.html#sec-patterns)中可由当前有界自动机实现的无标志、Unicode 子集。拒绝无法判定的表达式。字段可以同时命中多个约束，明确区分本层额外属性和跨分支尚未检查的属性。报告不输出原始表达式或字符串。

沿用[上一批对照](shape_coverage_plan.md)和[其 Linux 基线](results/shape_coverage/public.json)。保持两种语言、46 个文件、1300 个断言及原 300 个教学位置的顺序、标签和评分。保留失败候选，单独报告新增正确、退步、未知与队列变化。
