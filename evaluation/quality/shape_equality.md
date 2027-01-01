# 参数值的相等与数值条件

`value_schema` 延用[原有结构判断](ink_shape.md)。例如
`{"index":0,"schema":{"type":"array","uniqueItems":true,"items":{"enum":["cyan","gold"]}}}`
要求数组成员属于两个颜色之一且不重复。`const` 支持对象和数组。
对象按字段集合比较，数组按位置比较。布尔值和数字不同。`1.0` 和 `1` 代表同一个数。

只在存在值约束时分配等价类。每次调用内共同编号，对象键与字符串使用相同编号空间，便于检查字段名。根据 `minimum`、`maximum`、`exclusiveMinimum`、`exclusiveMaximum` 划分区间，按 `multipleOf` 正整数因子记录整除关系。证据记录分区编号和关系位，省去实际参数值。阈值为显式契约中的安全整数，浮点阈值仍不在 CLI 的输入范围内。数值按该语言的普通有限字面量处理，遇到整数边界舍入保留未知。

采用 [2020-12 验证词汇](https://json-schema.org/draft/2020-12/draft-bhutton-json-schema-validation-01) 的默认注解语义。`format`、`content*`、`default` 等注解会列在 `annotations` 中。它们不会触发内容解码、补全缺失值或验证格式。需要检查格式时不能把这个队列的暂缓结果当成格式证明。

## [逐条比较](shape_delta_plan.md)

每列都是同一批 1,300 条[公开标签](ink_shape_plan.md#independent-public-labels)。两种源码语法、两个系统分别计分，题数不相加。

| 语法 | 一致 | 未知 | 有效仍保留 | 无效漏留 | Linux | Windows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| JS | 384 → 840 | 460 | 565 → 247 | 0 | 310 ms | 647 ms |
| Python | 388 → 844 | 456 | 563 → 245 | 0 | 278 ms | 624 ms |

两个系统的逐项票与保留位一致，每种语法新增 456 条一致，零错判、零退步、零未知丢失。其中 158 条来自 `format`、`content`、`default` 三个注解文件，另 298 条分布在相等、边界、组合等文件。二者都没有引入新的数据流路径或 CWE 计数。[首个失败候选](results/shape_equality/rejected/delta.json)遇到空集合时跳过成员判定，每种语法错放 6 条。修复了只按元素激活成员关系的问题，未改标签。

一次采集的 Linux 时间比 0.193 的 234/236 ms 更长。计入更多求解和负结论回放，未做多轮独立计时，不能推出固定开销。复用 [300 个位置](results/shape_equality/delta.json)的既有定位，核对结果与队列共 78 ms（Linux）和 161 ms（Windows），没有变化。
