# 指定输入能改变结果吗

选择一个表达式，给出要允许变化的输入位置，其他输入在两次求值中保持相同。`input_influence` 在有限域内找一对能改变结果的赋值，同时单列到达选区与否的变化。最适合已经知道哪些形参对应所关心的上游输入的场景。输入的信任边界要由调用方提供。

```python
from jstring import Inspector, Request

code = """def card(a, b):
    label = "ground"
    if a:
        label = "flower"
        if not b: return "end"
    else:
        if b: return "end"
    draw(label)
"""
pos = code.encode().rindex(b"label")
queries = [Request("art.py", pos, pos + 5, "input_influence",
                   {"model": "text", "mask": m}) for m in (1, 2, 3)]
results = Inspector({"art.py": code}).decide_many(queries)
```

`mask` 每一位选择一个输入，最低位选第一个。上例单独允许 `a` 或 `b` 改变时都只能令调用从到达变成不到达，结果为 `reach-only`。两位都选时第 0 和第 3 行都能到达，且结果不同，返回 `changes`。单独检查每个参数后取并集会漏掉这个关系。

辅助函数先计算局部变量再返回时，在文本类选项中加 [`"helpers":"locals"`](../evaluation/quality/paint_helper.md)。同一参数传入两次、在中间函数被忽略或重新排序时，按各自调用的实参重新计算。

需要判断同一输入在两个版本之间有无变化时，参见[跨版观察](review-queue.zh.md#对齐输入后pr-是否改变观察结果)。

## 模型和条件

| model | 选区和输入 | 比较对象 |
|---|---|---|
| `text` | 布尔形参控制的局部文本，按语法支持选择、简单字段、拼接或同文件直接返回 | 整个值 |
| `length` | 同上 | Unicode 码点数 |
| `symbol` | 同上，再指定 `region`、`symbol`、`minimum` | [指定区域的计数是否达到阈值](../evaluation/quality/sigil.md) |
| [`structure`](../evaluation/quality/ribbons.md) | 同上，另给 `check` 和对应格式条件 | 完整格式，包括确定字符自动机 |
| [`returns`](../evaluation/quality/return_trial.md) | 十种过程语法的整个函数或一个返回出口，至多八个布尔输入 | 正常返回值和到达性 |
| `boolean` | 十种过程语法下，普通函数的纯布尔表达式 | 表达式在入口参数下的真值 |
| `sql-boolean` | 简单 SQL 表达式，按列首次读取顺序。另给 `nulls` 为 `possible` 或 `absent` | 真、假或 SQL 空值。比较投影值时三者不同 |
| [`sql-text`、`sql-length`、`sql-structure`](../evaluation/quality/case_ribbons.md) | 单表投影的整个 `CASE … END`，列按首次出现，需指定 `nulls` | 文字、码点数、指定格式 |

文本组支持 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go，另有 [C、C++、Rust 的受限子集](../evaluation/quality/native_ribbons_fixed.md)。过程布尔组覆盖这十种语法。文本最多 8 个布尔形参，布尔公式最多 16 项输入，整个域最多 65,536 行。文本先对未选中的形参分组，每组只保留一个到达的代表和一个未到达的代表。完整真值域使用整数位集，按坐标比较真假和空值。纯布尔模型不推断表达式外的控制流。输入按独立布尔量建模，不会推断调用链以外的真实可控性。

`changeWitness` 给出两条都能到达而结果不同的输入行，`reachWitness` 给出一条到达和一条未到达的行。此接口的证据编号按 `radices` 的混合进制读取，最后一个输入变化最快，0 为假，1 为真，2 为 SQL 空值。编号与选择参数的掩码独立。`stable` 表示至少有一行到达，且指定组不能改变结果或到达条件。所有行均未到达时为 `unreachable`，不支持或超限为 `unknown`。

已有 ast-grep 规则时，沿用 `review` 的提交、文件和记录参数。例如使用 `--capture X --facts input_influence --contract '{"model":"text","mask":3}' --queue input-influence --format context`。SQL 或其他规则也可用 `--match` 选完整表达式。只有得到可核验的 `stable` 才暂缓所问问题，成对记录要求两边条件一致且都稳定。值即使不受指定组影响，也可能受其他输入影响或随提交发生变化。这个队列不判断整个 PR 是否可免审。需要完整证据行时可对原始报告用 `--include-values`。

[分组与测评结果](../evaluation/quality/influence.md)

## 整数实参能否被指定输入改变

例如 `emit(x-x+y, x)`，让 `x` 和 `y` 分别在 0 到 2 之间取值。固定 `y` 后变化 `x`，第一个实参始终是 `y`，第二个实参会改变。如果前面还有 `if (x == 1) return`，第一个实参的值仍然不变，但有些输入不能到达这行。

```json
{"model":"integers","domains":[[0,2],[0,2]],"mask":1,"outputMask":1}
```

- `mask` 和 `outputMask` 的最低位分别是第一个入口参数和第一个实际参数。选中多个位置时，比较整组实参的值。若 ast-grep 已捕获完整的单个实参，把 `"outputMask":1` 换成 `"selection":"capture"` 即可。
- 可声明 1 至 4 个闭区间，组合数最多 256，选中的输入至少有一个可变。程序按有符号 32 位整数计算，所有实参都要能解释。十种过程语法可用。跨过程可选 [helpers](integer-helpers.zh.md) 和 [callers](integer-callers.zh.md)，同时使用时两者范围须相同。`domains` 对应每条路径的最外层形参。
- `rows` 按调用路径和输入组合计数。`variedContexts` 对每条路径和未选输入的固定取值各计一次，`valueContexts` 与 `reachContexts` 可重叠。不会拿不同调用者的结果配对。行号从 0 开始，路径在最外层，最后一个入口参数变化最快。完整输出的 `changeExample` 给出同一路径的两份输入及实参，`reachExample` 的 `after: null` 表示未到达。紧凑报告省去见证行和示例。
- `changes` 表示两次都到达且实参不同，`reach-only` 表示只发现到达性变化，`unreachable` 表示全部未到达。只有 `stable` 且证据可复算的结果才可从 `input-influence` 专用队列中暂放。稳定只针对给定输入组、范围和路径，不能推断真实输入来源或整个参数是常量。未解析调用、越界运算、预算耗尽都保留复核。
