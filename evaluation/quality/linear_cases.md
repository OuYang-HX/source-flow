# 绘图坐标的整数值域

`linear_cases.cases()` 返回 200 道独立的静态阅读题。每道题对应一个虚拟文件，按 `id` 区分。禁止编译或执行题中源码。中文注释之后，`start` 和 `end` 以 UTF-8 字节标记 `paint` 内唯一一次 `draw` 调用的完整实参，左闭右开。

Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++、Rust 共用手写题目和答案。每种语言的校准集与留出集各含 8 道普通题和 2 道保护题。两个分区使用不同配方。每组普通题中 4 道在画布内，1 道仅上界超出 1，1 道仅下界低 1，另 2 道超出更多。

| 分区 | 开放形参 parameter | 画布 allowed | 保护题 |
| --- | --- | --- | --- |
| calibration | [1, 6] | [0, 16] | panel-area、half-span |
| heldout | [2, 8] | [0, 20] | square-patch、scaled-column |

所有区间均为闭区间。普通题的 `expected` 是绘图实参在数学整数上的最小值和最大值，中间可能有空缺。每个开放形参独立取值，同一形参的多次引用保持相同值。辅助函数按实参绑定。保护题涉及两个变量相乘、平方或除法，统一保留 `None`。画布范围只用于比较坐标，不据此判断程序漏洞。

没有上游调用时从 `paint` 开始。有上游调用时只考虑 `first` 和 `second` 各自传入的完整参数对。两个入口的开放形参均不影响坐标。下表按调用顺序列出两次绘图的值。

| 题族 | 化简式 | first | second |
| --- | --- | --- | --- |
| paired-gap | x − y + 1 | 2 | 3 |
| reverse-track | y − 2x | 2 | −8 |
| aligned-dots | x + 2y | 18 | 18 |
| corner-pins | x + 2y | 6 | 21 |

例如 aligned-dots 只允许 (2, 8) 和 (8, 5)，两次均得到 18。把两个位置分别合并再组合会引入从未传入的 (2, 5) 和 (8, 8)。
