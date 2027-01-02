# 一个具体读取或调用何时会被求值

`evaluation_gate` 选择条件或返回表达式里的一个布尔参数读取或完整调用。比如以下绘图判断需要先确认 `ready` 再调用 `probe(ink)`。

```python
def paint(ready, ink):
    return ready and probe(ink)
```

捕获 `probe(ink)`，契约为 `{"inputs":"parameters","expected":["input",0]}`。从零开始，`input` 按形参声明顺序索引。`expected` 还可组合 `constant`、`not`、`and`、`or`、`eq` 和 `ne`。带一个具名接收者时再加 `"receiver":"qualified"`。

| 实际表达式 | 四组输入中到达次数 | 多执行 | 少执行 |
| --- | ---: | ---: | ---: |
| `ready and probe(ink)` | 2 | 0 | 0 |
| `probe(ink) and ready` | 4 | 2 | 0 |
| `ready or probe(ink)` | 2 | 2 | 2 |

`gates` 列出到达该位置需要满足的条件。`firstExtra` 和 `firstMissed` 分别给出首个多执行或少执行的布尔输入向量。`evaluation-gate` 保留任意差异、未知和证据不完整的项。不会执行调用，也不推断其返回值。

适用于十种过程语法的普通布尔形参，最多 16 个。默认选择函数开头的 `if` 条件或返回式，可穿过分组、否定、短路运算及支持的三元条件。直接调用需假设接收者和方法可用，实参为可正常完成的纯布尔表达式。控制本次求值的上游表达式包含未建模调用时会返回未知。SQL 求值次序没有套用这套规则。

## 追踪调用前面的控制流

添加 `"scope":"function"`，还可以选中独立的调用语句、局部赋值右值中的读取或后续的返回式。先追到影响该语句的控制分支，再计算语句内的短路条件。`arrived` 是抵达语句的输入组合数，`reached` 是实际抵达选定操作数的组合数。

[示例规则](../../examples/gate_review.yml)与[查询计划](../../examples/gate_review.json)选择完整的 `Canvas.probe(ink)` 调用。安装 ast-grep 后可在仓库运行 `uv run --no-sync python -m examples.gate_review`。示例把 `boolean active = ready;` 改成 `boolean active = ready || ink;`。后面的提前返回和观察点完全没改，但现在 `ready` 为假、`ink` 为真时也会调用探测。报告中到达数从 2 变为 3，`firstExtra` 为 `[false,true]`。

这项扩展允许直接布尔赋值、条件合流与提前退出。一个分支对局部变量的写入只会更新走过该分支的输入组合。只有读到该变量的组合都已赋值才会给出结论。前置控制流需要无环，形参与局部绑定合计不超过 16 个。绑定不明确、前置不透明调用和可能反复到达的循环会保留为未知。以下实验只统计表达式内的短路判定。

## 限定的 CWE-768 课堂实验

[原始约定](marker_gate_plan.md) · [题卡](marker_gate_cards.py) · [执行脚本](marker_gate_study.py) · [分类统计](results/marker_gate/layer.json)

十种语法共享 20 张题卡。校准和留出各 100 个位置，每组 40 个有差异、40 个符合约定、20 个预期未知。两个平台均正确判定 160 个确定位置并保留 40 个未知。宽泛的标识符规则共命中 1,510 项，还包括 1,310 个未标注的额外命中，全部保留。全体候选中队列为 1,430 项。在已有规则上应用时，请直接选择需要观察的读取或调用。
