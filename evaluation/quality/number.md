# 只问选中的 Number 位表达式

0.61 在 `number_bits` 中提供 `scope="expression"`。返回值表示该表达式求值时的 JavaScript Number 结果。它不能证明语句可达。JS、TS 和 TSX 中的简单算术、括号、移位和位运算可以嵌在其他结构里。需要跟踪局部变量或写入时仍用原有前缀模式。

```python
from jstring import Inspector, Request

code = b"function draw(){ return paint(1 << 33); }"
start = code.index(b"1 <<")
q = Request("page.js", start, start + len(b"1 << 33"), "number_bits",
            {"required": "mathematical-integer", "scope": "expression"})
result = Inspector({"page.js": code}).decide(q)
part = result.answer["facts"]["number_bits"]
assert part["value"] == 2
assert part["comparison"]["effect"] == "changed"
```

移位距离经过 Number 转换和 5 位掩码，这里等效于左移 1 位。`mathValue` 是另算的数学参考值，不能推断作者的意图。适用前提见[语义模型](number_bits.md)、[ECMAScript Number 操作](https://tc39.es/ecma262/multipage/ecmascript-data-types-and-values.html#sec-ecmascript-language-types-number-type)。带变量、赋值、更新、调用及不能确认的整数转换会保留未决。ArkTS 保留自己的前缀约定。

## 第一次公开数据对照

[冻结条件](number_plan.md)列出了七个目录、输入清单和评分方式，使用 [TC39 Test262 的固定提交](https://github.com/tc39/test262/tree/3bdf15a6e251c469fea90cc613486b84272785a7/test/language/expressions)。[独立读取器](test262_values.md)只读取测试源码，没有运行任何脚本。这里验证 JavaScript 的数值语义，没有新增 CWE 计分。

- 共 233 个文件。7,618 处候选中剔除 470 处 BigInt、115 处运算与目录不直接对应、12 处不支持的断言形状和 18 处不能确认的标签。149 个文件提供了 7,003 处可核对的整数期望，84 个文件仍在清单中。
- ast-grep 产生 36,462 个语法位置。只按独立登记的字节区间交叉核对，7,003 处目标全部命中。其他位置没有可用标签，不能用于计算误报。
- 整个文件只属于一个分组。原查询未得到完整答案。只对旧档未决再补问表达式的组合成绩与表达式档相同。

| 分组 | 文件 | 有标签的文件 | 期望值 | 表达式正确 | 错误 | 未决 |
|---|---:|---:|---:|---:|---:|---:|
| 校准 | 183 | 119 | 5,720 | 52 | 0 | 5,668 |
| 原留出 | 50 | 30 | 1,283 | 9 | 0 | 1,274 |
| 合计 | 233 | 149 | 7,003 | 61 | 0 | 6,942 |

精确回答率仅 **0.87%**。其中 6,175 处耗尽整文件预算，另有 767 处不支持。这个选项虽然只解释选中的表达式，仍预先检查 8,192 个节点和 262,144 字节的全文件上限。大量小表达式与外围代码共用这项限制。保留这次基线，便于按相同位置验证后续改善。

## 同一设备的成对计时

每个有标签的文件只取按位置排序的第一个命中，共 149 个查询。每台 24 对，轮换文件起点与新旧顺序。首查含创建 Inspector，复查用同一实例。表中是每轮合计，配对比为逐对用时之比的中位数。读取、定位和序列化另计。

| 设备 | 首查中位 ms | 首查 P95 ms | 首查配对比 | 复查中位 ms | 复查 P95 ms | 复查配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 87.400 → 74.638 | 96.540 → 82.489 | 0.8665 | 3.625 → 6.124 | 4.287 → 9.586 | 1.7349 |
| Linux B | 176.034 → 153.851 | 182.820 → 160.347 | 0.8755 | 7.052 → 11.332 | 7.397 → 17.745 | 1.6366 |
| Windows | 248.742 → 196.501 | 273.014 → 234.450 | 0.8508 | 9.796 → 14.759 | 11.279 → 19.117 | 1.5072 |

首查配对比在 0.85 至 0.88 之间，复查用时增加约 51% 至 73%。两档完成的工作不同，且大量位置因文件限额提前退出。不能用这组时间估计完整支持后的吞吐。Linux A 另测 192 对指定 `state` 的增量检视。中位数 18.982 → 18.896 ms，P95 为 23.355 → 22.844 ms。

[数据包](results/number/)保留清单、位置、答复和逐轮时间，不附上游源码。可用 `python -m unittest tests.test_number_release` 离线核对。
