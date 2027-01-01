# 从调用参数到 Java 默认保存字段

在检视者给定的保存语义下，从调用点还原每条可达输入所选的具体对象。对象可能由辅助方法创建，在局部量间传递，或先被保存为别名再重新赋值。只知道局部量的声明类型往往无法答复。

```sh
--match --facts object_contract --queue object-contract --contract \
'{"model":"defaultFields","index":1,"flow":{"helpers":"direct","booleanInputs":[0,1]}}'
```

例如 `book.keep("tone", tone)` 的第二个实参，按外围方法的第 0、1 个布尔形参组合分析。`reached` 记录执行到观察点的输入编号，`matching` 记录会到达未实现标记接口的对象的输入编号。`witness` 给出第一个此类对象的创建位置、沿途字段和终点类。null、直接返回未到达和无法判定分开处理。普通调用和仅含简单名字的接收者可以作为观察点，不推断接收者本身的实际用途。

[Java 默认序列化字段](https://docs.oracle.com/en/java/javase/21/docs/specs/serialization/serial-arch.html#defining-serializable-fields-for-a-class)在这里采用普通 final 类、无参构造和直接初始化的 final 字段子集。先检查构造图完整且无环，再从实际传入的根对象沿默认实例字段找最短证据路径。静态和 transient 初始化也要检查可构造性。支持跨文件和显式导入。自定义写入方法、可变字段、别名类型不明确和构造环保持未知。

最多 4 个布尔输入、6 层辅助调用、96 次调用展开、32 个构造类和 128 个字段。复用[对象路径](ink_route.md)、[字段约束](serial_fields.md)和[顶层声明表](panel_base.md)。无需构建、装载、创建或写出任何被检视的对象。

## [48 题](paint_object_plan.md)

会话属性与默认存储两个角色各 24 题。每个角色的两个分区各有 5 个违反、5 个符合、2 个保护。40 个常规位置的到达集合、命中集合与证据存在性符合标签。8 个保护位置仍在队列里。指定位置从 48 降至 28。计入额外 15 个未标注调用后，从 63 降至 43，减少 31.7%。

[Linux 报告](results/paint_object/checks.json)独立定位约 14 ms、求解 62 ms、队列编码 12 ms。Windows 分别约 447、147、30 ms。两端计分摘要相同。CWE-579、CWE-594 仅采用显式声明这两种存储语义的[条件证据](results/paint_object/layer.json)，没有对真实容器、传输方式或最终执行结果作推断。
