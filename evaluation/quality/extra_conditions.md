# TypeScript 条件判断的独立外部对照

## 来源和问题

选用 [typescript-eslint v8.50.1](https://github.com/typescript-eslint/typescript-eslint/releases/tag/v8.50.1)
的完整 [no-unnecessary-condition.test.ts](https://github.com/typescript-eslint/typescript-eslint/blob/d520b88990e1b20674dcfa3db3b0461c1d6d9aa2/packages/eslint-plugin/tests/rules/no-unnecessary-condition.test.ts)，
遵循同一提交的 [MIT 许可](https://github.com/typescript-eslint/typescript-eslint/blob/d520b88990e1b20674dcfa3db3b0461c1d6d9aa2/LICENSE)。
提交为 `d520b88990e1b20674dcfa3db3b0461c1d6d9aa2`。与本仓库已有的
[ESLint JavaScript 条件对照](condition_corpus.md)分开。清单保留上游的全部用例和诊断，
包括没有可对应真值的消息。原始文件、许可和含源码的派生输入均放在仓库外。

[上游规则](https://typescript-eslint.io/rules/no-unnecessary-condition/)依据类型信息、
控制流收窄和项目选项判断。局部 `truth` 只问表达式本身的真值，不能提供相同的类型环境。
在有明确方向和可对齐坐标时，可以检验两者的结论是否一致。即使坐标完全一致，
也不能据此计算运行时真值准确率。静默只表示该配置下上游没有预期诊断。
本次登记没有读取引擎实现，没有运行引擎预测或上游程序。

## 冻结记录

| 对象 | SHA-256 |
|---|---|
| 测试文件 | `2a8445ee2c58dcb2c5ad8aace84822233a5b5c0524dfd739689c0fe93bceea1c` |
| 许可 | `2eb5c7a0bba9deb77a98c81bf6b9d3fb1c67118eebf968b6b1a787b3f8928ee0` |
| 无标签输入 `inputs.json` | `0a42031bb188632a599b12af5cbc5061c91241c816709a73d63513fee6b63ca0` |
| 标签与位置清单 `labels.json` | `7cca7a414b77e6a01aaa7d69cf0cc473114670d36a5ff42b7344629d9d49f24b` |
| 分母摘要 `inventory.json` | `270135434bc2930173730f6f4ed056d19b940636874cd648d08957611455ac88` |
| [协议程序](extra_conditions.py) | `febacc50c66064994131fc2cdd09eee63a7c2031151fbeb11626a8ce319057bc` |
| [离线模拟自测](../../tests/test_quality_extra_conditions.py) | `771eaac629bec41368c0bfc8009dd0279606523dd0bad80d2c85e9f2fc82463b` |

JSON 按键排序，以紧凑 UTF-8 写入，含末尾 LF。先核验测试文件和许可两份原始字节摘要，
再用 Tree-sitter 读取唯一一次 `ruleTester.run` 的 `valid` 与 `invalid` 两个数组。
不执行任何字符串、标签函数或生成函数。246 例来自无转义静态字符串，
44 例从测试文件自身的固定模板和常量实参做一次文本替换，错误行列也从那里取出。
另 3 例仅取 `noFormat` 模板正文作 `tag-payload`，不假设标签返回原文。
这 3 例共有 16 个位置，12 条诊断全为可选链消息，不进入方向对照。
建议修改中的新源码不作为另一道题。遇到文件变化、无法静态读取的结构或清单摘要变化时停止，
避免选择性舍弃。片段语法错误仍保留用例和诊断，不为错误树生成位置。

| 原始分组 | 用例 | 无候选用例 | 查询位置 | 其中有方向配对 |
|---|---:|---:|---:|---:|
| 静默 | 157 | 2 | 384 | 0 |
| 告警 | 136 | 0 | 340 | 72 |
| 合计 | 293 | 2 | 724 | 72 |

片段解析失败 0。按源码字节去重有 278 种，5 种同时出现在两组。
45 例另有规则选项，22 例覆盖解析配置，其中 1 例同时具备二者。
记录选项、解析配置标识及其原始摘要，不加载 TypeScript 项目。
按源码字节和范围去重有 706 个位置，仅按表达式字节去重有 196 种。
72 条配对分布在 63 例，按源码与范围去重有 66 处。重复和配置差异保留原权重。

## 位置与诊断

先独立枚举语法位置，然后对齐诊断。候选覆盖 `if`、`while`、`do`、`for`、三元表达式的条件，
`switch` 判别值和 `case` 值，两侧逻辑操作数、逻辑赋值左侧、空值合并左侧、可选链基对象，
相等和大小比较、逻辑非及其操作数、非展开实参、返回值和简写箭头函数体。
后几类纳入回调、断言等可能涉及条件的上下文，不能由语法直接断定它们必然作布尔判断。
跳过空槽，剥除外层括号，同一用例内相同 UTF-8 半开字节范围只问一次，保留所有语法角色。

[RuleTester 位置](https://typescript-eslint.io/packages/rule-tester/)使用从 1 开始的行列。
按 UTF-16 列换算为 UTF-8 字节，终点排除在外。冻结文件为 ASCII，另用模拟样例测试非 BMP。
上游指定终点时必须两端相同，不能退化到起点匹配。仅给起点时要求恰有一个候选。
不按消息方向打破同起点平局，不把行号或单例分摊给语法位置。若同一位置配到多个方向标签，
全部留作重复项。此次没有重复配对或给了起止范围却未命中的方向标签。

203 条诊断中，`alwaysTruthy` 53 条，`alwaysFalsy` 21 条，
`comparisonBetweenLiteralTypes` 21 条。最后一类按 `data.trueOrFalse` 取方向，
只允许在显式比较表达式上配对。

| 上游给出的方向与坐标 | 真 | 假 | 合计 |
|---|---:|---:|---:|
| 完整范围相同 | 8 | 4 | 12 |
| 仅起点，唯一候选 | 42 | 18 | 60 |
| 仅起点，多个候选 | 7 | 1 | 8 |
| `switch` 隐含比较，源位置只有 `case` 值 | 1 | 0 | 1 |
| 只有行号 | 6 | 5 | 11 |
| 无位置 | 1 | 2 | 3 |
| 合计 | 65 | 30 | 95 |

其余 108 条诊断全部保留。它们包括 `neverOptionalChain` 51 条、
`noOverlapBooleanExpression` 32 条、`neverNullish` 9 条、`alwaysNullish` 4 条、
`never` 4 条、`typeGuardAlreadyIsType` 3 条、`alwaysTruthyFunc` 和 `alwaysFalsyFunc`
各 2 条、`noStrictNullCheck` 1 条。最后一条是行号为 0 的配置诊断，无法换算成表达式坐标。
这些消息分别涉及其他性质、不同表达式或不同上下文，均不转成局部真值标签。

## 后续查询与判读约定

只把无标签输入交给 `predict`。每个位置单独创建 `Inspector({"Page.ts": source})`，
只调用 `at("Page.ts", start, end, facts="truth")`。输入保持原片段，不包函数、不补声明。
保存每个位置的完整响应，单项异常只存异常类型。评分使用另一个命令，
输入或标签摘要变化、响应缺失、重复或错序均拒绝评分。

按[局部真值协议](truth_oracle.md)核对文件名、语言、行号和内外两处 `byteOffset`。
错位、格式无效、查询异常和有原因的未知单列。仅当 `complete=true`、`reasons=[]` 且方向为
`always-true` 或 `always-false` 时才有方向证据。无假设、仅 `normal evaluation`、
正常求值加其他假设、仅其他假设分别标为 `plain`、`normal`、`normal-plus`、`other`。
没有独立的正常完成见证，不能据上游消息判断假设是否充分。

- `range` 的 12 条和 `start` 的 60 条分别按假设与方向统计 `agree`、`opposite` 或未决原因。
  仅起点相同不能保证上游选择了整个候选表达式，两个分母保持分开。
- `silent` 的 384 个位置和告警中 `unpaired` 的 268 个位置只统计事实分布。
  不把未知计作正确静默，不把额外方向计作误报。
- 不使用 `guards`、`state`、路径可达性或其他事实补答。逐用例保留全部诊断和无候选情况。

## 复现冻结和离线自测

使用 Python 3.13.18、Tree-sitter 0.25.2、TypeScript 语法包 0.23.2。
在项目根目录执行以下命令，`out` 应为仓库外的新目录。下载内容只作为数据。

~~~sh
out="$(mktemp -d)"
base='https://raw.githubusercontent.com/typescript-eslint/typescript-eslint/d520b88990e1b20674dcfa3db3b0461c1d6d9aa2'
curl --fail --location --proto '=https' --proto-redir '=https' \
  "$base/LICENSE" --output "$out/LICENSE"
curl --fail --location --proto '=https' --proto-redir '=https' \
  "$base/packages/eslint-plugin/tests/rules/no-unnecessary-condition.test.ts" \
  --output "$out/no-unnecessary-condition.test.ts"
python -B -m evaluation.quality.extra_conditions freeze --fixtures "$out" \
  --inputs "$out/inputs.json" --labels "$out/labels.json" > "$out/inventory.json"
python -B -m unittest -q tests.test_quality_extra_conditions
~~~

独立冻结两次，三份 JSON 分别逐字节一致。11 项纯模拟测试通过。
另对全部 724 个位置提供统一模拟异常，评分仍保留 293 例和 203 条诊断。
这只验证协议和分母。后续如做独立查询，先封存 `predict --inputs ... --predictions ...`
的结果，再用 `score --inputs ... --labels ... --predictions ... --out ...` 评分。
程序拒绝覆盖已有输出文件。
