# 按每次赋值判断后续读取

`definition_use` 选择一个局部赋值的左值标识符。通过 `{"property":"unused"}` 查询是否没有任何路径会先读到本次写入。`{"property":"may-drop"}` 还会保留部分分支未读就覆盖或离开的情况。若 ast-grep 匹配的是整条赋值，可加 `"selection":"write"`。

```python
def draw(width):
    pad = 7
    if width == 0:
        pad = 2
    return pad
```

第一次写入的 `usage` 为 `may`，其中一条路径覆盖旧值。第二次写入的 `usage` 为 `must`，执行后必有一次读取。没有读取路径时返回 `never`。`firstUses` 和 `stops` 列出首次读取及覆盖、退出或循环位置，`lossPath` 给出一条对应的路径。`definition-use` 队列在推迟复核前重放路径。

以写入完成为起点，直接复制、参与计算、传入普通位置实参均算读取。不判断副本以后是否有用，也不说明删除语句是否保留行为。动态输入以普通标量为前提，按控制流的结构路径计算。隐式异常、别名和闭包等超出假设的情形需要复核。遇到不透明的中间操作会保留为未知。

## 未纳入覆盖统计的 CWE-563 实验

[原始约定](stroke_lifetime_plan.md) · [题卡](stroke_lifetime_cards.py) · [执行脚本](stroke_lifetime_study.py) · [原始计分](results/stroke_lifetime/layer.json)

十种语法共 200 个标注位置。160 个有确定标签的位置全部符合预期。40 个保护位置预先标为未知，其中 20 个得到了结论，未通过保护检查。按原口径保留这次失败，未把该组计入 CWE 事实覆盖。Linux 和 Windows 的评分相同。全部 1,420 个语法候选中有 1,220 个未标注位置，全部留队。队列共保留 1,320 个位置。

校准样例中，循环内直接返回变量，循环后返回常量。进入循环就读取，跳过循环则不读，因此按结构路径可得到 `may`。保留原题和原评分，不把这些额外结论改算正确。另一项[独立核对](definition_paths.py)复用既有的 JavaScript [固定点参照](read_paths.py)，可运行 `python -m evaluation.quality.definition_paths` 检查循环、分支、覆盖与两种队列问题。这组核对与原实验分开。
