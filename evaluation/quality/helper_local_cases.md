# 绘图实参的局部来源题

`helper_local_cases.cases()` 每次返回一份独立的题集。源码仅作静态分析输入，禁止编译或执行。每题独立使用一个虚拟文件，文件名可以跨题重复，以 `id` 区分。

Java、JavaScript、TypeScript、TSX、ArkTS（.ets）、Python、Go、C、C++、Rust 各有 16 题。校准集与留出集各 80 题，各自使用 8 个题族，同族的 10 种语言留在同一分区。每种语言每个分区有 3 题仅依赖整数字面量、3 题依赖入口形参、2 题要求保留未知。分母为普通题 120、保护题 40，共 160。

| 分区 | 仅字面量 | 含入口形参 | 保护 |
| --- | --- | --- | --- |
| calibration | fixed-margin、tile-width、grid-pitch | translated-origin、frame-depth、stroke-limit | clip-left、external-brush |
| heldout | canvas-half、dot-spacing、diagonal-mark | paired-ticks、panel-corner、arc-radius | conditional-inset、missing-palette |

`start` 与 `end` 按 UTF-8 字节标记入口 paint 内 draw 的完整单个实参，左闭右开。开头中文注释用于区分字节与字符索引。部分题先将计算结果保存在 pixel 中，此时只标记 draw 内的 pixel。

普通题只使用按值传递的标量、顺序初始化、加减乘和直接调用。每个普通题中的所有整数字面量与所有 paint 形参均参与结果。因此 `leaves` 收集各整数字面量及 paint 形参声明名的字节区间，按源位置排序。同一声明多次使用只记一次，相同数值在不同位置分别计入。Rust 的 i32 属于类型名。保护题包含分支提前返回或依赖未声明函数，统一标记为 `unknown`，`leaves` 为空。题族及标签直接由绘图配方定义，生成过程不查询分析结果。
