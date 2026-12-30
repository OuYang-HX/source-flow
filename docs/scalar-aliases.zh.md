# C++ 直线标量的实参来源

通过 `decide` 或使用命中记录的 `review` 查询 `argument_sources`，把选区放在一个完整的普通位置实参上，给出以下契约。

```json
{"boundary":"snapshot","selection":"argument","returns":"expressions","resolution":"direct-names","effects":"scalar-aliases"}
```

调用者须确认直接调用保留名字，排除调用目标的别名和动态分派。局部数据引用允许别名。`scalar-sources` 节点按来源列出叶子边和 `events`，包含参与这一项的读写及引用位置。只要遇到仍开放的形参，就尝试用同一次调用的实参继续回查。每一层都要求普通直线代码，不能在表达式中嵌套对其他函数的调用。遇到无法还原的写入、路径或语法时整项保留未决。跨调用还受[共享的工作量与图大小](caller-components.zh.md)限制。

内部函数 `jstring.scalar_aliases.trace(unit, roots, indices=None, *, spend=None)` 接受同一普通调用的一个或多个完整实参节点组成的元组。可用 `indices` 在该元组中按零起始下标选取并排序。所有实参都要通过无副作用检查。调用须独立成句或直接出现在最后的 `return` 中。

```cpp
int shape(int width) {
    int x = width;
    int &r = x;
    int saved = r;
    adjust(r);
    x = 3;
    return paint(saved, r + 2);
}
```

`saved` 复制了修改前的值，其来源为形参声明中的 `width`。`r` 与 `x` 共用存储，第二个实参的来源为 `3` 和 `2`。删掉 `x = 3;` 后，单独问第一个实参仍可回答，第二个实参的来源未决。每次普通调用都可能改写本次或更早调用接触过的槽位，恢复来源需要独立覆盖。

结果是与选择顺序一致的 `Origin` 元组。每项的 `leaves` 为形参声明名字或字面量，`reads`、`writes` 和 `aliases` 为读取名字、写入名字及相关引用声明两端的名字。各组按节点去重并按源码排序。只描述书写的操作数，不计算数值、短路可达性或调用结果。

假定输入为有效、顺序执行、无外部预处理改写的 C++。仅接受顶层简单函数、按值的 `int` 与 `bool` 形参、同类局部和同型左值引用。指针、取址、静态局部、间接写、嵌套调用、控制流和不确定绑定均放弃。调用目标和跨函数绑定由上层核实。

源文件最多 262144 字节，函数最多 4096 个语法节点、128 条语句和 64 个名字，参数及实参各至多 32 个，表达式嵌套至多 48 层，单个结果至多 128 个证据事件。可用 `spend(cost)` 累计函数及合并工作量。未决抛出 `Unsupported`，内部超限抛出 `Exhausted`，其他错误原样传播。
