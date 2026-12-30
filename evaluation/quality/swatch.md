# 只核对其他 Java 类中需要的常量

0.54 增加了 `finite_assertions` 的显式选项 `projection="constants"`。一个类即使包含可变字段、构造器或方法，也有可能给另一个类提供编译期常量。只有满足约束的声明和它们依赖的表达式可以参与求值。下面的 `other` 不会进入答案。

```python
from jstring import Inspector, Request

paper = b"package paint; class Paper { void draw() { assert Colors.N == 4; } }"
colors = b"""package paint; public final class Colors {
    private static final int BASE = 2;
    public static final int N = BASE + 2;
    public static int other = 8;
}"""
view = Inspector({"Paper.java": paper, "Colors.java": colors})
start = paper.index(b"assert ")
site = ("Paper.java", start, paper.index(b";", start) + 1, "finite_assertions")
pos = colors.index(b"Colors")
opts = dict(members="declared", loops="structured", integers="java32",
            projection="constants", parents=[],
            providers=[dict(file="Colors.java", start=pos, end=pos + 6)])
decision = view.decide(Request(*site, opts))
assert decision.reason.value == "solved"
assert decision.answer["facts"]["finite_assertions"]["enabled"]["failureRows"] == []
```

## 声明和证据

- 提供同一份不可变快照里的 1 至 4 个提供类和 0 至 4 个消费方祖先。`providers` 与 `parents` 的坐标都指向顶层类名令牌，按 UTF-8 字节计，右端不含。祖先从直接父类起沿 `extends` 顺排。无需父类时传空数组。旧的[整类检查](chalk.md)与不传声明的查询不变。
- 调用者需确保类绑定完整且源码类型有效。核对文件名、包、单类型导入、按需导入、继承链与可能遮蔽的成员。拒绝重名或缺失的祖先、静态导入、未确定的作用域。单份类源码上限 64 KiB、4,096 个语法节点。声明、求值、输入组合另有预算。
- 对外读取的是 `public static final int` 或 `boolean` 字段。仅接受可在已有类型模型中求值的常量表达式。提供类内部的私有常量可以参与初始化。可写字段、方法调用、对象创建和未解析的初始化依赖不能拿来证明字段值。返回 `boundClasses` 表明哪些声明参与了绑定，`evidence` 记录实际用到的证据。没有自行查找依赖、运行初始化逻辑或编译目标。
- [声明与区间测试](../../tests/test_java_projected_constants.py)包含跨类遮蔽、可见性、不完整绑定、可写值与缓存隔离。[预登记](swatch_plan.md)给出语言规范、取样和计分口径。[重算](swatch_study.py)会核对原始新旧答复、可重演的评分和每轮计时。

## 固定公开组

[原始教学归档](branches.md)的 34 个消费方文件有 98 个断言位置，94 个带标签方法，另有 72 个不计分的方法。沿用原来的同一份 [ast-grep 规则](assertions/java.yml)。方法有任一保留位置就送审，未决也保留。两种漏定位处理在这组上完全相同。这里是已反复使用的回归材料，不具备新盲测的独立性。

| 第一步或后续选项 | 送审方法 | TP | FP | TN | FN | 精确率 | 误报率 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 语法定位 | 94 | 34 | 60 | 0 | 0 | 36.17% | 100% |
| 既有有限断言 | 80 | 34 | 46 | 14 | 0 | 42.50% | 76.67% |
| 显式常量投影 | 76 | 34 | 42 | 18 | 0 | 44.74% | 70.00% |

相对原定位少送 18 个方法，减少 19.15%，相对上一档少送 4 个，减少 5%。校准与原留出部分别少送 2 个，34 个正例都保留。98 个位置中的 24 个有配套的类声明。新增 4 个可排除位置和 4 个确定保留位置，既有 28 个判定未变。仍有 62 个位置未决，涉及 58 个方法。原因是受限的控制流和类成员作用域各 18 个、缺少局部声明 14 个、不能确认的公开字段 12 个。这里只评价该档条件下的方法筛选，不改变此前发布的累计矩阵。

## 新登记的独立课堂组

[72 道普通题和 12 道保护题](swatch_cases.md)在冻结求解、定位和计分之后打开。前一档 72 道全部未决，开启后逐题答对 72 道。在开启和关闭断言的情况下分别核对 225 行输入，完整一致。核实 171 条跨类字段证据。68 个正例保留，4 个负例全部排除，12 道保护题均未决。负例很少，不能把这组精度外推到公开组。

## 额外开销

两轮使用相同的已读源码。每台各 24 对，两组共 182 个独立查询。首查包括创建 Inspector，复查用同一实例。下表的时间为批次中位数，比值为逐对新旧比的中位数。扫描和解压另计。

| 设备 | 首查原 → 新，ms | 复查原 → 新，ms | 仅公开组首查比 | 完整归档读入原 → 新，ms |
|---|---:|---:|---:|---:|
| Linux A | 65.51 → 116.20 | 4.39 → 6.50 | 1.382 | 233.53 → 584.67 |
| Linux B | 114.62 → 200.40 | 7.74 → 10.83 | 1.361 | 345.70 → 906.41 |
| Windows | 114.11 → 192.99 | 6.96 → 10.27 | 1.359 | 302.87 → 767.49 |

仅看 24 个有配套声明的公开位置，首查成本为原来的 1.81 至 1.91 倍。另 74 个位置为 1.01 倍左右。单独的 12 对归档读入对照包含校验、枚举与解析候选头部，每次多花约 350 至 562 ms。PR 检视可以直接给出已知的声明，优先重用快照，先查未决位置。`state` PR 仍为原来的一份 Python 文件 100 个函数改 1 个，Linux A 上 192 对，耗时中位数 19.27 → 19.38 ms，P95 为 24.08 → 23.40 ms。

[逐项评分](results/swatch/observations.json) · [计时](results/swatch/timings.json) · [公开归档读取](results/swatch/reads.json) · [`state` PR](results/swatch/incremental.json) · [三端校验](results/swatch/verification55.json)

在仓库根目录执行 `python -B -m unittest discover -s tests -p test_swatch_release.py` 即可离线复核已经保存的证据。实际重新定位公开组还需要登记的原归档和 ast-grep。
