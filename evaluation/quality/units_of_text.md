# 小型文本常量的计量单位

## 预登记

仅对独立手写的 UI 标签和版式函数解析源码。选择普通字符串字面量、纯文本常量，
或语言内置的长度表达式。先锁定样例、期望、位置、协议和计分脚本，再查询原有能力和新模块。
不执行、编译或导入任何目标程序。

三种计数按 [Unicode 16.0 第 3 章](https://unicode.org/versions/Unicode16.0.0/core-spec/chapter-3/)
的标量值、UTF-8 和 UTF-16 定义手填。UTF-8 统计编码自身的字节数，UTF-16 统计
16 位代码单元数，不另添签名字节、终止符或其他元数据。
只考虑能够确认的标量序列，不把孤立代理码点计为标量。
不做任何规范化，不推断字素簇、字体、屏幕列宽、像素、语言环境或用户感知字符数。

| 源码操作 | 规范依据及本子集中的计量 |
| --- | --- |
| Java `.length()` | [String.length](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/lang/String.html#length()) 计 UTF-16 单元 |
| JavaScript、TypeScript、TSX `.length` | [ECMAScript String](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-ecmascript-language-types-string-type) 计 UTF-16 单元。仅普通字符串表达式，参见 [TypeScript 类型擦除](https://www.typescriptlang.org/docs/handbook/2/basic-types.html#erased-types) |
| ArkTS `.length` | [ArkTS 字符串指南](https://developer.huawei.com/consumer/en/doc/doccenter-getting-started/arkts-language-guide-strings/) 明确计 UTF-16 单元 |
| Python `len(…)` | [len](https://docs.python.org/3/library/functions.html#len) 计 [str](https://docs.python.org/3/library/stdtypes.html#text-sequence-type-str) 的码点数。本表已排除孤立代理码点，因而等于标量数 |
| Go `len(…)` | [Go String types](https://go.dev/ref/spec#String_types) 计字符串的字节。只把确证为 UTF-8 的文本映射到 UTF-8 字节数 |
| Rust `.len()` | [str::len](https://doc.rust-lang.org/std/primitive.str.html#method.len) 计 UTF-8 字节 |

不预置目标单位。仅当外部显式给出当前文件、同一解析树中的精确长度表达式和所需单位时，
比较此表达式对当前文本的结果。分别标记单位相同 `same-unit`、单位不同但计数相同
`equal-count`、数值不同 `different-count`。同时报告单位相等与数值相等两个布尔值。
不把单位或计数不同解释为缺陷。

## 样例和分母

| 组 | 查询 | 依据 |
| --- | ---: | --- |
| direct | 96 | 八种语法各 12 个直接计量，包括空串、ASCII、预组字符、组合符号、中文、非 BMP、旗帜、变体选择符、修饰符和连接序列 |
| bare | 24 | 不带计量操作的字面量，仅报告三种计数 |
| grouped | 8 | 直接计量带括号的操作数 |
| escape | 8 | 部分源码字符表示一个制表符，按解码文本计量 |
| joined | 14 | 七种支持字面量加法的语法各两例，不对 Rust 字符串切片假定加法 |
| documents | 72 | 每种语法三份文本，每份以三种单位分别查询 |
| open | 40 | 动态值、超过 256 个标量、疑似同名遮蔽、非文本、编码不明及不支持的语法 |
| invalid | 6 | 异树、异文件、错节点、不支持的单位、缺少计量操作或文档类型不符 |

共 220 份不同源码、268 个不同文件与输入及要求组合。文档组复用 24 份源码，
换要求的查询不能当作新的独立源码。预期 150 个纯事实、24 个同单位、22 个仅计数相同、
26 个计数不同和 46 个未决。真值表独立于解析器和待测程序。仅位置和输入哈希使用源码编码。

## 核对与复现

旧版对有明确文本操作数的输入查询既有字符串常量能力，另对每个所选表达式查询局部值。
局部值为整数记 `integer`，否则文本已知记 `constant`，其余记 `open`。这是结构覆盖，
不能从中推断已有单位判断。为避免写出原值，旧版只保留这些类别。

新模块逐项核对状态、三种计数、内置语义、对应单位、计量值、外部要求及比较结果，
另核对完整表达式和操作数的文件、行和半开字节区间。
确定且全部吻合记 `matched`。有理由、无部分断言的预期未决记 `guarded`。
应确定却未决、错误确定、位置或证据错误、异常和重复结果不稳均单列失败，不删困难输入。
保留所有分组和语言的分母，不能用部分通过抵消其他退步。

在项目根目录执行以下命令。

```sh
python -B -m evaluation.quality.units_of_text --freeze
python -B -m evaluation.quality.units_of_text --baseline
python -B -m evaluation.quality.units_of_text
python -B -m unittest -q tests.test_units_of_text
```

七轮独立进程交替交换顺序，报告 268 次首次查询和立即复查的累计时间中位数，
不含解析、构建文档、选择与评分。只为新事实记录紧凑 JSON 总字节数。
两条路径返回不同证据，时间仅描述各自成本。

## 冻结后记录

以下为运行后补记。上文和独立计分脚本保留原样。

| 冻结项 | SHA-256 |
| --- | --- |
| 输入、单位文档、计数真值和位置 | `13f4015a1b58f9e535fc1f97b323e83193f9a89ce5e5dbdce23a71ed81f18115` |
| `evaluation/quality/units_of_text.py` | `c37e4c27aa071b2780df76db5affc9f8e87f58c15004f802ec3e839b52897430` |
| 本节标题前的协议，截止到上段行尾换行 | `2baef2ed23fdd4d62d0fe53213e677dcbb9d6d042917732881438cdd6413c004` |
| 基线 `scalar.py` | `1483ef67fd43ef248ad8f664cac69d8baa52e3bc8a396e415f4b5d26be408b3e` |
| 基线 `builtin_names.py` | `b58152a3acc447f02cab050d4d0d68e7f4845c848d4bed9f408333d308afa99c` |

旧版 241 次查询取得常量，26 次未决。唯一取得整数的查询是非文本数组长度，属于保护例。
新事实 222 项完整匹配、46 项按约定保留未决、0 失败。七轮的非计时字段相同。
其中 150 次只返回事实。指定单位的 72 次查询按预登记得到 24 次单位相同、
22 次仅计数相同和 26 次计数不同。另有 11 项独立单测通过，不计入冻结分母。

| 语法 | 完整匹配 | 保留未决 | 失败 |
| --- | ---: | ---: | ---: |
| Java | 28 | 10 | 0 |
| JavaScript | 28 | 5 | 0 |
| TypeScript | 28 | 5 | 0 |
| TSX | 28 | 4 | 0 |
| ArkTS | 28 | 4 | 0 |
| Python | 28 | 7 | 0 |
| Go | 28 | 6 | 0 |
| Rust | 26 | 4 | 0 |

旧版首次查询和复查耗时中位数分别为 39.107 和 13.480 毫秒。
新事实分别为 25.161 和 4.131 毫秒，首次结果紧凑 JSON 合计 98949 字节。
环境为 Linux x86-64、Python 3.13.18、tree-sitter 0.25.2，
Java 0.23.5、JavaScript 0.25.0、TypeScript 与 TSX 0.23.2、ArkTS 0.3.0、
Python 0.25.0、Go 0.25.0 和 Rust 0.24.2 语法包。

## 接口和解释

使用当前分析视图的 `flow`、文件名、精确节点及函数单元按需调用。
下面的 `operation` 是完整的长度调用或属性访问节点。

```python
from jstring.units_of_text import TextRequirement, describe

facts = describe(flow, file, operation, unit)
document = TextRequirement(file, operation, "utf8-bytes")
checked = describe(flow, file, operation, unit, requirement=document)
```

返回 `kind="text-units"` 和 `status="known"` 或 `"unknown"`。
`counts` 的三个键分别是 `unicode-scalars`、`utf8-bytes`、`utf16-units`。
`expression` 和 `operand` 给出完整表达式和文本操作数的文件、行及半开 UTF-8 字节位置。
不输出源码文本、变量名或常量内容。

长度表达式的 `operation` 标识语法，`basis` 给出语言定义的计量基础，
`unit` 是在已确认文本上对应的上述三种单位之一，`count` 为所选操作的计数。
Python 码点与标量、Go 字节与 UTF-8 字节的对应仅限已验证的普通文本。
单独选择字面量或纯文本常量时，以上四项为空。

未指定要求时 `comparison=None`。外部要求须绑定同一文件、同一解析树的完整计量表达式。
比较对象的 `unit` 和 `count` 为所需单位及该单位的计数，`sameUnit` 和 `sameCount`
分别检验单位与数字。只有前者能确认使用了请求的计量单位。
例如字母和一个补充平面标量组成的两标量文本，若字母是 ASCII，则需 5 个 UTF-8 字节、
3 个 UTF-16 单元。换成纯 ASCII 文本时三种数字相同，仍须看要求指定哪种单位。

## 限制

接受普通单行引号字面量、括号和两侧均已证实是文本字面量的加法，排除 Rust 加法。
复用已有标量事实和常量解码，仅支持简单的反斜线、双引号、换行、回车及制表转义。
不对任意字节转义、孤立代理码点、模板、原始字符串、动态对象、外部编码或本地变量猜测文本。
Python 和 Go 的 `len` 需要内置名称和直接调用环境均可确认。Go 要求单文件自包含包。
Python 限独立表达式或单一普通函数，Rust 限单一普通函数的直接调用。
未对额外运行时注入、外部构建参数、字体及展示环境作判断。

文件上限 512 KiB 和 4096 个语法节点，所选表达式上限 4096 字节和 128 个语法节点。
文本层次至多 8 层、至多 8 个字面量、解码后至多 256 个标量。
严格 UTF-8 和无额外签名的 UTF-16 编码只对这些小常量计算。
现有视图可复用内置名称及常量索引，本模块不另建全局缓存。
任何证据缺失都保留理由并清空计量结论。
