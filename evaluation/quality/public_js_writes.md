# JavaScript 写入与 ESLint 官方课堂夹具对照

## 来源和登记

锁定 [ESLint v9.39.1](https://github.com/eslint/eslint/releases/tag/v9.39.1)
提交 `e2772811a8595d161870835ff04822b25a2cdf45` 的
[no-useless-assignment 官方测试文件](https://github.com/eslint/eslint/blob/e2772811a8595d161870835ff04822b25a2cdf45/tests/lib/rules/no-useless-assignment.js)。
[许可证为 MIT](https://github.com/eslint/eslint/blob/e2772811a8595d161870835ff04822b25a2cdf45/LICENSE)，
版权归 OpenJS Foundation 及其他贡献者所有。原文、原许可证及含原文的输入清单只在
私有测量目录保留。仓库只保存协议、指纹、坐标和结果。

文件中 85 个不同片段均为单文件教学微例，最长 530 字节，未发现需要排除的真实项目。
按发行版原有顺序编号，`valid` 有 52 个静默场景，`invalid` 有 33 个标注场景。
其中 24 个有一个诊断、7 个有两个、2 个有三个，合计 44 个 `unnecessaryAssignment`。
这些标签衡量该版本在指定测试配置下的预期提示，不能据此推出一般的语言语义、
写入是否可删除，或实际程序是否存在错误。

用 Tree-sitter 读取外层数组、字面量及错误表，只接收不含替换、转义或回车归一化的单段文本。
保留原始首尾空行、空格和注释。对片段重新静态解析，不执行、导入或编译任何外部 JS，
不运行 RuleTester、ESLint 规则或插件。测试文件中用作标签的配置保留摘要，未向分析器传递。
按片段 SHA-256 排序分配查询编号，单独冻结输入和标签。首测前封存评分程序和模拟测试。

## 位置与适用边界

候选取初始化、赋值及更新目标的标识符。嵌套解构按绑定叶展开，默认值表达式里的显式写入
单独保留。初始化 94、普通赋值 101、更新 12、解构初始化 10、解构赋值 14，共 231 处。
另存无初值声明 7 处及属性写入 2 处的坐标，均不属于显式变量值写入查询。
函数、类声明本身没有赋值目标标识符查询，后续对名称的赋值照常纳入。
上游只有起始行列，均从 1 数起，列按 UTF-16 代码单元计。由语法节点还原半开 UTF-8
字节范围，起点必须唯一。44 个标注全部对齐。对齐失败的标注会保留为 `unaligned-label`
并记漏报。每个场景只向检查器提供一个中性文件名及原样代码。

主表保留全部 231 个位置。补充的可比域在预测前标出 37 个需要额外语境的位置，
仍然保留在主表和逐项输出中。导出或导出指令 12、依赖插件 8、词法未读 5、全局 4、
未绑定写入 2、跨作用域读取 2、向外层写入 2、直接跳转后 2。可比域有 194 个位置，
覆盖 33 个标注及 35 个静默场景，含全部 44 个标注。没有可比位置的 17 个静默场景只计主表。

[规则说明](https://eslint.org/docs/latest/rules/no-useless-assignment)明确把完全没有读取的变量
留给另一规则。这里的词法未读仅指本片段同名标识符没有语法读取。更新会读先前的值，
初始化目标和单纯赋值目标不算读取。闭包边界按函数或静态块的语法归属估计。
同名计数无法一般性解决遮蔽、可达性或跨函数调用。额外域仅用于解释可迁移性，
没有对任何诊断、标识符名或查询结果作个别豁免。

## 评分

对每个位置分别调用 `Inspector.at(file, start, end, facts=...)`，两个入口独立建实例。
文件、语言、行及外层区间必须准确。方向还需要唯一同区间定义、`complete=true`、
空理由、状态与首读和停止证据一致。对 `obligations` 检查 `selectedDefinitions`
和 `definitions` 的唯一 ID 与内部状态。对 `uses` 检查 `definition` 并从事实本身取证据。
`never` 需首读为空且停止非空，才映射为提示。`must` 需首读非空且停止为空，
`may` 两者都需非空。后两种只说明图上有读取路径。
`complete=false` 的未知即使附有部分证据，也不推导方向。

外层、事实和定义上的显式 `assumptions` 合并去重。主表只接受无假设方向，
`rawIncludingConditions` 和 `comparableIncludingConditions` 再接纳条件结论。
缺行、增行或调换查询会拒绝计分。未知、位置偏差、异常及证据不一致各保留对应状态。
有诊断的位置未提示计 FN，另分已证有读和未决。静默位置提示计相对规则的 FP，
没有提示时分已证有读和未决。静默本身不能证明任何读取。

场景按有无标注分组，`anyTP` 只要求正场景出现提示，`alignedTP` 至少要命中一个标注位置。
只命中错误位置记 `offTargetOnly` 并计对齐场景 FN。静默场景任一提示计一次场景 FP。
正场景中的额外提示计位置 FP 和 `extraInLabelled`。精确提示集合相等另计 `exactAlerts`，
其他静默位置仍可能未知。计数对象中未出现的键为零。

## 冻结基线实测

每个入口各查 231 次，新进程复查的预测和评分文件逐字节相同。
两个入口都未报告额外假设，纳入条件结论时数字相同。位置偏差和查询异常均为零。

| 域与查询 | 标注 / 静默场景 | 任一 TP | 对齐 TP | 对齐 FN | 场景 FP | 位置 TP | 位置 FN | 位置 FP | 未知位置 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 全量 obligations | 33 / 52 | 16 | 16 | 17 | 1 | 20 | 24 | 2 | 197 |
| 全量 uses | 33 / 52 | 0 | 0 | 33 | 0 | 0 | 44 | 0 | 231 |
| 可比 obligations | 33 / 35 | 16 | 16 | 17 | 0 | 20 | 24 | 0 | 162 |
| 可比 uses | 33 / 35 | 0 | 0 | 33 | 0 | 0 | 44 | 0 | 194 |

`obligations` 有 22 个 `never`、12 个 `must`，14 个标注场景的提示集合完全相同。
44 个诊断中 24 个漏报均为未知。主要理由包括缺少函数内绑定 7、写入目标不支持 6、
未决名称 3、嵌套声明和绑定模式各 2。187 个静默位置中 173 个未知，12 个报告读取，
2 个额外提示均在 `valid` 第 52 项的 JSX 插件场景，坐标为 `3:25` 和 `4:21`。
当前 `uses` 限于 Java 局部目标，全部查询均以该限制返回未知。两个入口的 85 个场景
均包含至少一个未决位置，因此不把没有提示的场景解释为已完整确认。

下表为标注位置索引。每组先写 `invalid` 序号与上游对象起始行，再写片段内行列。
`+` 表示基线 `obligations` 精确命中，`?` 表示未知。

```text
01@475 3:13? | 02@487 4:17+ | 03@501 4:21+
04@518 6:21+ | 05@535 4:17+ | 06@549 4:17+
07@563 5:21? | 08@579 2:21? | 09@596 4:17+ 5:17+
10@616 4:17+ | 11@634 3:13? | 12@652 4:17+ 5:17+
13@674 2:21? | 14@696 4:21? | 15@719 4:21+ 5:21+
16@744 4:17+ | 17@758 4:17+ | 18@774 4:20? 4:29? 4:39?
19@799 4:20? 4:39? 4:45? | 20@825 5:17? | 21@842 6:21? 9:17+
22@866 5:21+ 7:21+ | 23@889 4:17+ | 24@905 4:17?
25@921 5:21? 14:21+ | 26@953 6:25+ | 27@975 1:5?
28@992 1:5? | 29@1007 1:5? | 30@1023 1:5?
31@1046 3:13? | 32@1060 4:17? | 33@1074 3:17? 4:22?
```

## 指纹与复查

| 项目 | SHA-256 |
|---|---|
| 官方文件 | `fb65553403d05b41e1ca61ab03bf9ab0c39480001b824107aa52985f7fbf7f7e` |
| LICENSE | `3b6be04f862a077a4b97929dbf247299360824d9365f8603c263769303ace18c` |
| inputs.json | `400ec2e9570a56f8430bbafe9dc1f07f03b1784674b7bcf340d4e759eca3c4f6` |
| labels.json | `6bcfbc35d92864d2ce0c70fc075189c036fab85d8dfa7c92ab47b8a3d61e6130` |
| public_js_writes.py | `0eef41f366e1894ae9ce160bf33ba15abbd93b24da8cd089d7db1416431e8ab3` |
| 首测引擎 | `cbb96f6c1448ea61af6ec2ad942f0f78c87ce5c91b613538a0f19a93dd72bdb0` |
| 首测预测 | `6a28e6a1b0fa20044a82c5d410d14fb6977d57163529087d7f03fccab2b07bcc` |
| 首测评分 | `5c7d025816b79b376ca06154245c4eab84f095375db01f7fa388cab00fffc91f` |

使用 Python 3.13.5、tree-sitter 0.25.2 和 tree-sitter-javascript 0.25.0。
引擎摘要覆盖相对模块名和按 LF 规范化的源码摘要。预测只读输入，评分阶段读取独立标签。
在有被测引擎和评测模块的私有工作目录中，按上方链接将该提交的两份原文件备至
`upstream` 后运行。所有输出文件须预先不存在。自测不依赖 JS 运行时，
未设置夹具目录时跳过完整外部文件复核。

```sh
python -B -m evaluation.quality.public_js_writes freeze \
  --fixture upstream/no-useless-assignment.js --license upstream/LICENSE \
  --inputs inputs.json --labels labels.json
SOURCE_FLOW_ESLINT_WRITES=upstream python -B -m unittest discover -s tests -p 'test_quality_public_js_writes.py'
python -B -m evaluation.quality.public_js_writes predict --inputs inputs.json --predictions baseline.json
python -B -m evaluation.quality.public_js_writes score --inputs inputs.json --labels labels.json \
  --predictions baseline.json --out baseline-score.json
```
