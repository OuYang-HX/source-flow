# 直接调用的原始类型与显式整数区间

## 预登记范围

仅使用本目录 `arguments.py` 新建的无副作用版式函数。所有输入都只解析源码。
静态组问给定位置上的原始类型能否传给唯一声明的对应形参，取自
[CWE-686](https://cwe.mitre.org/data/definitions/686.html) 涉及的一项语言事实。
区间组问显式指定的一个形参收到的整数字面量是否落在外部给定的闭区间，参见
[CWE-687](https://cwe.mitre.org/data/definitions/687.html) 的值约定。
这些结论不表示调用会执行、整个程序能通过编译或存在安全问题。
不按名字推测参数含义，禁止以类型提示、常量内容或函数体猜测值域。

每例单文件、独立快照。仅支持函数直接调用，调用位置为普通函数体中的唯一表达式或唯一返回值。
要求无默认值的固定位置参数、普通同文件唯一声明和可确认的绑定。Java 仅同类静态方法。
实际参数只考察明确声明的调用方原始类型形参和少量简单字面量。
有重载、接收者、类型参数、展开、显式转换、别名来源不明、同名遮蔽、
复杂表达式或证据缺失时整次查询应为 `unknown`，不保留推测配对。

## 独立真值

- Java 按 [JLS 5.3](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html#jls-5.3)
  和 [JLS 5.1.2](https://docs.oracle.com/javase/specs/jls/se25/html/jls-5.html#jls-5.1.2)
  手填 8 行转换表。8 个相同类型和 19 个拓宽方向可用，其他原始类型对不兼容。
  可装入较小整数类型的 `int` 常量也不能据此在调用时隐式窄化。排除装箱和引用类型。
- Go 依据[赋值规则](https://go.dev/ref/spec#Assignability)、
  [数值类型](https://go.dev/ref/spec#Numeric_types)和[可表示性](https://go.dev/ref/spec#Representability)。
  已有类型的参数只承认相同内建类型，`byte` 与 `uint8`、`rune` 与 `int32` 分别等价。
  无类型常量只有证实可按形参上下文解释才算兼容。超界整数保留未决。
- Rust 按[类型强制转换](https://doc.rust-lang.org/reference/type-coercions.html)
  处理具体原始类型，所选类型之间无跨类型的隐式数值转换。
  [无后缀整数字面量](https://doc.rust-lang.org/reference/expressions/literal-expr.html#integer-literal-expressions)
  按可表示的整数上下文核对，超出表示范围时保留未决。
- TypeScript 使用[显式的原始类型](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html#parameter-type-annotations)
  `number`、`string`、`boolean`。未知 [strictNullChecks](https://www.typescriptlang.org/tsconfig/strictNullChecks.html)
  配置时，`null` 与 `undefined` 均留未决。排除联合类型、`any`、可选形参等。
- [Python 类型提示](https://docs.python.org/3/library/typing.html)不提供运行时类型约束。
  静态组一律保留未决，区间组只接受普通无注解位置形参和十进制整数字面量，排除布尔值。
- 区间文档明确指定同一快照的文件、目标完整声明、形参标识符和两个整数端点。
  逐例手填 `within`、`outside` 和 `unknown`，等于端点算区间内。
  除 Python 外要求所有形参与实参的类型兼容，选中实参的整数值必须可精确确定。
  只检查指定的形参，不推断其他形参的值域。

## 冻结分母

| 分组 | 例数 | 构造 |
| --- | ---: | --- |
| matrix | 203 | 8² Java、9² Go、7² Rust、3² TypeScript，来源和目标的有序笛卡尔积 |
| literals | 23 | 符号、字面量类型、窄化、拓宽与上下文 |
| multiple | 6 | 二至三个位置，含多处不兼容与混合配对 |
| protected | 26 | 静态组必须保留未决的绑定、语法及类型边界 |
| ranges | 14 | 五种语言的显式区间，含端点、负数、单点和多参数选择 |
| open | 12 | 缺失、跨快照、错位、非法区间及不能确定值的保护例 |

共 284 个不同文件内容，预期 70 个 `compatible`、162 个 `incompatible`、
7 个 `within`、7 个 `outside` 和 38 个 `unknown`。
测试用 ASCII 模板从源串独立求出字节位置，无需待测模块或解析树产生真值。
顺序序列化各例的输入、期望与位置，连同本脚本分别计算 SHA-256，若重复或分母变化则中止。
这是穷举小表加手工边界，不用于外推实际程序准确率。

## 计分与复现

先记录冻结值与旧基线，再实现候选模块。项目根目录运行以下命令。

```sh
python -B -m evaluation.quality.arguments --freeze
python -B -m evaluation.quality.arguments --baseline
python -B -m evaluation.quality.arguments
python -B -m unittest -q tests.test_arguments
```

旧版只统计结构覆盖。先查询 `arity`，数量兼容且获得唯一声明后查询每对形参与实参的
`types`。全部类型齐全为 `paired-types`，只有个数契约完整为 `arity-only`，其他为 `open`。
这两种旧事实没有定义上述配对关系或外部区间判断。类型名不同不能直接作为拒绝真值。

候选必须给出完整状态、种类、唯一声明与调用位置。静态组按序号逐项核对形参、实参位置、
类型 token 和关系 `identity`、`widening`、`context` 或 `mismatch`。
区间组核对所选位置和序号。所有位置核对文件、行和半开字节区间。
未决须有理由且不含局部裁定。确定项吻合记 `matched`，保护例正确保留记 `guarded`。
该确定却未决记 `unresolved`。错误断言、未决丢失、证据不符、异常、重复不稳定均分开记失败，
不剔除例子，不用其他分组抵消。

七轮独立进程，交替交换新旧顺序，报告每轮全部 284 例首次查询和原对象立即复查耗时之和的
中位数。计时排除构建源码视图、选取调用节点、创建函数单元和文档。另记首次查询紧凑 JSON
的总 UTF-8 字节数。旧版与候选提供的证据不同，计时及字节数仅说明查询成本。

## 冻结摘要与实测

以下为协议冻结后的补记。上文与计分脚本保留原样。

| 独立冻结项 | SHA-256 |
| --- | --- |
| 按顺序序列化的源码、文档、位置和标签 | `7af7e57e6ba8b35ee85cb21d466ff2dafbd6474e8c7e0c6b3bb2c1a591a8bd14` |
| `evaluation/quality/arguments.py` | `309461b93c277c87b8dca28a2f806bba095f929deba1bcd1163293870620113a` |
| 本节标题前的协议，截止到上段行尾换行 | `058d1eda685e35b4a9ecbdb1f916598d45c3be0f557d9e6fe7956893a62e8dfd` |
| 基线 `arity.py` | `00935b82e50b7fed1d6aa372c83d25d2bfbfd965fab32297f60a0a0157c36c10` |
| 基线 `type_facts.py` | `f33129b49c4cf2c2fff4d89f8886ea27a8dcc31cf478e223a7f9381fb7029735` |

旧版在 256 例中取得全部成对类型，另有 16 例只得到参数个数契约，12 例连个数契约也未决。
其中 2 个静态保护例和 11 个区间保护例也能取得全部成对类型。
全部类型可取得仍可能缺少合法转换、唯一绑定或区间证据。

| 分组 | 确定项吻合 | 按约定未决 | 失败 |
| --- | ---: | ---: | ---: |
| matrix | 203 | 0 | 0 |
| literals | 23 | 0 | 0 |
| multiple | 6 | 0 | 0 |
| protected | 0 | 26 | 0 |
| ranges | 14 | 0 | 0 |
| open | 0 | 12 | 0 |

全部七轮的非计时字段相同。原始类型组 70 例兼容、162 例不兼容。
区间组 7 例在内、7 例在外。另有 38 个未决，全部保留。
独立的 13 项单测通过，不计入冻结分母。包括非 ASCII 注释后的字节位置、旧视图复用、
单个实参未决时撤回全部配对、区间跨树、Rust 无符号取负和超过精确整数范围等。

| 方法 | 首次查询中位数，毫秒 | 复查中位数，毫秒 | 首次结果总字节 |
| --- | ---: | ---: | ---: |
| 原有 types 与 arity | 49.072 | 15.556 | 288495 |
| 原始类型关系或显式区间 | 43.282 | 14.612 | 119224 |

环境为 Linux x86-64、Python 3.13.18、tree-sitter 0.25.2，
Java 0.23.5、Go 0.25.0、Rust 0.24.2、TypeScript 0.23.2、Python 语法包 0.25.0。
旧版逐个渲染类型证据，新版只返回本次配对或指定区间需要的锚点。两列时间不宜解释为等价工作量的加速比。

## 调用和证据边界

`jstring.arguments.describe(flow, file, node, unit)` 供使用同一求值器、`TypedCalls`
和函数单元的调用方按需使用。选择精确调用节点，结果为 `kind="argument-types"`。
`call`、`target` 分别定位调用和完整函数声明。
`arguments` 从 0 开始逐项给出 `index`、形参标识符 `parameter`、实参表达式 `argument`、
对应原始类型 `expected`、`actual` 和 `relation`。
`identity` 指所选原始类型层面相同，TypeScript 不比较更细的字面量类型。
整次查询未决时给出理由，位置清空，配对列表为空。不输出函数名、变量名、字面量或区间端点。

单独调用 `check_range(view, file, node, contract)` 才查询值约定。
如下例明确绑定本树中的函数声明及其第一个形参。

```python
from jstring import Inspector
from jstring.arguments import IntegerRange, check_range

file = "layout.py"
declaration = b"def gap(n): return 3"
source = declaration + b"\ndef row(): return gap(7)\n"
view = Inspector({file: source})
exact = view.evaluator.exact_node
target = exact(file, 0, len(declaration))
p = declaration.index(b"(n)") + 1
parameter = exact(file, p, p + 1)
c = source.index(b"gap(7)")
call = exact(file, c, c + len(b"gap(7)"))
interval = IntegerRange(file, target, parameter, 0, 4)
assert check_range(view, file, call, interval)["status"] == "outside"
assert check_range(view, file, call)["status"] == "unknown"
```

调用、声明和形参必须属于当前文件的同一解析树。同字节重新解析的另一棵树不予匹配。
若视图更新时复用未变的整棵单文件树，原节点仍有效。此处不推断运行时绑定或验证外部文档的业务合理性。
Python 额外要求所有实参都是简单十进制整数。
Java 选中形参限 `int` 或 `long`，TypeScript 限 `number`。区间端点绝对值至多为 2⁵³−1。
实际整数沿用 `scalar` 的保守范围，Java、Go 和 Rust 的无后缀十进制量绝对值须小于 2³¹。
Go 的 `int` 和 `uint` 只使用[最低保证宽度](https://go.dev/ref/spec#Numeric_types)。
Rust 的 `isize` 和 `usize` 按[至少 16 位](https://doc.rust-lang.org/reference/types/numeric.html#machine-dependent-integer-types)
核对，`-0` 仍受[取负运算](https://doc.rust-lang.org/reference/expressions/operator-expr.html#negation-operators)
的有符号限制。

单文件限 512 KiB、4096 个语法节点，单次调用限 256 个节点、1 至 16 个位置，
调用方形参最多 16 个。先用已有的独立声明查找和直接调用检查，再查局部绑定与原始类型。
除复用的索引外，每个位置只检查一份声明和一个简单实参。Go 布尔值的遮蔽检查可能逐位置扫描语法树，
最坏按位置数乘以文件节点数计。未建立全局缓存，重复查询沿用当前视图已有索引。
未测试库边界、动态模块更改、重载选择、跨文件调度、复杂值传播或真实工程。
