# 条件是否正确检查了返回值

某绘图接口返回负数时应当加标记。已有规则可以捕获完整的 `if`，但 `x < 0` 和 `tone(x) < 0` 的含义可能不同。用 `condition_state` 声明返回值约定。

```json
{"property":"differs","basis":"return","helpers":"locals","operator":"<","threshold":0,"minParameter":-5,"maxParameter":5}
```

```java
class Panel {
    static int tone(int x) { return 1 - x; }
    static void draw(int x) {
        int shade = tone(x);
        if (x < 0) { emit(x); }
    }
}
```

在 −5 至 5 的 11 个输入中，有 9 个分支结果与规定不符。首例 `x = -5` 时返回 6，实际进入分支，预期跳过。改成 `if (shade < 0)` 即可消除这项差异。省略 `basis` 时仍按原入口参数计算期望，适合另一类问题。

* 可选择直接把辅助函数结果赋给局部变量后紧接的 `if`，也可直接检查 `if (tone(x) < 0)`。内联时须只有一次明确、必经的辅助调用。短路右侧可能不执行的调用、多重候选或调用结果先做其他运算再赋值，均保留复核。
* `helpers` 可选 `locals` 或 [snapshot](../../docs/integer-helpers.zh.md)，也可[倒查直接调用方](../../docs/integer-callers.zh.md)。按每条路径和每个到达条件的输入核对返回值及谓词。分段仿射求解可处理较宽的整数区间，`arithmetic` 设为 `finite` 时沿用有限整数运算限制。
* `returnSite` 定位所用调用，`returnContext` 区分局部赋值和内联。`firstMismatch` 给出一组可复查的输入、返回值和实际与期望真值。`checkPieces` 保留两种真值的联合分段。
* `condition-state` 保留有差异或未知的项。`condition-change` 按相同输入比较两版是否到达、实际分支和期望分支，能识别只修改辅助函数导致的预期变化。不推断调用者未声明的返回值约定、分支处理是否充分或任何运行期后果。

## 限定的 CWE-253 课堂实验

[预先约定](paint_status_plan.md) · [独立标签](paint_status_cards.py) · [还原脚本](paint_status_study.py) · [统计](results/paint_status/layer.json)

Java、Python、Go、Rust、C、C++、JavaScript、TypeScript、TSX 和 ArkTS 各 20 个完整条件。校准和留出各 100 个观测。每组 40 个不符合约定、40 个符合、20 个无法解析。两组各自正确判定全部 80 个确定观测，未见错放或漏保留，未知项全部留在队列。ast-grep 共定位 200 项，专项队列保留 120 项。Linux 与 Windows 的评分摘要相同。

这是十份语法实现共用 20 张手标题卡的实验，Java 原有证据保留。没有独立真实项目标注，不能把队列减少 40% 当作其他代码的预期效果。
