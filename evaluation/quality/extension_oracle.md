# 整数扩展方式与显示格式约定

[独立预言机](extension_oracle.py)只生成色阶转换课堂片段，检视点是完整显式转换表达式。只通过 Tree-sitter 检查源码语法和 UTF-8 半开字节区间。不导入、编译或执行样例，不使用外部项目或诊断。首次冻结只用规范、整数数学和模拟响应。

## 语义来源与适用范围

- Java SE 21 的[整数类型](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.1)、[扩宽](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.2)、[缩窄](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.3)与[先宽后窄](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.4)共同决定目标位模式。带符号源使用符号扩展，char 为 16 位无符号整数。byte 转 char 时先扩至 int 再保留低 16 位，最终新增位仍复制源符号位。
- Go 的[整数宽度](https://go.dev/ref/spec#Numeric_types)和[非常量数值转换](https://go.dev/ref/spec#Conversions_between_numeric_types)保证定宽整数先按源符号性扩展，再保留目标宽度。只对具有确定整数类型的变量和形参确认扩展。直接转换无类型常量不能提供原始位宽。
- Rust 的[整数类型](https://doc.rust-lang.org/reference/types/numeric.html#integer-types)和[整数扩展规则](https://doc.rust-lang.org/reference/expressions/operator-expr.html#r-expr.as.numeric.int-extension)按源类型选择扩展方式。使用明确的 8 至 128 位整数，直接数值带类型后缀。
- 同宽、截断、平台宽度未明和没有确定源宽度的情形不确认扩展。不假定任何 C 或 C++ 实现，本组不覆盖这两种语言。

## 冻结分母

| 语言 | 明确扩展 | 同宽 | 截断 | 平台相关 | 无类型常量 | 合计 |
|---|---:|---:|---:|---:|---:|---:|
| Java | 43 | 7 | 9 | 0 | 0 | 59 |
| Go | 112 | 16 | 24 | 6 | 2 | 160 |
| Rust | 176 | 20 | 40 | 4 | 0 | 240 |
| 合计 | 331 | 43 | 73 | 10 | 2 | 459 |

331 个明确扩展位置中，77 个为直接形参，231 个为紧邻初始化且未修改的局部变量，23 个为带确定源类型的直接数值或字符。形参覆盖其类型的完整数学值域，其他来源为单点。源码和标签按语言、源类型、目标类型和输入形式生成。语言变体共享位模式，不代表不同现实项目。

| 类别 | 数量 |
|---|---:|
| 复制源最高位的符号扩展 | 175 |
| 新增位清零的零扩展 | 156 |
| 新增位全为一对整个值域成立 | 46 |
| 新增位全为一对部分值成立 | 41 |
| 新增位全为一对任何值都不成立 | 244 |

扩展方式由源类型决定。目标符号性影响目标整数的解释。对源码中的实际源值 x，从 n 位转到 m 位且 m > n 时，目标位模式等于 x 模 2 的 m 次方。只有带符号的负源值使全部新增位为一。单个非负值即便采用符号扩展，新增位也全为零。

## 独立显示约定

每个明确扩展位置在评分侧另有两项显示格式要求，分别要求补零或复制原始最高位。输入源码不携带要求。原始 n 位用整数取模保留，格式要求的 m 位由字符串前缀构造。按结果位模式比较，不把带符号转换本身视作问题。

涉及的值域仅为完整源类型域或单点。最高位只在一个分界处变化。核对区间两端即可给出相等或不同的见证。即便实际新增高位总是零，若约定要求复制最高位，仍需知道无符号源的最高位是否可能为一。该信息来自独立登记的输入值域，不能单靠 `highOnes` 推出。

| 要求与实际扩展方式及结果的关系 | 约定数 |
|---|---:|
| 扩展方式相同 | 331 |
| 方式不同，全部值的结果相同 | 169 |
| 方式不同，部分值的结果不同 | 77 |
| 方式不同，全部值的结果不同 | 85 |

共 662 项格式约定，仍只有 331 处可确认的源码转换。每项记录可用的相等与不等见证。值域与见证源值用十进制字符串表示，目标位模式用固定长度二进制串表示，避免大整数经 JSON 丢失精度。只在对应位置六字段全部正确时将其两项约定计入覆盖，其他情况保留待确认。约定数不计入源码分母。

## 评分与复现

清单 SHA-256 为 `26fbc6520eb7e005a5af1fc50bfab34736eb84cb2c8a25a582f05df5b2cfbc73`，含源码、精确位置、类型、数学域、事实标签、格式约定和见证。使用 UTF-8 紧凑 JSON，不含末尾换行。

1. 每个位置独立构造一次快照，向公开接口仅传文件、源码、字节范围和事实名。读取 `at(file, start, end, facts="extensions")["facts"]["extensions"]`。同一快照立即复查，保留第一次结果的深拷贝。
2. 必须返回精确的 `byteOffset`、布尔 `complete` 和列表 `reasons`。完整时原因列表为空。严格核对整数 `fromBits`、`toBits`，布尔 `sourceSigned`、`targetSigned`，以及 `extension` 和 `highOnes`。不允许整数与布尔值互代。任一字段不符单独记录，不算部分命中。
3. 不完整时要求有原因，明确扩展组记未知。控制组保持未知且未给分类时只计克制，不能计入明确命中。不完整但仍断言分类时单列 `partial-claim`，完整断言则记 `unexpected`。
4. 错位、格式不符、漏答、重查变化和接口错误各自保留。禁止删除位置、修改标签或用另一事实补齐。遇到额外或重复的标识、清单摘要不符则拒绝重放。

[七项离线测试](../../tests/test_quality_extension_oracle.py)只使用语法树、数学复算和模拟响应，不导入被测引擎。对 8 位源穷举登记的值域，其他宽度另查端点和最高位边界。穷举次数不计入样本数。

```sh
python -B -m unittest tests.test_quality_extension_oracle
python -B -m evaluation.quality.extension_oracle --inventory > inventory.json
python -B -m evaluation.quality.extension_oracle --grade responses.json > report.json
```

后续由调用方传入公开检视器类。`capture(Inspector)` 返回含 `sha256` 和 `records` 的可序列化数据，记录含 `key`、内层 `response` 或异常类型 `error`，复查不同时标记 `unstable`。`score(packet)` 重放，`evaluate(Inspector)` 一次完成采集和计分。完整报告也能交给 `--grade`。
