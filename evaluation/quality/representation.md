# 数字字面量的表示

[表示查询](../../jstring/representation.py)只分析快照中选中的单个数字字面量。整数报告写法的进制和它表示的整数。十进制实数回答一个数学问题，即对应的有理数在指定 IEEE 754 格式中是否存在完全相等的有限值。

| 上下文 | 选中内容 | 结果 |
| --- | --- | --- |
| Java | `0xffff_ffff` | 十六进制，值为 -1 |
| Java、Go、C、C++ | `010` | 八进制，值为 8 |
| Rust、SQLite | `010` | 十进制，值为 10 |
| Java | `16777217.0f` | binary32 精度不足 |
| Java | `16777217.0` | binary64 可以精确表示 |
| JavaScript | `0.1` | binary64 无相等的有限值 |
| Go `var gap float32 = 0.125` | `0.125` | binary32 可以精确表示 |
| Go `const gap = 0.125` | `0.125` | 未明确目标格式 |

`complete=true` 表示可以回答所选问题。整数返回 `kind=integer`、`radix` 和 `value`。实数返回 `kind=decimal`、`format`、`exact` 和 `reasonCode`，没有原始数字或近似值。未知时 `kind=unknown`、`complete=false`，`reasons` 说明原因。`evidence` 的 `literal` 记录字面量位置，`declared` 记录采用的 Go 或 ArkTS 显式类型位置。位置包括文件、行号和半开的 UTF-8 字节区间。原始结果仅见于整数的 `value`。

`exact=false` 可以是预期的数值近似。判断程序是否有问题还需要使用场景、容差、后续运算和目标实现。本查询不预测编译成功与否、转换后的存储值、运行时舍入或字符串解析行为，也不判断代码缺陷。整数只报告字面量自身的值，例如赋给较窄类型可能产生后续转换。某些语言会拒绝极端实数字面量，例如 Java 的非零数舍入到无穷或零时有单独的编译规则。

## 可以证明的范围

要求精确选中当前快照内的数字节点并检查其父节点。支持常见的直接初始化、返回或表达式语句位置，SQL 限无别名的投影项。表达式整体、类型字面量、属性键、宏参数、用户定义后缀、带一元符号的整体及依赖推断的格式可能返回未知。并非所有合法字面量语法都在范围内。

