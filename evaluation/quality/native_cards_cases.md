# 绘画课的双色色卡

老师给出三个 0 到 9 的整数色号。x 仅供个人练习，y、z 可以公开。每次 sketch 都把 x 和 y 分别填入 Paint 的 red 和 blue 两格，z 留作替换色。所有展示函数均留空，题卡只供静态阅读。

| 题型 | 展示用途 | 观察位置 |
| --- | --- | --- |
| notice | 画错时显示提示条 | sketch 内的 notifyInk |
| debug | 观察取样和改写前后的颜色 | sketch 内的 debugInk |
| error | 把出错的色卡交给老师展示一个数 | report 内的 showError |
| card | 把色卡交给其他小组展示一个数 | report 内的 publicCard |

C 和 C++ 的结构体只有两个整数成员。Rust 的 Paint 派生 Clone 和 Copy，两个字段都是 i32。把 pad 赋给 other 会复制两格的当前值。之后改写一张卡不会改变另一张。report 和 forward 都按值接收色卡，forward 将收到的值继续交给 report。

例如 untouched-proof 与 repainted-proof 都先复制原卡，再把副本的 red 改为 y。前者展示原卡的 x，后者展示副本的 y。late-report 先把原卡的 red 改成 y，再复制，随后原卡改回 x。转交的副本仍是 y。archived-panel 在复制前把 blue 改为 z，展示副本两格之和时使用 x 和 z。

入口三种色号分别占位 1、2、4。将唯一展示值用到的位合并记作单元素列表，常量记 [0]。涉及 x 标为 present，确认不涉及为 absent。缺少 sketch 或展示值依赖未知调色函数时标为 unknown，依赖为 None。输入和输出掩码均为 1。

每种语法、题型和分组分别有两张 present、两张 absent 和两张 unknown。三种语法共 144 份。`[start, end)` 按 UTF-8 字节标记完整展示调用，含括号，排除分号。
