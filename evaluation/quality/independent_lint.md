# 两份官方 lint 课堂夹具的独立对照

## 首次预测前登记

考察给定原始位置上是否有工具间可比的静态事实。分别按原文、等字节去注释对照计数，不跨文件、事实或版本求和。每种语言只有一份源文件，重复结构很多。上游预期只适用于其测试配置，无法从两份夹具估计一般程序的正确率或误报率。

### Python 条件

[Pylint v3.3.8](https://github.com/pylint-dev/pylint/tree/98942ba4126a6fe1657bad77027bcc11016d16da) 的完整 [using_constant_test.py](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/using_constant_test.py) 和[原始预期](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/using_constant_test.txt)共 178 行源码、30 条诊断。与已有的 [W0101](python_corpus.md) 和 [E0601/E0606](unbound_corpus.md) 同一上游，规则和文件均不同。此前 [Ruff](lexical_corpus.md) 与 [ESLint](condition_corpus.md) 对照另列。没有逐片段去重或按预测结果筛选。

按[功能测试约定](https://pylint.readthedocs.io/en/stable/development_guide/contributor_guide/tests/writing_test.html#functional-tests)逐条读取同名 `.txt` 的八个字段，保留规则、置信度和起止坐标，并与原文行内标签逐个核对。按 [Python AST 坐标](https://docs.python.org/3/library/ast.html#ast.AST)使用从 1 开始的行号、从 0 开始的 UTF-8 字节列和半开区间。只用 Tree-sitter 解析，不调用 Python AST。

| 条件位置 | W0125 表达式 | W0125 整句 | R0133 表达式 | 上游静默 | 总数 |
|---|---:|---:|---:|---:|---:|
| if 语句 | 20 | 2 | 1 | 15 | 38 |
| 推导式或生成器过滤 | 6 | 0 | 0 | 7 | 13 |
| 三元条件 | 1 | 0 | 0 | 0 | 1 |
| 合计 | 27 | 2 | 1 | 22 | 52 |

[W0125](https://pylint.readthedocs.io/en/stable/user_guide/messages/warning/using-constant-test.html) 的 29 个 `INFERENCE` 预期只提供恒定性。第 76 行仅三元内部测试获标，外层 `if` 条件单列静默。第 156、177 行的标签覆盖整个 `if`，保留整句位置并查询其中唯一的条件，不计作官方表达式定位。第 117 行的 [R0133](https://pylint.readthedocs.io/en/stable/user_guide/messages/refactor/comparison-of-constants.html) 为 `HIGH`，独立计数。静默只表示这份配置没有相应诊断，其中也可能有恒定条件。

- `guards` 必须有实际整数 `true`、`false`、`excluded` 次数，非负且合计为正整数 `inputs`，与 `verdict` 一致。文件中 50 个无形参位置另要求 `inputs=1`。仅恒真或恒假提供恒定证据，双解和不可达单列。
- `state` 只接受种类和值相符的单个布尔、整数、有限浮点数、字符串或空值，按 [Python 真值规则](https://docs.python.org/3/library/stdtypes.html#truth-value-testing)投影。有限集合保留未知。单值描述表达式正常求值的情形，无法据此证明到达或正常完成。
- 两项独立报告真、假方向。标签未指明方向，不能据此计算方向准确率。

### Go 整数移位

[golang/tools v0.17.0](https://github.com/golang/tools/tree/0b1f1d4bc227cc2e610854f23e14696becb9e46c) 中 [shift 检查器](https://pkg.go.dev/golang.org/x/tools/go/analysis/passes/shift) 的[非泛型 a 包完整单文件](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/shift/testdata/src/a/a.go)，共 155 行。仅含局部整数练习和类型布局常量。选择此版本以保留无输出的完整夹具，不含另一个泛型测试包。按 [analysistest](https://pkg.go.dev/golang.org/x/tools/go/analysis/analysistest#Run) 中本文件采用的同一行 `want` 约定，逐项读取 48 个期望消息模式。上游仅提供行号，全部能配到当行唯一移位。清单另存注释、语法节点及运算符字节范围。同一行有多处静默移位时逐个保留。

| 形态 | 明示位宽和次数 | 仅预期达到或超过位宽 | 静默 | 总数 |
|---|---:|---:|---:|---:|
| 二元运算 | 17 | 7 | 32 | 56 |
| 复合赋值 | 16 | 8 | 7 | 31 |
| 合计 | 33 | 15 | 39 | 87 |

- `shifts` 直接查询原运算或原复合赋值，不改写语句。完整回答须有匹配的运算符、原文件同一行的运算符字节证据。仅在计数非负且 Go 超宽语义为 `defined` 时，分别记录 `atLeastWidth` 的 `all`、`none`、`some`。只有 `all` 提供一致的宽度关系。
- 对 33 个含数字的标签再核验 `operand.bits` 与唯一整数 `count.values`。与两个标签值均相同且关系为 `all` 才计 `exact`。数字不全、只有区间则未知，明确冲突单列 `different`。这是同一批位置的更严格核对，不与宽度关系相加。另 15 处没有数字真值。
- 该模块的 [go.mod](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go.mod) 声明 Go 1.18。未选择具体编译器或目标架构。按照 [Go 语言规范](https://go.dev/ref/spec#Integer_operators)，非负移位计数没有固定上限。`int`、`uint`、`uintptr`、对齐、常量表达式及分支可达性都可能影响诊断。保留原标签，绝不代入宿主机位宽。静默包含非定值、常量和条件分支，不能推出计数一定较小。达到位宽也不证明程序有误。

### 双快照、位置和未知

[评测程序](independent_lint.py)只读取显式指定的离线文件。上游源码和许可不进入本仓库。标签版本与固定提交已按字节比对。原文保留全部注释。去注对照逐字节换为空格，保留换行，不移除字符串和文档字符串。两次解析逐层核对非注释语法树的字段、节点类型、所有记号、位置以及每个查询区间。唯一允许的外围差别是边缘空白造成的容器范围变化，已列入清单。Python 一处函数及其块的结束偏移从 1756 变为 1732。Go 根节点开始偏移从 0 变为 223。两版所有查询和运算符范围一致。

只在 `predict` 阶段导入分析库。每个版本、每项事实各建一个 `Inspector`，仅给原文件名和源码。按字节位置依次调用 `Inspector.at(file, start, end, facts=...)`。不传预期值或筛选条件，不导入、编译或执行夹具，不运行 Pylint、Go 工具或夹具引用的模块。先保存完整预测，再由 `score` 对齐冻结位置。缺项、错序、清单或原始文件摘要不符拒绝评分。

每项校验外层文件、语言、行和字节范围。完整 `guards` 另校验内部范围。仅接受 `complete=true` 且 `reasons=[]`。附加假设单列 `conditional`。缺乏证据、未知或不可投影的单值均保留未知。异常、错位、格式不一致分别记录。原文与对照任一返回字段变化和分类变化分开列位置。任何未知、异常、未支持形态均不移出分母。

### 文件锁与复现

Python 子目录包含上述两个 `tests/functional/u` 文件及仓库根 [LICENSE](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/LICENSE) 和 [pyproject.toml](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/pyproject.toml)，GPL-2.0-or-later。Go 子目录只含上述 `a.go` 和根 [LICENSE](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/LICENSE)，BSD-3-Clause。按原文件名分别放置。

| 文件 | SHA-256 |
|---|---|
| python/using_constant_test.py | `380c24d9d1eef16f0ca691e8e8475df41f9a8ab6b286430329a33f42538b16db` |
| python/using_constant_test.txt | `12181c5f34fce1bd8312e5c0979baf863dbfea31be9614e1316ea0af0667c161` |
| python/LICENSE | `f97b14080de8b8490d60eb3d620ebc419943e0779466d1dd0d5d6f68fe195dcd` |
| python/pyproject.toml | `41b955b20a40000eac422e809139f5e0aa785843a5ac4c93f07dc55e9a560c3c` |
| go/a.go | `8733a15046606d6a9d29555df1812db9a19b80ded03cc77e2cb10c255e751c12` |
| go/LICENSE | `2d36597f7117c38b006835ae7f537487207d8ec407aa9d9980794b2030cbc067` |
| Python 清单 | `e830ec5ba7364c55c17da1e50950257feaf5200e3ebe3b87f83dac006795fdea` |
| Go 清单 | `57e64383bb26fc5369b5bf8d69c540cd0533a63f07feb586ab3e9e61a4008daf` |
| 评测程序 | `d26341f746e35b3d5169268009f4f720a95b3029a1519d406a1dd2ac0c108e6a` |
| [合成测试](../../tests/test_quality_independent_lint.py) | `f45fc05627482db25dbd90fc04cde0cf83dc2a70081147d9f2673a317a11c4fc` |

使用空输出目录。各项输出为行尾含 LF 的紧凑 JSON，原始返回值和单项分类均可按范围回查。重放另一版本时复用清单并使用不同的输出文件名。

```sh
python -B -m unittest -q tests.test_quality_independent_lint
for lang in python go; do
    python -B -m evaluation.quality.independent_lint freeze "$lang" "$fixtures/$lang" \
        --out "$out/$lang.inventory.json"
done
for lang in python go; do
    python -B -m evaluation.quality.independent_lint predict "$lang" "$fixtures/$lang" \
        --manifest "$out/$lang.inventory.json" --out "$out/$lang.predictions.json"
    python -B -m evaluation.quality.independent_lint score "$lang" "$fixtures/$lang" \
        --manifest "$out/$lang.inventory.json" --predictions "$out/$lang.predictions.json" \
        --out "$out/$lang.score.json"
done
```

## 冻结旧版结果

仅查询 `advbase` 的只读副本，Linux、Python 3.13.5，Tree-sitter 0.25.2，Python 与 Go 语法包均为 0.25.0。基线文件 SHA-256 前缀为 `inspection.py 39b3a269`、`guards.py 9acb89af`、`guard_values.py 014b1646`、`dataflow.py d56f628a`、`shifts.py 0ada108b`。原文及去注释对照在每个位置的所有公开返回字段都相同。以下只列原文，所有位置均核对文件、行和字节范围。异常、错位、无效结构、附加假设各为 0。

### Python

| 标签范围 | 位置数 | guards 未知 | state 真值投影为假 | state 未知 |
|---|---:|---:|---:|---:|
| W0125 表达式 | 27 | 27 | 1 | 26 |
| W0125 整句 | 2 | 2 | 0 | 2 |
| R0133 | 1 | 1 | 0 | 1 |
| 静默 | 22 | 22 | 0 | 22 |
| 合计 | 52 | 52 | 1 | 51 |

`guards` 的 50 个未知源自局部指令不完整，另外两处涉及形参。`state` 的 51 个未知中，36 处包含导入、生成器及嵌套声明等限制，13 处包含多类推导结构，另 2 处分别缺乏有限标量证据和遇到未支持的生成器控制流。

**唯一单值存在投影问题。** 第 29 行条件范围 `[592,604)` 恰好是完整匿名函数。`state` 的 `null` 证据指向 `[600,604)` 的返回表达式。按[整函数查询约定](../dataflow.md#支持范围)，此时查询得到函数正常返回值。预登记的单值投影将其计为假。根据 [Python 的 lambda 语义](https://docs.python.org/3/reference/expressions.html#lambdas)及[真值规则](https://docs.python.org/3/library/stdtypes.html#truth-value-testing)，判断的是创建的函数对象，其真值为真。表中保留最初的投影，不能据此声称恢复了该条件的语义，也不能把它归为引擎返回值错误。W0125 没有给出真假方向。后续若增加整函数位置识别，需另行冻结评测协议并标为重放。

### Go

| 标签范围 | 原始位置数 | shifts 未知 | 其中数字核验未知 |
|---|---:|---:|---:|
| 明示位宽和次数 | 33 | 33 | 33 |
| 仅预期达到或超过位宽 | 15 | 15 | 不适用 |
| 静默 | 39 | 39 | 不适用 |
| 合计 | 87 | 87 | 33 |

44 个二元运算未能确认隐式包名，另 12 个二元运算缺少确定的基本类型上下文。31 个复合赋值均超出二元表达式入口。48 个 `want` 位置按这三类分别为 23、1、24 个。没有可用于判定宽度关系的完整结论。

### 复核摘要

协议前缀从文首至复现代码块的结束行，含该行换行符。旧版包清单从工程根目录运行 `find jstring -type f -print0 | sort -z | xargs -0 sha256sum` 生成。原始输出和评分输出均已单独封存。

| 锁定项 | SHA-256 |
|---|---|
| 协议前缀 | `1e9606404ff45e9b2e4e5e1b580f1a3762d94ea0fd2beb911c5bec03f672b471` |
| 旧版包清单 | `b568becdaeecacbd92dedda479dc2f1754ac713f80d41791cb52f9eb34ec2e7f` |
| Python 原始预测 | `a3c01485c60b757db517375a4ef7bf71b096daeb148a2c72b763e5bdfddebfee` |
| Python 评分 | `49c31b8de92db27769cf1032ea6cbc1dbbb456bf9faaffbe5dea0126a7252112` |
| Go 原始预测 | `4b76dfae91fc0693b23d22d84d516daeb50bdde9a8a3e58f5ad7b2d274656730` |
| Go 评分 | `0230add85eb590efee79c5a4f7aa4e01285c3402121036cb0f5da5f9c4f414a5` |
