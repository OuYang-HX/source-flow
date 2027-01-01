# 哪些输入决定是否调用，哪些输入组成标题

```python
def album(flag, title):
    if flag == "a":
        draw(title)

def paint(x, y):
    album(x, y)
```

让 ast-grep 选择整个 `draw(title)`，配合 `--match --facts argument_language --queue argument-language` 和以下契约。

```json
{"model":"text","entry":"paint","inputMask":1,"question":"changes","selection":"sequence","conditions":"local","guardInputs":"parameters"}
```

这里 `guardMasks=[1]` 表示条件读取第一个入口参数，`dataMasks=[2]` 表示标题由第二个参数组成。固定 y 只改变 x，任意两次能到达绘图位置的输入都有相同标题，答案为 `absent`。改成 `album(x,x)` 时，两个位图都为 1，但所有能到达的标题都是 `"a"`，答案仍为 `absent`。再把条件改为 `flag.startswith("a")`，标题可以是 `"a"` 或 `"ab"`，答案变成 `present`。

## 求解范围

- `guardInputs=parameters` 和 `conditions=local` 或 [`lengths`](length_words.md) 一同使用。附加条件形参的声明作为根，复用同一个调用图，同时绑定一组实参。一个形参在条件和输出中重复使用时保持同一次取值。仅改变能否到达、没有两次可观察差异的输入不算改变标题。完全无可行调用时 `argument_language` 保留未知。
- 有具名入口时，每行对应一个调用组合，位图在筛选前计算。`usedMask` 包括所有结构来源，位图本身不证明可变性、外部控制或真实运行中的可达性。`argument_transfer` 的数据位图覆盖全部调用实参，检查复制时仍按 `outputMask` 选字段。`where` 是字段筛选条件，不计为局部路径来源。
- 一个程序点至多 8 个判断、64 个调用组合、4096 种输入效果组合。只接受未重写的简单文本形参。上游调用路径条件与隐式异常不在模型中。隐去原文字面量，复核负结论时重放图、条件、位图和求解结果。旧契约保持原有范围。

## [预先冻结的两组题](gated_words_plan.md)

Linux 和 Windows 同分。校准和留出各 56 个常规、14 个保护。每组 48 个正确、8 个普通未知、0 个错误结论。合计 16 个普通未知均为 Java 实例方法，当前入口接受 Java 静态方法。28 个保护项全部保持未知。按常规题送审队列计算，误报 56 → 8，漏报 0 → 0，正例保留 56 个，其中 8 个以未知保留。连同全部 220 个非标注命中，候选 360 → 312。非空上下文 120547 → 83618 字节。

单次求解 Linux 181 毫秒、Windows 482 毫秒，生成送审上下文 22 和 60 毫秒，均不含定位。Linux 复用了先前核实过的相同定位记录。旧的 `exact_words` 和 `routed_text` 两组 944 份答复在双端逐项一致。此项独立核算，不增加 CWE 覆盖。
