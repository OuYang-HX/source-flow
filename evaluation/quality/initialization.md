# 局部读取前的初始化

`initialization` 查询指定的局部读取。它回答两个问题。所有到达该读取的语法路径是否都发生过赋值？即使没有显式赋值，语言是否已经为这个绑定提供了初值？

例如，在 JavaScript 函数里写下 `let pad; if (wide) pad = 2; return pad;`，最后的读取有两种来源。走过分支时读到显式写入的值，绕过分支时绑定已有 `undefined`。结果为 `mixed`，`definitelyAssigned` 为 `false`，`definitelyInitialized` 为 `true`。

## 结果和边界

单个读取的顶层字段与 `uses` 中的对应项一致。多个读取分开报告。入口实参和迭代赋值按写入处理。显式赋值的结果仍可能是空值、零或 `undefined`，本分析不判断值是否适合后续用途。

| 状态 | 到达读取时的来源 | 已明确赋值 | 已初始化 |
| --- | --- | --- | --- |
| `assigned` | 全部来自写入 | 是 | 是 |
| `implicit` | 全部来自语言初值 | 否 | 是 |
| `unassigned` | 全部缺少初值或绑定 | 否 | 否 |
| `mixed` | 至少两种来源 | 否 | 仅在没有缺失路径时为是 |
| `unknown` | 证据不足 | `null` | `null` |

每一项的 `id`、`slot` 和 `definitions` 沿用原 `reaching` 的读取编号、声明编号和候选定义，`declaration` 给出声明位置。候选定义保留原始语法近似，例如 `var` 的空声明可能出现在候选中。实际状态见 `states`。

| 语言 | 状态来源和适用范围 |
| --- | --- |
| JavaScript | `js-undefined` 表示 [`var` 的入口初值](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-variable-statement)或执行[空 `let` 声明](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-let-and-const-declarations)后的初值。词法绑定在初始化前为 `js-tdz`。 |
| Go | `go-zero` 表示无初值的变量或命名结果具有[类型零值](https://go.dev/ref/spec#The_zero_value)。只报告源码中有直接标识符的读取。 |
| Python | 函数内首次赋值可能在分支中，未经过赋值的路径为 [`python-unbound`](https://docs.python.org/3/reference/executionmodel.html#resolution-of-names)。 |
| C 和 C++ | 只覆盖可确认的自动存储标量子集。C 的 `c-indeterminate` 依据 [N1570 §6.7.9 第 10 段](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=158)。C++ 的 `cpp-uninitialized` 仅说明[缺少标量初始化](https://eel.is/c++draft/dcl.init.general)，不推断[不同标准下的具体行为](https://eel.is/c++draft/basic.indet)。 |
| Java 和 Rust | `java-unassigned`、`rust-unassigned` 指所建模的路径缺少写入。参考 [JLS 第 16 章](https://docs.oracle.com/javase/specs/jls/se25/html/jls-16.html)和 [Rust 变量规则](https://doc.rust-lang.org/reference/variables.html)。结果不代表编译器诊断。Rust 仅覆盖可确认的标量子集。 |

对于 JavaScript 的隐式 `undefined`，[`&&=` 跳过写入，`||=` 和 `??=` 进入写入](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-assignment-operators-runtime-semantics-evaluation)。TypeScript、TSX 和 ArkTS 仅沿用 JavaScript 运行时模型。

[分析器](../../jstring/initialization.py)按声明分组，沿函数内控制流向前传播写入、隐式初值和缺失三种来源。入口与循环回边取并集。每条指令先读后写，普通写入覆盖原有来源。某次读取可能中断执行时，后续路径保留不确定性。每个请求的声明至多求解一次，传播预算为 16,384 个工作单位，读取表达式向上检查至多 32 层。

分析不关联重复谓词，不判断路径实际可行性。未建模的短路操作数、异常边、取址、捕获、非标量移动、缺少可达读取、上游事实不完整和预算耗尽都会使相关结论保留 `unknown`。没有在目标源码上运行编译器、构建工具或程序。

## 固定输入与复现

[课堂样例生成器](initialization.py)在分析器实现前固定了源码、读取位置和手工标签。七种语言分别覆盖八种形态，包括首次读取、显式赋值、单分支、双分支、循环、提前返回、覆盖和赋值右侧读取。另有 16 个语言边界片段。标记 `@pad` 用于选取一个读取，解析前移除标记。按生成顺序对语言、形态、标记源码和标签的 JSON 行计算 SHA-256，得到 `194ce09240a712e84ee6ac7b66ad94455895c25f0394819607c21dc80e0f4127`。

在仓库根目录运行下列命令。复查原始版本时，使用相同的评测模块与 [934f109](https://github.com/OuYang-HX/source-flow/tree/934f109b1710ec2499747fef1bce2d1ed401f006) 的 `jstring` 目录运行第一条命令。

```sh
python -B -m evaluation.quality.initialization --baseline
python -B -m evaluation.quality.initialization
python -B -m unittest -q tests.test_initialization
```

这组开发样例的 72 项结果与手工标签逐项一致，包含 31 个 `assigned`、8 个 `implicit`、15 个 `mixed`、11 个 `unassigned` 和 7 个预期 `unknown`。后七项不参与二元对照。

| 原 `reaching.mayBeUnassigned` | 语言已初始化 | 至少一条路径缺少初值 |
| --- | ---: | ---: |
| `true` | 14 | 22 |
| `false` | 29 | 0 |

把原字段当成缺少语言初值的标记会多标 14 项。原字段保留自身定义，新增事实单独启用。上述计数不外推到其他语料。

每个片段新建一个 `Inspector`，计时覆盖第一次公开查询和同一快照的第二次查询，排除实例构造。七轮独立进程交替运行两个版本。72 项合计时间的中位数为原查询 24.02 毫秒和 1.72 毫秒，新查询 23.41 毫秒和 1.49 毫秒。两种接口的返回规模不同，且片段很小，这些计时仅用于复查本次运行成本。
