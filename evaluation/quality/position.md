# 截取与边缘空白

使用[字面变换选项](replace.md)观察截取、去除空白、拼接之后的文本。沿用相同的行相关性、预算和调用作用域，支持组合和嵌套。无需编译或导入目标程序。

| 语法 | 位置与边界 | 无参去空白 |
| --- | --- | --- |
| [Java](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html) | `substring` 按 UTF-16 单元，越界或逆序未知 | `trim` 去除两端不大于 U+0020 的字符 |
| [JS、TS、TSX、ArkTS](https://tc39.es/ecma262/multipage/text-processing.html#sec-string.prototype.slice) | `slice` 按 UTF-16 单元，越界裁到末端，逆序为空 | `trim`、`trimStart`、`trimEnd` 使用 [ECMAScript 空白与行终止符](https://tc39.es/ecma262/multipage/ecmascript-language-lexical-grammar.html#sec-white-space) |
| [Python](https://docs.python.org/3/library/stdtypes.html#common-sequence-operations) | `s[i:j]` 按码点，允许省略边界，越界截短 | [strip、lstrip、rstrip](https://docs.python.org/3/library/stdtypes.html#str.strip) |
| [Go](https://go.dev/ref/spec#Slice_expressions) | `s[i:j]` 按字节，允许省略边界，越界或逆序未知 | [strings.TrimSpace](https://pkg.go.dev/strings#TrimSpace) |

只处理五位内、无前导零的非负十进制字面下标，区间左闭右开。仅接受能完整解码的结果。例如 `🌲X` 从下标 1 开始截取，Python 得到 `X`，Java、JS 与 Go 可能切断字符，因而不判定。这项限制适用于当前 Unicode 文本模型。不会对字节片段做替代解码，也不假定一个码点等于一个可见字符。

## 可验证范围

[手标画签](position_cases.md)在七种语法下分别验证两个独立问题。编号 796 检查只消掉边缘空白后是否还有空格，编号 797 检查只删除某个固定位置后是否还有指定标记。上位编号不据此自动计分。每个编号常规 56 题、保护 28 题。校准与留出各占一半。

[选择器](results/position/calls.yml)命中 254 个候选，168 个指定调用和实参都命中，其余 86 个没有标签，不计误报。112 个常规判断全部与行级标注一致，56 个保护项均为未知且保留。按已标注位置计算，待审 168 → 112，误留负例 56 → 0，正例丢失 0。该比例只描述本组受控问题。

Linux 单轮定位 72.2 ms，审查 186.4 ms，生成原始页面和队列页面分别约 6.0 与 29.7 ms。包含空页时从 108,358 降到 101,806 字节。用 `python -m evaluation.quality.position_study` 离线复核[登记和答案](results/position/checks.json)。
