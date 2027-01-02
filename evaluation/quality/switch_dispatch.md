# 哪些输入会落空或贯穿多个分支

选择整个 `switch`，提交 `switch_dispatch`。这里使用入口参数的闭区间，先算出能走到选择器的输入，再按每个输入执行有界整数模型。这个判断可以补充 `switch_routes` 的结构路径。

```javascript
function draw(x) {
    if (x < 0) return;
    switch (x % 3) {
        case 0:
            if (x === 0) break;
            x += 1;
        case 1:
            return;
    }
}
```

```json
{"property":"crosses","domains":[[-1,4]]}
```

共 6 个输入，5 个到达。输入 0 在第一段退出，只有 3 可以贯穿。输入 2 没有匹配项。`comparison` 表示所问的现象在到达的输入中是否存在。

- `crosses` 统计访问至少两个非空分支体的输入数。一次贯穿多段仍计一次，连续空标签本身不算。`firstCrossing` 给出输入、选择器值、直接命中编号和实际访问的非空分支体编号。编号从零开始，对应源码顺序。
- `unhandled` 统计没有匹配标签且没有 `default` 的输入数。`firstUnhandled` 是第一组这样的输入。即使没有 `default`，给定域也可能完全覆盖。
- `entries` 记录按值直接分派到每个标签的次数，`visits` 记录每个非空分支体的实际到达次数。匹配普通标签优先于任意位置的默认标签。Go 只在显式 `fallthrough` 时继续，Java 箭头分支独立结束。
- 支持 Java、JS、TS、TSX、ArkTS、Go、C 和 C++ 的普通整型选择器、整数字面量标签、整数局部量、条件、更新、`break` 和返回。按有符号 32 位整数检查中间结果。最多 4 个输入、256 组取值、64 组标签。运算溢出、调用、分支内声明、外部跳转、证据不足或没有输入到达时保留未知。
- `switch-dispatch` 队列需重放参数、位置、路径与计数，在所需版本都证实 `absent` 时才推迟复核。程序员是否有意贯穿、契约是否涵盖真实输入需要另行判断。

## 冻结的绘图练习

[计划](switch_dispatch_plan.md)和[记录](results/switch_dispatch/checks.json)覆盖 CWE-478 的有限输入落空问题和 CWE-484 的非空分支贯穿问题。后者不含 Go，显式贯穿另有功能测试。

| 问题 | 语法数 | 正例 | 负例 | 未知 | 最后复核 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 落空 | 8 | 64 | 64 | 32 | 96 |
| 贯穿 | 7 | 56 | 56 | 28 | 84 |

Linux 与 Windows 评分一致。ast-grep 找到 300 个候选，240 个确定样例与标签一致，60 个未知全部保留，合计复核 180 个。两个拆分的样例数相同。这些数值只描述表内练习。

## 实参在分支里怎样改变

`guarded_range`、`integer_contract` 和 `condition_state` 共用这部分求解能力。可以选分支内部或后面的调用，追过本地赋值、默认分支、贯穿、分支退出和返回。普通仿射表达式按各个标签的整数原像切分入口区间，支持负斜率，也适用于有符号 32 位完整输入范围。需要逐个输入求值时沿用 `"arithmetic":"finite"` 的限制。这里只接受普通标量和结构化转移，分支中声明同名量、动态标签、跨层跳转或未知副作用会留队。

运行 `python -m examples.switch_palette`。这个[示例](../../examples/switch_palette.py)只在 `Board.java` 删除一个 `break`。ast-grep 仍在原来的 `Palette.java` 选中 `Ink.shift(x)`，两版都恰好有 5 个入口值到达。输入 2 在新版多执行了一次加法，传给 `Ink.java` 的数从 4 变为 6，最终选中实参从 5 变为 9。`range-change` 可以指出这个输入。改动前后的观察点文本完全相同。
