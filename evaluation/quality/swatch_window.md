# 一次调用中的多个整数实参

在命中 `emit(start,count,extent)` 时，三个数都能单独落在合法区间，合在一起却可能画出边界。使用 `integer_contract` 选择完整的独立调用。下列契约为起点和长度各选 0 到 4 的闭区间，要求它们非负且和不大于画布总宽。

```json
{
  "domains": [[0,4],[0,4]],
  "constraints": [
    {"arguments":[1,0,0],"operator":">=","constant":0},
    {"arguments":[0,1,0],"operator":">=","constant":0},
    {"arguments":[1,1,-1],"operator":"<=","constant":0}
  ]
}
```

```java
class Panel {
    static void draw(int x, int y) {
        emit(x, y, 4);
    }
}
```

共有 25 种输入组合。10 种超出画布，第一种为 `[1,4]`，传入 `[1,4,4]`，违反下标 2 的约束。加上 `if (x+y > 4) return;` 后仅 15 种到达，均符合约定。

每行将 `arguments` 的系数依次乘以本次实参，另可将 `parameters` 的系数乘以最初入口参数，两部分合计后与 `constant` 比较。运算符可选 `<`、`<=`、`==`、`!=`、`>=`、`>`。例如 `{"arguments":[1,0],"parameters":[-1,0],"operator":"==","constant":0}` 要求第一个实参等于第一个入口值。数值相等本身不能证明引用身份或变量来源。

## 输出与 PR

* `total`、`reached`、`notReached` 统计可能的、到达的和未到达的输入组合。不同路径分开计算。`violations` 统计至少违反一条约束的到达组合，同次失败多项只计一次。`failedByConstraint` 保留每项失败次数。
* `firstViolation` 给出原始 `inputs`、实际 `arguments`、失败约束的零基下标和可选的 `route`。`pieces` 以闭区间压缩连续相同的实参组合。行号从零开始按输入次序枚举，最后一个形参变化最快。
* `integer-contract` 保留有违反或无法确认的命中。`tuple-change` 对齐同一个输入组合，直接比较两版到达与实参序列。即使约束都满足，实参值变化也会被后者保留。
* 支持[快照调用方](../../docs/integer-callers.zh.md)和[整数辅助函数](../../docs/integer-helpers.zh.md)。如启用调用方，`domains` 声明每个根入口的输入，各入口形参数须匹配。每次调用实参保持在一起。

支持十种过程式语法的有界子集，入口一至四个整数，笛卡尔积最多 256 项，每次调用一至八个位置实参，最多八条约束。源码运算采用[有限整数域](range_finite.md)，约束自身使用数学整数。无到达、无法解释的调用、缺少声明、参数个数不符合契约、溢出或预算用完时不作通过判定。没有构建或调用目标程序。

## 冻结练习

[计划](swatch_window_plan.md) · [计分](results/swatch_window/checks.json) · [分语法证据](results/swatch_window/layer.json) · [求解与回放](../../tests/test_integer_contract.py) · [跨文件调用](../../tests/test_integer_contract_routes.py)

仅覆盖 [CWE-628](https://cwe.mitre.org/data/definitions/628.html) 中可以明确声明的整数实参关系。20 张教学卡渲染为十种语法，校准与留出各 40 个违反、40 个通过和 20 个未知保护。160 个常规项与独立枚举吻合，40 个未知项均保留。另有 40 处未标注调用，全部保留。总队列 240 → 160，Linux 和 Windows 评分摘要一致。不能据此估算真实 PR 的误报率。
