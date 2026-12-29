# 直接调用的参数约定

[调用分析](../../jstring/arity.py)选中完整的函数调用，先在源码快照中定位唯一声明，再检查实参与形参的绑定。它把书写数量差异和语言是否接受这种调用分开。以下几段都假定函数位于普通、无重载的声明环境。

| 语言和声明 | 调用 | 数量比较 | 参数约定 |
| --- | --- | --- | --- |
| JavaScript `function f(x, y)` | `f(2)` | 少一个 | 允许，缺失参数取 `undefined` |
| JavaScript `function f(x)` | `f(2, 3)` | 多一个 | 允许 |
| TypeScript `function f(x: number, y?: number)` | `f(2)` | 少一个 | 允许，末项可选 |
| TypeScript `function f(x = 2, y: number)` | `f(3)` | 少一个 | 缺少第二个位置的必填参数 |
| Python `def f(x, y=3)` | `f(2, x=1)` | 相等 | 重复绑定同一个形参 |
| Python `def f(x, *, step)` | `f(2, 3)` | 相等 | 位置实参过多，且缺少必须按关键字提供的形参 |

## 结论的含义

- `arguments` 为书写的实参项数，含 `keywords` 个显式关键字实参。`parameters` 为声明的形参个数。Go 的分组声明逐个计数，Python 的 `/`、`*` 分隔符不占位置。`comparison` 对比前两侧的总项数，取 `fewer`、`equal` 或 `more`。这里没有读取 JavaScript 的函数 `length` 属性。
- `minArgs`、`maxArgs` 表示最少和最多可提供的实参数量。`maxPositional` 是其中位置实参的上限。上限为 `null` 表示该约定没有数量上限。恰好位于范围内的调用仍可能无法完成 Python 关键字绑定。
- `contract` 为 `compatible`、`incompatible` 或 `unknown`。`mode` 区分静态声明检查 `static`、Python 参数绑定 `binding` 和 JavaScript 的宽松数量约定 `permissive`。这项结论只涵盖数量和必要参数，不检查类型、默认表达式求值、目标函数体、路径可达性或编译结果。
- `issues` 列出缺少必填参数 `missingRequired`、位置实参过多 `tooManyPositional`、重复绑定 `duplicateBinding`、未知关键字 `unexpectedKeyword` 和位置专用形参被按关键字传递 `positionalOnlyKeyword`。可以同时出现多项，不推断运行时首先报告哪一项。
- 完整结果的 `evidence` 记录调用表达式、实参列表、声明名称和形参列表的源码位置，分别对应 `call`、`arguments`、`declaration`、`parameters`。没有原始名称或实参值。证据不足时 `complete=false`、`contract=unknown`，`reasons` 解释原因，`issues` 为空。

## 如何判断调用目标

使用[直接调用索引](../../jstring/direct_calls.py)的作用域和声明查找。普通的 `resolve` 需要形参与实参逐一对应，无法直接给数量不同的调用提供目标。这里先确认声明身份，之后才比较数量。重载不能依赖待检查的实参数量来缩小候选。没有修改原有的逐参数摘要应用条件。

