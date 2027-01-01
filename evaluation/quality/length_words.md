# 实参可变性与长度条件

从完整的 `draw(x, x)` 倒查 `x`。若只有 `len(x) == 0` 时会调用，那么这两次读取都只能得到空串。在 `len(x) == 1` 下，结果是否固定还取决于允许哪些输入。

```python
def paint(x):
    if x.startswith("ab") and x.endswith("ba") and len(x) <= 3:
        draw(x, x)
```

```json
{"model":"text","entry":"paint","inputMask":1,"question":"changes","selection":"sequence","conditions":"lengths","letters":"ab"}
```

用 `--match --facts argument_language --queue argument-language`。这里只有 `aba` 一种输入，返回 `absent`。上限改到 4，`abba` 也符合条件，返回 `present`。是否允许限制字母表由调用方决定。省略 `letters` 时使用未限制的普通 Unicode 标量字符串。

## 实现和边界

`conditions=lengths` 扩展原有局部文本条件，可用于 `argument_language` 的原文和自动机问题，以及 `argument_transfer` 的字段转交。识别未重写形参的长度与 0 到 16 之间的十进制整数比较，支持交换两边、相等、不等、严格和非严格上下界、布尔组合及提前退出。仅脚本的严格相等和不等语法可作等值判断。Java 另支持 `isEmpty()`。Python 和 Go 需能确认 `len` 没被遮蔽。保留原有 `conditions=local` 的假设。

| 语法 | 单位 | 🌱 的长度 |
| --- | --- | ---: |
| [Python](https://docs.python.org/3/library/stdtypes.html#text-sequence-type-str) | Unicode 标量 | 1 |
| [Go](https://go.dev/ref/spec#String_types) | 有效 UTF-8 的字节 | 4 |
| [Java](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html#length())、[脚本语法](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-ecmascript-language-types-string-type) | UTF-16 单元 | 2 |

只处理普通标量文本，不包含未配对的代理项。将每个长度判断转换为饱和计数器。达到阈值后，至少判断保持成立，恰好判断再前进一步就不能恢复。输入字符按长度权重区分，同时保留原字符条件。一个未列名的宽度类别仍可能有多个不同字符。一个输入读两次只选一种文字，所有条件和目标共用这次取值。同一调用方的各项保持关联。最多 8 个局部与字段判断，共 64 个状态，超限或无法证明有输入到达时保留复核。

## [固定对照](length_words_plan.md)

七种语法共有 280 个选点。两端的 224 个常规判断均与穷举相符。校准有 68 正、44 负，留出有 63 正、49 负，各有 28 个未知保护项。合计误报 93 → 0、漏报 0 → 0。保护项及 552 个未标注调用保留，候选 832 → 739。非空上下文 220323 → 162681 字节。两端单次求解约 358 和 723 毫秒，生成队列上下文约 31 和 62 毫秒，不含定位。CWE-135 与 193 只对应长度单位和端点问题。

`python -m evaluation.quality.length_words_study --capture NEW` 可复测。复查原有三组共 1280 个答案时，有一组早期存档中的 224 条证据和当前版本不同。同机对该组的 336 个位置分别用上个发布版和本版重新求解，两份原始答案摘要及评分摘要一致。保留历史原档。
