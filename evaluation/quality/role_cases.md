# 绘图课的位置契约

[样例生成器](role_cases.py)的 `cases()` 返回 120 个独立文件。C++、JavaScript、
TypeScript、TSX、ArkTS 和 Python 各使用相同的 20 道题，便于按题对照语言。
校准组 `calibration` 和留出组 `heldout` 各有十种不同配方，每种语言每组含
3 道匹配、3 道调序、1 道多余重复、1 道其他替换、2 道算术保护题。
同一配方的六种写法在同一组。样例仅为源码数据，不运行绘图函数。

每题给定 `paint` 入口的四个数字，并明确规定 `draw` 的两个或三个位置分别应取哪个入口值。
配方按顺序手写期望来源、局部复制的右值、实参文本、实际来源和结论。
例如 `stripe` 要求 `a,a,c`，调用传入 `y,x,a`，其中 `x` 复制自 `c`，
`y` 复制自 `a`，故实际为 `a,c,a`。同一来源出现两次符合次数要求，差别在次序。
字母只用于指向声明，角色由题设给出。

依照[位置实参来源](positional_origins.md)的比较规则，完全相同为 `matched`，
仅顺序不同为 `permuted`。若多重集不同，某来源重复且超过要求次数为 `duplicate`，
其余已证实替换为 `different`。保护题有一个算术表达式，整题为 `unknown`，
`origins` 为空表示没有完整序列，其他位置仍可单独有已知来源。

所有位置都是 `source` 的 UTF-8 半开字节区间。`[start,end)` 只含调用表达式，
`target` 覆盖完整的 `draw` 定义，均不含末尾换行。`formals` 按顺序标记
`draw` 形参名，`required` 与普通题的 `origins` 逐位置标记 `paint` 形参声明名。
[测试](../../tests/test_role_cases.py)从生成的文本独立读取复制与实参，再核对位置及分类。
