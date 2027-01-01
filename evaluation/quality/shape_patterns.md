# 从字段名和文本检查契约

`value_schema` 复用[已有的 Thompson 自动机](../../jstring/regular_words.py)，支持[在字符串内搜索](https://json-schema.org/draft/2020-12/draft-bhutton-json-schema-validation-01#section-6.3.3)和[按键选择多组约束](https://json-schema.org/draft/2020-12/json-schema-core#section-10.3.2.2)。

```json
{
  "index": 0,
  "schema": {
    "properties": {"inkRed":{"maxLength":4}},
    "patternProperties": {
      "^ink":{"minLength":3},
      "Red$":{"pattern":"^r"}
    },
    "additionalProperties":false
  }
}
```

`inkRed` 要同时满足三项条件。`rose` 符合，`ra` 太短，`blue` 首字母不符。`inkBlue` 只受长度下限约束。`propertyNames` 只检查键名，不会给字段值做已检查标记。多层组合可配合[已检查字段集合](shape_coverage.md)。

支持大小写敏感的 Unicode 标量、首尾锚点、普通分组、选择、字符范围和有限计数等子集。点号跳过 CR、LF、U+2028 和 U+2029。无锚点使用两个可消费任意字符的循环，避免逐个起点重试。不会调用宿主的回溯正则引擎。无法判定的语法、前后查找、反向引用和超限保留复核。

单契约最多 32 个不同模式，每个最多 128 个字符、256 个状态、计数至 64。每份投影将不同键与字符串合并编号，计算字符数与展开后匹配代价的乘积，超过 262144 则停止。报告保留各编号对应的匹配位，队列可重放逻辑组合。位表来自求解时的投影，无原文时不能独立证明原始字符串内容。

## [固定对照](shape_patterns_plan.md)

对同一批 1300 个断言，每种语法新增 80 个正确判断。22 个无法编码的断言仍在未知和队列中。全部 537 个不符合契约的输入均保留，常规错答、丢失旧的正确答案、丢弃未知均为零。两端逐项相同，原 300 个教学位置保持一致。

| 语法 | 正确 | 未知 | 有效仍送审 | [Linux](results/shape_patterns/public.json) | [Windows](results/shape_patterns/windows/public.json) |
| --- | ---: | ---: | ---: | ---: | ---: |
| JS | 1029 → 1109 | 271 → 191 | 144 → 99 | 356 ms | 755 ms |
| Python | 1033 → 1113 | 267 → 187 | 142 → 97 | 323 ms | 662 ms |

计时口径同上一批。Linux 两组比上一轮单次采集分别多约 43、34 ms，其中包括新增的搜索和负结论回放。此处只衡量结构契约，不扩充 CWE 统计。

独立的 [Node 对照](results/shape_patterns/reference.json)在 Linux 上以 `RegExp(p,'u')` 检查固定 353 个表达式与 597 个短文本，共 210741 对，没有差异。可选命令为 `python -m evaluation.quality.pattern_reference`。Node 仅用于这个对照。
