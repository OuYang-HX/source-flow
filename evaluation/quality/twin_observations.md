# 两条画路上的同一次落笔

画室练习的入口是 sketch(x, y)，两个形参都是整数。观察者只看选中的 draw 调用是否发生，以及它展示的第一个数。题目问这两件事中是否有一件在结构上依赖 x。所有片段只供阅读。

当一个直接的 if/else 两臂各只有一条 draw，实参是简单变量或整数字面量，且两条调用的字节完全相同时，把它们视为同一次落笔。paired 为 true 的题只消去这对分支自身的选择条件。外层仍然决定是否落笔，实参仍然决定落笔的数值。

- twin-ink 从 else 臂选中 draw(x)。虽然两臂都落笔，数值仍来自 x，因此为 present。
- twin-wash 两臂都展示 y。合并后无条件展示 y，因此为 absent。
- outer-frame 的内层两臂都展示 3，但外层仍由 x 决定是否进入，因此为 present。
- matched-frame 从内层 else 臂选中 draw(7)。外层只读取 y，因此为 absent。
- two-dots 两臂展示不同的数字。选中第二条调用时保留 x 的分支选择。

保护题含循环或未知的调色条件，记 unknown，paired 为 false。Go 用条件式 for 表示循环。每个分区各有两张 present、两张 absent 和两张 unknown，十种语法共 120 份。选区按 UTF-8 字节计，从 draw 开始，包含右括号，排除分号和换行。
