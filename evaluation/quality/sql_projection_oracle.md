# PostgreSQL 投影引用的独立课堂评测

## 语义和范围

使用 [PostgreSQL 17 SELECT](https://www.postgresql.org/docs/17/sql-select.html#SQL-SELECT-GROUPBY) 定义的投影、分组和排序。序号从 1 开始，按当前查询块输出顺序解释。名称既能匹配输入列又能匹配输出别名时，分组优先使用输入，排序优先使用输出。只有独立的输出名称才可作别名引用，详见[排序规则](https://www.postgresql.org/docs/17/queries-order.html)。[标识符规则](https://www.postgresql.org/docs/17/sql-syntax-lexical.html#SQL-SYNTAX-IDENTIFIERS)区分带引号的名称和普通名称。

[课堂生成器](sql_projection_oracle.py)只生成展示用整数、简单列、分组和排序。每个查询保存为单个 `subject.sql` 快照，允许多个语句或局部子查询。投影序号由独立手工标记指明。生成时累加文本字节计算范围，不用解析器输出猜测预期。输入只作 UTF-8 文本使用，不连接数据库、不编译或执行任何 SQL。保护组保留不能唯一指向显式输出项的输入，包括未提供表结构、非独立引用、重复名称、无效序号和语义上无效的请求。保护不等同于 SQL 语法错误。

## 冻结的两个分母

先保留原始组的 44 个快照、65 个位置。独立 Tree-sitter 语法核对发现部分省略来源的合法语句没有可对齐节点。查询任何引擎之前，为所有带分组或排序且省略来源的查询块另造一组显式单行来源变体。规则一致地应用于相关查询块，包括兄弟语句和嵌套块。原始组的文本、位置和标签均按原摘要回读，未作代换。配对组的目标投影序号和保护条件不变。两组分开报告，不合并计算独立样本量。

| 组 | 快照 | 位置 | 排序 / 分组 | 序号 / 别名 / 保护 | 快照解析报错 | 位置未精确对齐 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `original` | 44 | 65 | 45 / 20 | 20 / 27 / 18 | 23 | 23 |
| `explicit` | 23 | 35 | 25 / 10 | 11 / 18 / 6 | 2 | 1 |

语法核对用 Tree-sitter 0.25.2 和 tree-sitter-sql 0.3.13。保留语法错误、选中范围错位和预期投影无法对齐的观察，均不改变预期答案。清单和匿名查询只对按键排序的紧凑 JSON 计算 SHA-256，语法观察单列。匿名查询只携带内容标识、SQL、文件名和范围，不向引擎传递组名、题名、目标或保护类别。

| 组 | 带标签清单 SHA-256 | 匿名查询 SHA-256 |
| --- | --- | --- |
| `original` | `5c5188a95ed08d48c7cbca3d716b71d45d567d3e7019003d793b97b987b815fe` | `c82aa45d704b0e206ce48f16991dfb6f00eef86f78f65ff47f437365b4acca4a` |
| `explicit` | `753af359c808cfd22e2459339965724826722454c23d0841dd5ed5c713216b7e` | `cdddff272d5fbc15673432448feb716d9586b61058e2f5413cdf77e5899b853e` |

## 评分

用 `Inspector.at(file, start, end, facts="sql_projection")` 选择单个字面量或标识符。带引号的标识符包括引号，排序方向和空值顺序均不属于选区。意图回指的目标为当前查询块的完整投影项，包含显式别名，不包含分隔逗号与外围空白。行号从 1 开始，字节范围使用 UTF-8 半开区间。每个位置单独建快照、同位置重查。预测和评分分离。

完整命中要求选区的文件、语言、行和字节范围一致，事实的 `byteOffset` 一致，`complete=true`，`reasons=[]`。逐项核对 `clause=group|order`、`via=ordinal|alias`、正整数 `ordinal` 和 `projection={file,line,byteOffset}`。明确不完整、原因非空且无目标时，保护项记为按预期回退，原本可定位的项记为未决。错链、越界判定、位置错误、缺失、重复、额外答案、接口异常和结果不稳定均另记。输出摘要按内容标识排序后核对。

基线固定为 `cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0`。按完全相同的选区独立查询 `syntax` 和 `sql_logic`。保留完整公开响应，区分未完成、仅有上下文和直接引用证据。仅给出语法概览的答案不能折算成投影链接。初次创建与查询、同快照复查各自累计计时。独立逆序重复。

```sh
python -B -m unittest discover -s tests -p test_quality_sql_projection_oracle.py
python -B -m evaluation.quality.sql_projection_oracle freeze --cohort "$COHORT" --queries queries.json --out inventory.json
python -B -m evaluation.quality.sql_projection_oracle predict --cohort "$COHORT" --queries queries.json --engine-sha256 "$ENGINE" --fact "$FACT" --out first.json
python -B -m evaluation.quality.sql_projection_oracle predict --cohort "$COHORT" --queries queries.json --engine-sha256 "$ENGINE" --fact "$FACT" --reverse --out reverse.json
python -B -m evaluation.quality.sql_projection_oracle score --cohort "$COHORT" --answers first.json --out first-score.json
python -B -m evaluation.quality.sql_projection_oracle score --cohort "$COHORT" --answers reverse.json --out reverse-score.json
```

`COHORT` 取 `original`、`explicit`，`FACT` 取 `syntax`、`sql_logic` 或 `sql_projection`。`ENGINE` 使用 [engine_digest](public_python_bindings.py) 的候选包摘要。每轮使用不同输出路径，拒绝覆盖。[离线单测](../../tests/test_quality_sql_projection_oracle.py)只使用模拟回答。首次模拟中一项控件错误地把非法枚举当作错链，后将非法枚举与合法字段的错链分开验证，未改评分和输入。6 组测试通过。

## 旧版同位置对照

只复制旧引擎包并在运行前后验证摘要，评测脚本与引擎分别加载。下表时间为各组选区累计毫秒，初次包含创建独立快照，重查使用同一快照。每轮在单个 CPU 上串行运行。

| 组 | 事实 | 仅上下文 | 事实未完成 | 无公开精确选区 | 正序初次 / 重查 | 逆序初次 / 重查 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 原始 | `syntax` | 30 | 0 | 35 | 10.016 / 4.665 | 12.304 / 2.927 |
| 原始 | `sql_logic` | 0 | 30 | 35 | 49.724 / 0.624 | 45.775 / 0.588 |
| 配对 | `syntax` | 32 | 0 | 3 | 8.237 / 2.299 | 5.957 / 4.038 |
| 配对 | `sql_logic` | 0 | 32 | 3 | 45.574 / 0.450 | 44.064 / 0.809 |

旧版两种事实都没有在本契约下直接给出投影链接。没有公开精确选区的结果都带有 SQL 解析错误。原始组中有 12 处、配对组中有 2 处虽然局部语法节点能对齐，所在快照仍有语法错误，公开接口没有确认选区。所有这些位置留在原分母。其余选区中 `syntax` 提供结构上下文，`sql_logic` 限制了查询及选区范围，均不推算为候选正确或错误。

按内容标识还原后，同一组同一事实的正逆序原始响应与评分逐字段一致。以下摘要包含同快照重复响应。

| 组 | 事实 | 响应数组 SHA-256 |
| --- | --- | --- |
| 原始 | `syntax` | `c1d9563fad51aae6e1fae8b0a9df2fe506186de4f5768b5f73069e1d33f9d45c` |
| 原始 | `sql_logic` | `4a4d55ace934810fbc4854496fab0e05ff706f258532c6991d9b918d5b85f81f` |
| 配对 | `syntax` | `a59f9c158a86e2263d22a8f626a8c3a1805ffef67341023157e5e1002c6acaa5` |
| 配对 | `sql_logic` | `1723a70994afdb21f2e2c824df0e6e5a6f8a657c22a7a550b2c64bfafd4e4db1` |
