# SQLFluff 比较表达式盲测

## 固定来源和范围

选用 [SQLFluff 3.4.2](https://github.com/sqlfluff/sqlfluff/releases/tag/3.4.2) 的 [ST10 规则](https://docs.sqlfluff.com/en/3.4.2/reference/rules.html#rule-ST10)。固定提交 `5f6d8626c8c13537866ec476e82bb9781afb32ac`。单独准备以下两个原始文件，保持原始行尾。仓内不附上游文本、逐例标签和盲查输入。

| 文件 | SHA-256 |
| --- | --- |
| [ST10.yml](https://github.com/sqlfluff/sqlfluff/blob/5f6d8626c8c13537866ec476e82bb9781afb32ac/test/fixtures/rules/std_rule_cases/ST10.yml) | `9bde163c8161c3c8ba226a76cc115862de99c9165ab5a04f32f40fc0a2203af0` |
| [LICENSE.md，MIT](https://github.com/sqlfluff/sqlfluff/blob/5f6d8626c8c13537866ec476e82bb9781afb32ac/LICENSE.md) | `74be6306100baa19b0bada4ee1f61156223a2424cb690a5e3ea1d7301043bc64` |

保留单个官方规则文件的全部 142 行和 20 条独立 SQL。每行记作规则头、示例头、标签、注释、配置、空白或 SQL。按原文件的 YAML 字面块去除统一缩进，保留内部空行和结尾换行。只接受该文件的有限格式，不加载 YAML 对象、不解析配置、不渲染模板、不运行 SQL 或上游工具。SQLite、数据库服务与外部表结构均无需提供。

[清单工具](public_sql_lint.py)在读取候选前生成两份独立文件。标签清单按原始物理行保存官方整例标签、表达式坐标、保护原因及可复核摘要。无标签查询仅含原始 SQL、`subject.sql`、选择范围和按内容生成的标识符。按标识符排序，不将例名、上游标签、独立真值或夹具行号传入候选。输入保留在隔离评测目录，不能用作后续实现开发材料。

| 冻结项 | SHA-256 |
| --- | --- |
| 带标签清单 | `581b015f81328ba7e9717e2b0e67695cf0e5f4c278780b0f40c331899ff20bdd` |
| 匿名查询 | `9def4d49b0d6a3f8ef9d3ba9df76e830422d7a74783b3b14a4485e30034265e5` |

摘要按键排序的紧凑 JSON 计算。20 例共有 29 个符号比较位置，按表达式字节去重为 25 种。原位计数保留重复上下文。没有目标比较的位置另记整例未对齐。冻结环境采用 Tree-sitter 0.25.2 和 tree-sitter-sql 0.3.13。语法变化使清单摘要不同会终止评分。

## 两个独立分母

**位置**按 `=`、`<>`、`!=`、`<`、`<=`、`>`、`>=` 七种关系运算登记。先按受限词法拆分，排除引号内的符号，从运算符两侧沿平衡括号找到完整操作数与比较范围。另用 Tree-sitter 对照二元比较、运算符和两个操作数的精确区间。语法树报错、配置未渲染或无法对齐均保留原查询并归入保护，不用恢复语法树推断真值。

在这些封闭例子中，独立位置标签依据左右操作数的词元序列，忽略空白，保留其他字节。位置只检验语法同形，不能由此推出查询运行结果、列值约束、实际等价或恒真。特别是 SQL 的 NULL 可能使同形比较产生未知值。这一层与查询求值和索引数量评测分开。

**整例**沿用官方 `fail_str` 与 `pass_str` 两类标签。上游没有逐位置警告坐标。主投影固定为存在任一可对齐的无附加条件、完整且证据齐全的 `same` 即提示。只有存在可查位置且所有位置都无条件确认为 `different` 时才投影为静默。其余归为无目标或未决。部分位置未决而仍有完整提示时保留未决数量。该投影只比较与上游诊断的一致性。上游的常量比较范围和豁免会产生合理差异，整例一致率不能当作位置语义准确率。

## 证据与复核

每个位置独立创建源码快照，用 `Inspector.at(file, start, end, facts="comparands")` 重查两次。要求公开选择的文件、语言、行及 UTF-8 半开区间精确一致。事实必须为 `kind=comparison-operands`，确定答案要求 `complete=true`、`reasons=[]`、`status=same|different`、实际运算符和两侧证据的文件、行、半开区间全部吻合。事实本身若也含位置，必须与选区相符。非空 `assumptions` 单列。保护项只有明确不完整、带原因、无操作数结论的 `unknown` 才计为按预期回退。

保留错位、异常、缺答、无事实、未决、重复不稳定、重复提交和额外答案。任何此类情况均不能抵扣已有退化。不同版本比较时要求相同冻结清单，按示例和位置分别列出变化，保留原先吻合或正确回退后失去的每项。原序、逆序预测按标识符还原后核对完整答案摘要和评分摘要。首轮答案与后续复测分别保存，命令拒绝覆盖已有输出。

```sh
python -B -m unittest discover -s tests -p test_quality_public_sql_lint.py
python -B -m evaluation.quality.public_sql_lint freeze --fixture fixture --out manifest.json --queries queries.json
python -B -m evaluation.quality.public_sql_lint predict --queries queries.json --engine-sha256 "$ENGINE" --out first.json
python -B -m evaluation.quality.public_sql_lint predict --queries queries.json --engine-sha256 "$ENGINE" --reverse --out reverse.json
python -B -m evaluation.quality.public_sql_lint score --fixture fixture --answers first.json --out first-score.json
python -B -m evaluation.quality.public_sql_lint score --fixture fixture --answers reverse.json --baseline first-score.json --out reverse-score.json
```

`ENGINE` 使用 [engine_digest](public_python_bindings.py) 对候选包计算，预测前后各校验一次。[7 组离线单测](../../tests/test_quality_public_sql_lint.py)使用自写 SQL 和模拟回答，覆盖匿名化、位置、标签投影、缺答、保护、回归和摘要校验。