| 语言 | 采用的语义与限制 |
| --- | --- |
| Java | [JLS §3.10](https://docs.oracle.com/javase/specs/jls/se25/html/jls-3.html#jls-3.10.1) 决定进制、后缀和非十进制整数的有符号解释。无 `L` 的整数按 32 位，有 `L` 的按 64 位。十进制实数以 `f/F` 结尾时按 [binary32](https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html#jls-4.2.3)，默认和 `d/D` 按 binary64。 |
| JavaScript、TypeScript、TSX | [ECMAScript 数字语法](https://tc39.es/ecma262/multipage/ecmascript-language-lexical-grammar.html#sec-literals-numeric-literals)、[Number](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-ecmascript-language-types-number-type) 与 [TypeScript number](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html)。实数按 binary64，排除旧式前导零和 BigInt。 |
| ArkTS | 仅在直接声明明确写出 [number](https://developer.huawei.com/consumer/en/doc/doccenter-getting-started/arkts-language-guide-types/) 时采用该类型的双精度语义。 |
| Go | [整数前缀](https://go.dev/ref/spec#Integer_literals)采用 Go 1.13 及以后的常见语法。[无类型常量](https://go.dev/ref/spec#Constants)不推断存储格式。只在无导入文件中的包级单变量或常量直接初始化、类型明确为未遮蔽的 [float32 或 float64](https://go.dev/ref/spec#Numeric_types) 时使用该格式，复用快照内的同包声明索引。 |
| Rust | [字面量规则](https://doc.rust-lang.org/reference/expressions/literal-expr.html) 和[数值类型](https://doc.rust-lang.org/reference/types/numeric.html)。实数仅接受显式 `f32`、`f64` 后缀。固定宽度的整数后缀须能容纳该值。无后缀整数限 0 至 127，排除平台相关后缀。 |
| Python | 依据 [Python 3 整数字面量](https://docs.python.org/3/reference/lexical_analysis.html#integer-literals)识别显式进制，拒绝如 `010` 的旧写法。[浮点实现](https://docs.python.org/3/tutorial/floatingpoint.html#representation-error)依赖平台，未指定环境时不确认格式。 |
| C、C++ | 按 [C11 草案 §6.4.4.1](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf#page=80) 和 [C++ 整数字面量](https://eel.is/c++draft/lex.icon)检查常见十进制、前导零八进制、十六进制及整数后缀。单个 `0` 按八进制语法归类。C++ 采用支持二进制前缀的版本，C 不假设 C23。缺少目标实现时不确定[浮点格式](https://eel.is/c++draft/basic.fundamental)。 |
| SQL | 以默认 SQLite [数字字面量](https://www.sqlite.org/lang_expr.html#literal_values_constants)和 [REAL 格式](https://www.sqlite.org/floatingpoint.html)为准。前导零保留十进制，支持小型十六进制整数。带小数点或十进制指数时检查 binary64。排除版本相关的下划线和其他方言。 |

## 表示判定

按 [IEEE 单精度和双精度存储结构](https://docs.oracle.com/cd/E19957-01/806-3568/ncg_math.html)处理正规数和次正规数。设精度为 `p`，最小正次正规数为 `2^q`，正规数最大无偏指数为 `E`。binary32 的三个参数为 24、-149、127，binary64 为 53、-1074、1023。最大有限值为 `(2^p - 1) × 2^(E - p + 1)`。

把十进制数精确化成最简分数。零直接命中。非零值按下列顺序判断。

1. 超过最大有限值时返回 `overflow`，小于最小正次正规数时返回 `belowQuantum`。这两个名称只描述数学范围。
2. 分母不是二的幂时返回 `nonDyadic`。
3. 去除分子末尾的二进制零后，若剩余有效位超过 `p`，或该数不是 `2^q` 的整数倍，返回 `precision`。
4. 其余返回 `exact`。中间过程没有先转为宿主浮点数。

在解析指数和构造分数之前，字面量最多 1,200 字节，整数字面量最多 128 字节，显式指数部分最多四位数字且绝对值不超过 1,200。整数结果绝对值须小于 `2^53`，以便 JSON 消费方精确读取。词形检查随输入长度线性增长，分数约分及位数比较受上述长度和指数预算限制。语法作用域最多向上 128 层。Go 检查文件顶层最多 4,096 个子节点，首次同语言索引沿用 4,096 个文件及 200,000 个语法节点的默认预算。

## 独立评测

[清单与计分脚本](representation.py)先固定手工整数值、十进制标签、未知对照和字节位置。边界用 1,400 位十进制精度从两个格式的最小间距、最小正规数和最大有限数构造，另取相邻点的中点。生成过程独立于候选的有理数约分和有效位判断。脚本仅把查询交给预测函数，逐字段比较答案，检查位置和复查稳定性。重复输入、解析或选择失败、清单变化均阻止评分。输入只有课堂常量，未经编译、导入或执行。

| 分组 | 查询 | 旧 scalar 返回数值 | 新事实吻合 |
| --- | ---: | ---: | ---: |
| 二进制整数 | 12 | 11 | 12 |
| 八进制整数 | 17 | 17 | 17 |
| 十进制整数 | 39 | 30 | 39 |
| 十六进制整数 | 27 | 18 | 27 |
| binary32 实数 | 41 | 6 | 41 |
| binary64 实数 | 92 | 30 | 92 |
| 合计 | 228 | 112 | 228 |

95 项整数中，旧接口可读出的 76 个整数值都吻合。133 项实数中，旧接口给出 36 个数值，未提供目标格式的可表示性判定。新接口命中 78 项精确和 55 项非精确，后者包括 `nonDyadic` 34 项、`precision` 15 项、`belowQuantum` 和 `overflow` 各 3 项。39 项未知对照全部保持未知。旧接口在其中 17 项可独立读出数值，这些查询的支持范围与新接口不同，不据此认定旧接口误判。

[专项测试](../../tests/test_representation.py)补查 12 个 IEEE 位模式的完整十进制展开、70 次小数往返、同包遮蔽、类型位置、前缀与后缀、快照隔离和预算。以上数据来自手写和有限生成的开发样例，不能外推实际程序的准确率。

在同一隔离环境先放入 0.12.0 版 `jstring` 及评测脚本，再替换为待验包。输出文件独占创建。

```sh
python -B -m evaluation.quality.representation --mode freeze --cases oracle.json
python -B -m evaluation.quality.representation --mode baseline --cases oracle.json --out baseline.json
# 切换到待验版本
python -B -m evaluation.quality.representation --mode baseline --cases oracle.json --out replay.json
python -B -m evaluation.quality.representation --mode representation --cases oracle.json --out result.json
python -B -m unittest discover -s tests -p test_representation.py
```

Linux、Python 3.13.5 上，每轮 267 条输入。初查包括构造快照、精确选择及首次查询，复查使用同一快照。0.12.0 版旧接口单次累计为 27.85 / 3.62 毫秒。待验包在同一进程中预热一轮后交替次序测量七轮，每轮核对答案。旧 `scalar` 初查和复查中位耗时为 17.31 / 3.23 毫秒，`representation.describe` 为 20.61 / 5.62 毫秒。直接查询计时不含公共入口的复查缓存。

- 输入摘要为 `2e884759690d5260a6e8e3620e429baae53f52233156406efe4aa905afa92936`。
- 含标签清单摘要为 `dc852adc55121c6888c6284150ba06cdd18f872ae2efd0f75d5306c8902b6c10`。
- 旧标量及重放摘要均为 `6fdfdc38cbfb63b3ebf4970acfafb8987b0f62d414df2500037e1139350786a5`。
- 新预测摘要为 `16ec49d3e2356db10fb4145defc6e728ffb765099ddef1b965f6d03041c8f642`。
