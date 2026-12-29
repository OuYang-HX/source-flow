# C 和 C++ 的定宽整数扩展

[目录 #192](https://cwe.mitre.org/data/definitions/192.html) 涵盖多种整数转换，[#194](https://cwe.mitre.org/data/definitions/194.html) 涉及向更大类型转换时的符号扩展。这里仅测显式加宽时的位模式，并通过独立给定的显示格式要求比较。没有约定时，负值、符号扩展本身或数学值改变均不足以判定有错误。

## 约束与接口

一个独立的 C11 或 C++17 源文件，开头分别为标准 `<stdint.h>` 或 `<cstdint>`，随后只有一个普通函数。假定实际提供这些可选的标准类型，头文件及外部宏不改变片段的语义。没有加载头文件或探测本机。只读取 `intN_t`、`uintN_t`，C++ 还须有 `std::`，N 限 8、16、32、64。

- [C11 草案 N1570 §7.20.1.1、§6.3.1.3](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf) 规定这些类型具有确定位宽、无填充，带符号定宽类型采用二补数。[C++17 的标准整数头](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/cstdint.syn) 沿用对应类型。依据 [C++ 整数转换](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/conv.integral) 和 [显式静态转换](https://www.ece.uvic.ca/~frodo/cppdraft/n4659/html/expr.static.cast)，更宽有符号目标可表示全部源值，更宽无符号目标按相应模数转换。负源值转无符号时，数值解释改变，新增位仍为一。
- 只接受未写入的唯一形参，或唯一局部的可表示十进制字面量初始化，紧接着直接返回同目标类型的显式转换。前者取完整类型域，后者取单点。控制组保留同宽、缩窄、实现宽度未明、头文件不确定、不可表示的初始化、写入和复合表达式。源码上限 16384 字节和 2048 个语法节点，选择上限 256 字节和 128 个节点，操作数括号至多 8 层。
- `jstring.portable_extensions.describe(flow, file, node, unit)` 复用 [conversions](../../jstring/conversions.py) 的定宽类型与输入域及 [extensions.project](../../jstring/extensions.py) 的高位投影。额外返回标准头与无外部宏的假设。结果不含原始值或源码。`compare(fact, required)` 另行比较 `zero` 或 `sign`，返回 `same-mode`、`same-bits`、`all-different`、`some-different` 或 `unknown`。无符号源的新增位恒零，比较另一要求仍须知道其原最高位。

## 独立标签和首次观测

[生成与计分程序](portable_extensions.py) 复用[原显示格式预言机](extension_oracle.md)的逐位前缀见证，独立核对 `sourceHighBit` 和数学值保留性。八个字段全部严格匹配才计明确位置。旧查询通过 `Inspector.at(..., facts="extensions")` 采集；新模块单独调用，另有 `public` 模式供公共接入后复验。输入仅作静态源文本，未执行、编译或导入。

采集器首次预检假定每个位置都是转换节点。冻结的一个 C 保护项因运算符优先级选中整个加法表达式。移除节点类型预设后重采旧版，保留该项的原始范围与未知标签。全部 370 个位置有精确语法节点，冻结清单和计分不变。

| 语言 | 明确加宽 | 旧版确认 | 首次候选确认 | 修订后确认 | 保护项保持未知 |
|---|---:|---:|---:|---:|---:|
| C | 120 | 0 | 120 | 120 | 63 / 63 |
| C++ | 124 | 0 | 24 | 124 | 63 / 63 |

初版沿用通用初始化查询，对 100 个 C++ 非 const 局部未给结论。复查后限于前述两语句函数，直接核对绑定身份、单一初始化写入与单一返回读取。此次修订使用了首测反馈，复测共享同一批模板，不是额外留出分数。控制组仍全部保留未知，原 `conversions` 查询的摘要未变。

| 显示要求 | 方式相同 | 异方式同位 | 全域不同 | 部分不同 |
|---|---:|---:|---:|---:|
| C | 120 | 48 | 48 | 24 |
| C++ | 124 | 50 | 50 | 24 |

488 个比较与 244 个位置分别计数。仅看实际为符号扩展且要求补零的方向，C 为 24 全域不同、12 部分不同、24 同位，C++ 分别为 25、12、25。修订后 488 个比较均匹配见证。8 位额外穷举核对见证，不增加样本数。Linux 同机两轮独立调用 370 个位置累计 48.46、49.50 毫秒，未含解析、公共调度和复查。

- 查询摘要为 `66fc356671242e63e938879c1a9ce6736426afc8189b3ab29efb17816b2b63ba`。
- 含标签规范化摘要为 `db9bff35b35019d54d0e2ae48266f7ff67508e10f4b00e0ae25e1a98981bcd42`。
- 原 `conversions` 逐项摘要组成的列表摘要为 `769df51b21b072c7861d1522e1e370a8db1a3b1f94cf1f0b519b6f8fec38206f`。

复现时在旧版环境运行基线，独立新增模块后运行计量，在公共入口已接入的环境中运行最后一次采集。输出文件须尚未创建。

```sh
python -B -m evaluation.quality.portable_extensions --mode freeze --cases extension.json
python -B -m evaluation.quality.portable_extensions --mode baseline --cases extension.json --out baseline.json
python -B -m evaluation.quality.portable_extensions --mode measure --cases extension.json --out measured.json
python -B -m evaluation.quality.portable_extensions --mode public --cases extension.json --out public.json
python -B -m unittest discover -s tests -p 'test_portable_extensions.py' -v
```
