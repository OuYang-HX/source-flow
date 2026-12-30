# 直接返回形参时保留对象身份

在两条分支中交换一对局部引用。两个名字分别都可能指向任一对象，但在每条分支里它们都指向不同对象。此时如果一个辅助函数直接返回第二个形参，那么它的返回值在每条分支上都与第二个实参同一，也都与第一个实参不同。

0.53 的 `identities` 查询允许用 `{"returns":"parameters"}` 明确要求跟踪这一步。下面用两份列表演示。

```python
from jstring import Inspector, Request

src = b"""def second(left, right):
    return right

def draw(reverse):
    dot = []
    line = []
    if reverse:
        a = dot
        b = line
    else:
        a = line
        b = dot
    z = second(a, b)
    return z
"""
pos = src.rindex(b"return z") + len(b"return ")
view = Inspector({"drawing.py": src})
where = ("drawing.py", pos, pos + 1, "identities")
plain, linked = view.decide_many([Request(*where), Request(*where, {"returns": "parameters"})])

def pairs(decision):
    result = decision.answer["facts"]["identities"]
    names = {v["id"]: v["name"] for v in result["variables"]}
    return {(names[p["left"]], names[p["right"]]): p["relation"] for p in result["pairs"]}

assert pairs(plain)["b", "z"] == "unknown"
assert pairs(linked)["b", "z"] == "must"
assert pairs(linked)["a", "z"] == "distinct"
assert pairs(linked)["dot", "z"] == "may"
```

## 可以核实什么

- 支持 Java 的简单静态方法、Python 的模块函数和 JavaScript、TypeScript、TSX、ArkTS 的普通函数。沿用已有的直接调用绑定。单测也覆盖明确提供两个源文件的 Java、JavaScript 和 Python。选择区间采用 UTF-8 字节偏移，左闭右开。源码只用于解析。
- 要求能够确定调用绑定、位置实参均为简单局部名称、函数体只有一条直接返回形参的语句。程序必须满足声明的绑定假设，查询只考虑正常返回。重绑定、动态分派、带计算的实参、通用堆写入等没有自动推理。对未知调用保留 `unknown` 和 `boundaries`。即使查询完成也应检查关心的那一对引用的关系。
- 求解器只记住所选的形参编号，在每个前驱状态上取该实参当时的值。`returnLinks` 给出调用处、被调用函数、从零开始的形参序号、对应形参和实参的文件与字节区间。每次查询至多 64 个不同的调用、调用及目标合计 16,384 个语法节点、32 种局部身份组合。超过限制时不据部分结果下结论。不开启时不进入新增的目标检查。

## 独立练习的对照

[预登记](picks_plan.md)约定冻结引擎和计分后才接入[独立生成器](picks_cases.md)。沿用原返回表达式的六条位置规则，480 处命中中有 240 个登记点。每种语法各 36 道普通题，真值 `must`、`may`、`distinct` 各 12 道。另有 4 道保护题。核对已提供快照中原查询的答复保持一致。跨语法复用了结构，不能将样本理解为独立项目。

以“两个引用可能共享”为送审条件。`must` 和 `may` 都是正例，`distinct` 是反例，未知保留。保护题单列。

| 选择 | 精确 | 未决 | TP | FP | TN | FN | 送审 | 保护题拒答 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 普通查询 | 0 | 216 | 144 | 72 | 0 | 0 | 216 | 24/24 |
| 跟踪返回形参 | 216 | 0 | 144 | 0 | 72 | 0 | 144 | 24/24 |

减少的 72 个位置是这类练习中原先无法区分的两份独立对象。实际 PR 中是否要过滤由上层约定决定。公开教学组与目录计分沿用原值。

## 成本

每轮测量 240 次决策，24 对按顺序轮换。首查包含创建 Inspector，复查对同一实例再提问。单位为毫秒，配对比是每对耗时比的中位数。未计入语法定位、输入收集及输出序列化。

| 设备 | 首查中位数 | 首查 P95 | 配对比 | 复查中位数 | 复查 P95 | 配对比 |
|---|---:|---:|---:|---:|---:|---:|
| Linux A | 108.206 → 150.565 | 120.293 → 182.380 | 1.390 | 7.942 → 11.099 | 9.095 → 14.086 | 1.397 |
| Linux B | 182.476 → 249.379 | 209.813 → 268.607 | 1.369 | 14.870 → 20.825 | 16.350 → 22.606 | 1.404 |
| Windows | 253.647 → 326.973 | 267.228 → 357.840 | 1.349 | 19.368 → 24.000 | 24.395 → 29.042 | 1.274 |

`state` PR 比较在 Linux A 上只改 100 个函数中的一个。192 对输出一致，中位数 19.497 → 19.449 ms，P95 为 23.926 → 24.165 ms。这次 P95 略升，不能据此断言默认路径更快。按需在普通身份查询未决时追问即可。

在 Linux 或 Windows 上用 `python -B -m unittest tests.test_picks_release` 核查[逐题记录和计时原件](results/picks/)。设置原有解析器和 ast-grep 后可用 `evaluation.quality.picks_study.observations(binary=...)` 重取位置并复算。
