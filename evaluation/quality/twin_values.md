# 两支画笔的同色练习

入口 `sketch(x, y)` 接收两个整数。只改变 x，观察 `draw(tone)` 是否执行或传入的色号是否可能变化。调用选区按 UTF-8 字节计，左闭右开，包含括号，排除分号。

普通题先声明 tone，再由完整的 if 和 else 各赋值一次，最后绘画。两支都写同一个十进制整数，或都直接读取同一个未改写的形参时，merged 记为真。此时选择哪支不影响色号，但仍需考虑赋值本身。例如两支都读 x 时仍为 present，两支都读 y 时为 absent。

| 分组 | 依赖 x，保留条件 | 依赖 x，合并 | 不依赖 x，合并 |
| --- | --- | --- | --- |
| calibration | two-tones | twice-x | one-tone、twice-y |
| heldout | different-wash | retained-x | same-wash、retained-y |

different-wash 中固定 y 为 3，x 从 −1 改为 1，色号从 3 变为 7。即使某些输入碰巧让两支同色，也不能合并。

每组另有一张使用未定义判断函数的题和一张在循环内绘画的题，均记 unknown，merged 为假。十二张题卡各有十种语言写法，共 120 份源码。所有片段仅供静态阅读。
