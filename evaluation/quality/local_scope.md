# 一个变量的访问集中在哪个块里

在 PR 中选择整条局部声明，查询 `local_scope`。也可以给出同一绑定的标识符并设置 `"selection":"binding"`。例如下面的 `shade` 在两个内层分支都有访问，它们最近的公共块是外层 `if` 的分支。

```javascript
function paint(day, thick) {
    let shade = 1;
    if (day) {
        if (thick) { shade = 2; }
        draw(shade);
    }
}
```

```json
{"property":"narrower","selection":"declaration"}
```

- `scopeStatus` 为 `narrower` 时，`region` 给出一个更小的块，`depth` 为它相对原作用域的深度。`current` 表示这些访问需要当前块。`reads`、`writes` 不计初始化，读改写同时计入两项。`first` 和 `last` 按源码位置排序。
- 先解析名字绑定，再收集读写和块祖先。同名局部量分开处理，判断条件和结构上不可达的代码也参与。遇到循环的重复入口或同名声明时，求解器只考虑这些边界以外的块。无法证明时保留 `unknown`。
- `narrower` 适用于 Java、JavaScript、TypeScript、TSX、ArkTS、Go、Rust、C、C++ 中普通整型或布尔字面量初始化的单变量声明。`confined` 只看结构包含关系，允许其他初始化表达式，也支持 Python。Python 的缩进块不引入普通局部变量作用域。
- 一次最多 128 个访问、128 个相关块。缺少读取、绑定含糊、捕获或超出模型时留队。`local-scope` 队列仅在所需版本都可以重放且结果为 `absent` 时推迟复核。这项观察没有证明移动声明后行为等价。

## 冻结的绘图练习

[计划](local_scope_plan.md)和[原始结果](results/local_scope/checks.json)记录了 CWE-1126 的这一种结构问题。九种语法的两个拆分各有 36 个可缩小、36 个需要当前块、18 个未知。Linux 和 Windows 的评分一致，144 个有确定标签的判断都符合预期，36 个未知全部保留。ast-grep 命中 198 个声明，额外 18 个未标注命中也保留，最后复核 126 个。数字仅描述这组构造样例。
