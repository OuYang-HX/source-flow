# 0.87 · 哪些分支会改变文本形状

[固定样例](sigil_cases.md) · [单实参定位](results/sigil/calls.yml) · [计分](sigil_study.py) · [首测](results/sigil_first/checks.json) · [改进后](results/sigil/checks.json)

在 `draw(x)` 处选择实参 `x`，对 `text_shape` 指定一个符号、区域和最低次数。下面的绘图函数在两个分支中都产生不同的文字。只有 `day` 为真且 `skip` 为假时，开头的符号才连续出现两次。

```python
def paint(day, skip):
    if skip:
        return "blank"
    x = "sun~"
    if day:
        x = "~~moon"
    draw(x)
```

在原有 `review` 命令中给出 `--capture X --facts text_shape --contract '{"region":"leading","symbol":"~","minimum":2}' --format context --queue text-shape`。在 Python 中使用同一个字典作为 `Request` 契约。对普通表达式可直接给出 UTF-8 字节区间。每个形参占一个二进制位，第一个形参是最低位。上例的 `matching` 为 `[1]`，`other` 为 `[0]`，`excluded` 为 `[2,3]`。

| 选项 | 语义 |
|---|---|
| `symbol` | 一个 Unicode 标量，大小写敏感，无规范化 |
| `minimum` | 闭区间 1 到 1024 |
| `region` | `any` 为全文，`leading` 和 `trailing` 分别数开头或结尾的连续出现次数。`interior` 去掉两端的所有连续出现后再计总数 |

使用 `composed-text` 的有界布尔求值及相同的记录、局部变量、同文件直接返回辅助函数和早退模型。支持 Java、JavaScript、TypeScript、TSX、ArkTS、Python 和 Go。最多八个布尔参数，逐行保留相同输入下的相关性。只在内存中对每个不同结果做一次计数。响应保留查询的符号、位置和行号，不返回原文值。`changesMatch` 只比较翻转单个形参后两侧都到达选区的行。它和 `changesValue`、`changesReach` 是三个不同问题。

本契约在 Go 中允许从片段外提供接收单个字符串的末尾目的函数，前提是包中没有该名称的声明、冲突或导入。预声明名称、参数类型不符、依赖未知返回值等仍未决。原有 `composed-text` 的声明要求不变。所有语言都假设被分析表达式正常求值。

两种新队列 `text-shape` 和 [`handle-state`](handle.md) 只在所问关系有完整否定证据时暂缓送审。成对报告要求两版都满足。遇到无法到达、未知、缺少证据或版本不一致均保留。完整报告的复核标记不变。

## 教学结果

上游布尔选择决定画笔标签。假设下游把相应位置的指定符号当作特殊标记，考察单个和多个[开头](https://cwe.mitre.org/data/definitions/160.html)（[多次](https://cwe.mitre.org/data/definitions/161.html)）、[结尾](https://cwe.mitre.org/data/definitions/162.html)（[多次](https://cwe.mitre.org/data/definitions/163.html)）或[中间](https://cwe.mitre.org/data/definitions/164.html)（[多次](https://cwe.mitre.org/data/definitions/165.html)）元素能否到达下游。没有推断输入是否真实外部可控或接收端的转义和解释规则。不能从符号出现推断实际缺陷。

| 处理 | 普通题精确 | 普通未决 | 送审 TP / FP / FN / TN | 保护题保留 | 总送审 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 仅定位 | — | — | 168 / 168 / 0 / 0 | 168 | 504 |
| 首测 | 288 | 48 | 168 / 24 / 0 / 144 | 168 | 360 |
| 补足 Go 目的调用边界 | 336 | 0 | 168 / 0 / 0 / 168 | 168 | 336 |

两轮的 630 个 ast-grep 调用和实参坐标相同。504 个标注位置均被定位，其余 126 个不计分。普通题核对每一行是否满足，保护题要求未知且保留。校准和留出各 252 题，最终各 168 道普通题精确、84 道保护题保持未知。前后共用题目和评分，初测已查看汇总，诊断只读校准集，复测属于同一固定面板的回归。七种语法共用配方，不估计真实项目的总体误差。

这次合并了定位、完整 `review` 和两种简报输出。Linux 一轮 504 个独立快照，定位 112 ms，检视 409 ms，普通简报 17 ms，带队列简报 43 ms。首测检视 366 ms，完成更多求解后这次用时增加 43 ms。单次计时只供量级参考。总简报 319,213 字节，分流后 297,752 字节，若仅发送非空简报则为 243,824 字节。回放只需 `python -m evaluation.quality.sigil_study`，不再调用扫描器。
