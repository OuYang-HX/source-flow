# 哪些路径没有响应异常

选择完整的 `catch` 或 `except` 子句，使用 `handler_response`。这里假定控制已经进入所选处理器，输入是这一时刻的布尔参数。该契约不预测什么异常会到达这里，也不判断清理代码或调用方能否补救。

```javascript
function paint(day, wide) {
    try { draw(); }
    catch (ex) {
        if (day && !wide) note(ex);
        if (!day) return;
    }
}
```

```json
{"property":"silent","action":"note"}
```

四组输入中，`[true,true]` 是唯一既未调用 `note` 又正常走到末尾的输入。两条 `if` 使用同一次进入时的参数值。`handler-response` 队列只会在所需版本都能重放并排除所问现象时推迟复核。

- `empty` 只检查结构，忽略注释、空语句、Python 的 `pass` 和 `...`。带条件的空分支仍然是一条语句。
- `silent` 统计未执行指定动作且正常走到结尾的输入数。`firstSilent` 给出第一组输入，参数按声明排序，最后一个变化最快。
- `unreported` 也计入未执行动作就显式返回或重新抛出的输入。上例中是 3 组。`reported` 统计至少执行过一次动作的输入数，`actionSites` 给出每个调用的到达次数以及是否直接传递了捕获的异常变量。
- 支持 Java 静态方法、JS、TS、TSX、ArkTS、Python 以及 C++ 普通函数中的直接处理器。布尔测试可使用参数、常量、逻辑组合和相等比较。动作是约定能正常返回的直接调用，可无参或传入所捕获的对象。模型还识别无值返回及普通重抛。其他调用、循环、可变状态、动态绑定和超出限制的结构保留未知。最多 12 个布尔参数、128 条语句。

## 冻结的绘图练习

[计划](handler_response_plan.md)和[结果](results/handler_response/checks.json)分别检验 CWE-1069 的空处理体和 CWE-390 的无响应路径。每项覆盖七种语法、两个拆分，共 56 个正例、56 个负例和 28 个未知。Linux 与 Windows 评分一致。ast-grep 共命中 280 个子句，224 个有确定标签的判断都符合预期，56 个未知全部保留，最后复核 168 个。数据仅适用于上述处理动作契约。