| 语言 | 支持范围和依据 |
| --- | --- |
| Java | [JLS §15.12.2.1](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.12.2.1) 的固定元数约束。仅同一顶层类里静态方法对唯一静态方法的非限定调用。重载、继承、接收者、泛型和可变参数保留未知。 |
| Python | [调用绑定规则](https://docs.python.org/3/reference/expressions.html#calls) 与[特殊参数](https://docs.python.org/3/tutorial/controlflow.html#special-parameters)。支持普通顶层函数的简单参数、默认值、显式关键字和位置或关键字限定。按规范化后的名称绑定。装饰器、隐式接收者、解包、可变参数和无法排除签名修改的环境保留未知。 |
| JavaScript | [ECMAScript 函数声明实例化](https://tc39.es/ecma262/multipage/ordinary-and-exotic-objects-behaviours.html#sec-functiondeclarationinstantiation) 允许[缺少参数](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/Default_parameters)和[额外参数](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/arguments)。只检查普通函数声明和简单默认参数。函数体仍可能自行检查输入。 |
| TypeScript | [手册的可选及默认参数](https://www.typescriptlang.org/docs/handbook/functions.html#optional-and-default-parameters) 和[重载规则](https://www.typescriptlang.org/docs/handbook/2/functions.html#function-overloads)。限普通声明、简单基础类型和可证的默认值形式。按最后一个必填位置确定最小实参数。显式 `this`、`void`、重载和未建模类型保留未知。 |
| Go | [调用规则](https://go.dev/ref/spec#Calls) 允许单独一个嵌套调用提供多个返回值，因此该形态保留未知。只接受当前包中单文件、无导入、无接收者的普通函数。按[声明作用域](https://go.dev/ref/spec#Declarations_and_scope)，包级 `init` 和空白标识符不产生可调用的绑定。 |
| Rust | [E0061 中的函数实参数量要求](https://doc.rust-lang.org/error_codes/E0061.html) 适用于简单自由函数。方法、泛型、宏和带有[条件编译属性](https://doc.rust-lang.org/reference/conditional-compilation.html)的实参不作确认。 |

只检查同文件、可直接确定绑定的目标。Python、JS 和 TS 要求小型文件仅含顶层函数声明，可附被查询的一条顶层调用语句。成员、下标、嵌套函数及明显的动态绑定语法可能使整份文件退回未知。JS 和 TS 还要求同一语言族的解析索引只有一个模块。调用者的局部遮蔽和同名重复声明均不能凭字面名称消歧。对快照外的运行时替换没有保证。

首次索引沿用现有解析器的文件、节点预算，默认为同一语言族最多 4,096 个文件、200,000 个语法节点。调用作用域最多向上 128 层。另限动态语言文件 4,096 个节点及 512 KiB，Go 检查包表和文件顶层声明。实参与形参各至多 64 项。已有名字索引可用后，参数绑定使用集合和字典，预期时间和额外空间与形参、实参数量之和成正比。独立调用分析函数时，动态语言仍有一次线性的文件语法检查。复查沿用快照的声明索引，未另建调用结果缓存。

## 冻结的手写教学样例

[样例与计分脚本](arity.py)在实现前固定输入、标签、声明字节位置和计分项。普通函数检查零形参、少传、相等、多传，再分别检查 Python 绑定及 TS 的可选、默认形参。未知对照包含遮蔽、扩展实参、接收者、动态修改、重载和 Go 嵌套调用。每次用同一快照查两次，重复输入、选择错误、语法错误、答案不稳定或摘要变化均阻止评分。预测只读取查询，随后再对照标签。

基线直接调用已有的 `TypedCalls.resolve`。三列分别记录成功定位、以数量不等停止、其他未解。旧解析器的停止原因只表示不能使用原摘要。例如它在四个合法 JavaScript 调用上报告数量不等。新查询单独验证声明位置、所有数量、模式、比较结果、绑定结论和问题集合。未知对照只要求新查询不作确认。

| 语言 | 已标注 | 旧定位 / 数量不等 / 其他未解 | 兼容 / 不兼容 | 完整事实吻合 | 未知对照保持未知 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Java | 6 | 2 / 4 / 0 | 2 / 4 | 6 | 5 / 5 |
| Go | 6 | 2 / 4 / 0 | 2 / 4 | 6 | 5 / 5 |
| Rust | 6 | 2 / 4 / 0 | 2 / 4 | 6 | 4 / 4 |
| Python | 23 | 2 / 4 / 17 | 10 / 13 | 23 | 7 / 7 |
| JavaScript | 7 | 2 / 4 / 1 | 7 / 0 | 7 | 5 / 5 |
| TypeScript | 16 | 2 / 4 / 10 | 7 / 9 | 16 | 4 / 4 |

已标注组无错误定位、误判或漏答。JavaScript 在此子集里没有按数量判定不兼容的正例。冻结样例之外的检查发现 Rust 属性会被当成单独的实参，Go `init` 与 `_` 可能被误当作函数名。最终版本依赖共用直接调用索引对这两类情形的排除。[专项单测](../../tests/test_arity.py)覆盖这些边界、快照隔离、Unicode 名称、参数预算及原解析器缓存不受影响。结果限于开发用微例，无法外推真实程序的错误率。

在相同 Python 依赖的隔离目录中，先放入 0.12.0 版 `jstring` 和同一份脚本。锁定样例和旧查询后换入待验代码，再次查询相同位置。不编译、导入或执行被分析程序。

```sh
python -B -m evaluation.quality.arity --mode freeze --cases oracle.json
python -B -m evaluation.quality.arity --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.arity --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.arity --mode arity --cases oracle.json --out arity.json
python -B -m unittest discover -s tests -p test_arity.py
```

Linux、Python 3.13.5 上，0.12.0 旧查询单次清单首次查询和同快照复查累计为 51.43 / 0.24 毫秒。待验版本用同一进程先预热一轮，再交替顺序测量七轮。每轮 94 个调用，逐一校验答案。旧查询中位数为 18.42 / 0.20 毫秒，直接调用 `arity.describe` 为 22.92 / 6.58 毫秒。旧解析器缓存成功和失败，新查询复查会重做绑定和必要的模块检查。这组耗时不包括公共事实入口的结果缓存，也不衡量整库速度。

- 查询摘要为 `1506ffd782da3c9c16b007653d36f3c1e165cbe90b11f2d0501a5f4fda17c75b`。
- 含标签样例摘要为 `525f6dd5587312fb226e35446ae63f3d0ab05e5863e7f04f2160b85b808d514b`。
- 旧预测及其重放摘要均为 `b9416dfcb9dda88b1318e5d309dd2ffeabdda985b4f4b59544db8f591f30d5ea`。
- 新预测摘要为 `ab11ed064d3253f92e9715baea7c7a46b9355cd2328572bfe053c30cd5bde37e`。
