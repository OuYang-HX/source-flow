# 显式提供 Java 常量与助手的声明

0.52 在 `finite_assertions` 上扩展[既有 Java 选项](brush.md)。适用于消费方方法只读其他已知类的少量常量，或调用其中简单静态函数的情况。调用方提供不可变源码快照和精确的类名区间。引擎不会查询目录、类路径或网络，也不需要 Java 工具链。

```python
from jstring import Inspector, Request

src = b"class Paper { void draw(boolean blue) { assert blue || Ink.twice(1) > 2; } }"
other = b"""public final class Ink {
    private static final int SCALE = 2;
    public static int twice(int x) { return SCALE * x; }
}"""
view = Inspector({"Paper.java": src, "Ink.java": other})
lo = src.index(b"assert ")
where = ("Paper.java", lo, src.index(b";", lo) + 1, "finite_assertions")
name = other.index(b"Ink")
options = dict(members="declared", loops="structured", integers="java32")
linked = dict(options, providers=[dict(file="Ink.java", start=name, end=name + 3)])
a, b = view.decide_many([Request(*where, options), Request(*where, linked)])
assert a.reason.value == "unsupported" and b.reason.value == "solved"
answer = b.answer["facts"]["finite_assertions"]
assert answer["enabled"]["failureRows"] == [0]
assert any(i["file"] == "Ink.java" for i in answer["evidence"])
```

传入 `blue=false` 时条件失败。跨类调用的实参仍在消费方的作用域中求值，只有函数体切换到提供方。私有字段可以支撑本类的公开方法，不能被消费方直接读取。不同文件里同名、同字节位置的声明保持独立。

## 边界

- `providers` 需要 `members=declared` 与 `integers=java32`。提供 1 至 4 个不同的其他 Java 文件。`start`、`end` 是顶层类名的 UTF-8 半开字节区间，文件名需与类名一致。重复或找不到所给区间的请求会报告输入无效。
- 只在单个顶层类、同包或明确单类型导入下工作。检查名称遮蔽、字段顺序、可见性、参数与返回类型、重复名称和循环依赖。拒绝静态导入、通配导入、继承分派、可变字段、重载、复杂方法体和跨类初始化链。具备完整类型信息、正常完成类初始化以及 `java.lang.String` 语义均为显式假设。
- 读取静态 `final` 的 `boolean`、`int` 或有限 `String`。静态助手限一条返回语句，参数与结果为 `int` 或 `boolean`。在被调用方可以使用更早的常量和无环的同类助手。未能核实时保留未决和原因。
- 声明校验在所有分支进行。对于初始化表达式中间接用到的字段，只有在读取外层常量时才合并相关证据。短路未到达的读取不再把其初始化依赖列为已访问。这一证据修正也适用于同类常量。
- 每个文件至多 65,536 字节、4,096 个语法节点，提供方至多 64 个成员。方法级工作预算为 32,768，包含声明校验和各输入路径，耗尽时不交付部分结论。

## 对照

按[预登记](chalk_plan.md)从同一份快照正序、逆序和单独求解。[独立题目](chalk_cases.md)的生成器在引擎与评分封存后接入。复用[原定位规则](assertions/java.yml)。104 个登记断言全部命中，96 个普通题和 8 个保护题分别统计。原版与新版未附加绑定时的全部回答逐字相同。

| 选项 | 普通题精确 | 未决 | 送审 | TP | FP | TN | FN | 保护题拒答 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 旧选项 | 0 | 96 | 96 | 61 | 35 | 0 | 0 | 8/8 |
| 显式类绑定 | 96 | 0 | 61 | 61 | 0 | 35 | 0 | 8/8 |

开启和关闭断言时各核对 360 行输入的首次结果、访问次数和任意一次失败，全部一致。282 条跨文件证据核对到对应文件的声明。未决保留，保护题只统计定位与拒答。这一组由有限教学语法生成，有意覆盖跨文件读取场景。原[公开教学组](brush.md)没有追加源文件，评分保持不变。本次没有新增公开计分或目录项。

## 成本

每个数为一轮中 104 次查询合计的毫秒数。24 对交替测量，首查包含构造 Inspector，复查复用该实例，比值为成对比的中位数。

| 设备 | 首查中位数 | 首查 P95 | 首查比 | 复查中位数 | 复查 P95 | 复查比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 32.851 → 85.144 | 38.153 → 90.283 | 2.553 | 2.451 → 4.147 | 2.841 → 4.837 | 1.690 |
| Linux B | 57.902 → 153.305 | 63.894 → 161.409 | 2.636 | 4.478 → 6.874 | 5.014 → 7.353 | 1.515 |
| Windows | 85.082 → 191.388 | 93.789 → 205.557 | 2.282 | 6.059 → 9.370 | 6.757 → 10.069 | 1.540 |

旧模式在普通题上会快速拒答。新模式要核对额外语法树并枚举全部布尔输入，只在已知声明且原结果不足时启用。另测 Linux A 上的 `state` PR 检视，一个 Python 文件 100 个函数只改 1 个。192 对同答，中位数为 19.571 → 19.453 ms，P95 为 26.422 → 26.347 ms。不据此推算全仓扫描。

[答卷、摘要与计时原件](results/chalk/)可在 Linux 或 Windows 上用 `python -B -m unittest tests.test_chalk_release` 离线复核。提供相同版本的 ast-grep 时，调用 `evaluation.quality.chalk_study.observations(binary=...)` 可再检验一次定位与完整求解。
