# 当前 Java 接收者上的纯方法

0.60 增加了显式的 `members="nonvirtual"`。已有规则定位到一条断言，且它依赖当前接收者上的短方法时，可以对这一处单独查询。

```python
from jstring import Inspector, Request

src = b"""class Paper {
    private int shift(int x) { return x + 1; }
    void paint(boolean dark) { assert !dark || this.shift(1) == 3; }
}"""
i = src.index(b"assert ")
selection = Request("Paper.java", i, src.index(b";", i) + 1,
                    "finite_assertions",
                    {"members": "nonvirtual", "loops": "structured", "integers": "java32"})
reply = Inspector({"Paper.java": src}).decide(selection)
assert reply.answer["facts"]["finite_assertions"]["enabled"]["failureRows"] == [1]
```

这条断言在启用断言、`dark` 为真时失败。输入是源码快照和半开 UTF-8 字节范围。求解器只解析这些文本。声明位置和调用位置保留在答复里。调用者需确认 Java 程序具有合法绑定，且调用时实例已经完成初始化。

- 支持无显式继承关系的普通类、当前接收者和唯一能确定的普通声明。显式调用 `this` 或省略接收者均可。实例方法必须是 `private`、`final` 或声明在 `final` 类中。遵循 [Java 语言规范第 8.4.3.3 节](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.3.3) 有关覆盖的限制。`Object` 上可能重名的方法另行排除。
- 仅展开含一条返回语句的受限表达式。形参最多 8 个，形参与返回值只支持 `int`、`boolean`。可写字段、循环引用、需要经其他对象分派和同名声明有歧义时保留未决。整数语义沿用[原有选项](brush.md)。预算不足不能当成断言通过。
- 要同时指定 `loops="structured"` 和 `integers="java32"`。当前选项不与 `providers` 混用。提供其他类的查询仍走[指定声明投影](swatch.md)。普通查询不会自动展开实例方法。

## 分开看专项题和已有公开回归

[预登记](pigment_plan.md)和[独立标签](pigment_cases.md)先于答复冻结。对比两档 `members`，固定题目、位置、其他条件和计分。按普通题只要任一输入在启用断言时发生过失败就算正例。未决保留在送审队列里。

| 专项题 | 已解 | 未决 | TP | FP | TN | FN | 送审 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 只定位 | — | — | 55 | 41 | 0 | 0 | 96 |
| `declared` | 0 | 96 | 55 | 41 | 0 | 0 | 96 |
| `nonvirtual` | 96 | 0 | 55 | 0 | 41 | 0 | 55 |

核对了 96 个位置使用的 141 项实例方法声明证据。启用和禁用断言各有 360 行输入结果，新档全部与登记一致。另 16 道保护题两档均拒答。

[原有 SARD 111 教学组](swatch.md)没有一处用上新增的实例方法证据。98 个候选点中仍为 18 个排除、18 个保留、62 个未决。94 个有方法级标签的样本仍送审 76 个，TP 34、FP 42、TN 18、FN 0。校准部分和原留出部分的 FP 各为 12、30。这个组已用于多次回归，不计作新留出或新编号。不能把专项题的降噪比例外推到这个组。

## 代价

下表是每种查询方式各处理 210 个位置的合计时间。分别统计每个位置从创建 Inspector 到答复，以及在同一实例上复查一次。每台 24 对，包含第一轮，配对比取逐对新档除以旧档的中位数。读盘、定位、编码和后续检视用时另计。

| 设备 | 首查中位 ms | 首查 P95 ms | 首查配对比 | 复查中位 ms | 复查 P95 ms | 复查配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 77.662 → 109.311 | 85.378 → 113.216 | 1.4157 | 5.311 → 6.305 | 6.295 → 7.859 | 1.1905 |
| Linux B | 132.390 → 187.914 | 140.966 → 194.513 | 1.4113 | 9.520 → 10.562 | 10.024 → 12.098 | 1.1005 |
| Windows | 132.460 → 183.142 | 190.629 → 258.403 | 1.3872 | 8.766 → 10.328 | 12.032 → 14.921 | 1.1318 |

专项题首查用时约为原来的 2.21 至 2.27 倍。公开组首查增加约 6% 至 7%，复查配对比为 0.9990 至 1.0041。对缺少这类调用的项目，保留已有选项更划算。Linux A 另测 192 对指定 `state` 的增量检视。中位数 18.996 → 18.946 ms，P95 为 23.498 → 23.11 ms。

[原始答复与计时](results/pigment/)可用 `python -m unittest tests.test_pigment_release` 离线核对。完整重放另需同一教学压缩包和 ast-grep。
