# 按值传递的结构体

C、C++ 和 Rust 现可在 `argument_dependency` 或 `argument_policy` 中使用 `"storage":"fields"` 查询普通标量结构体。选择外层 `show` 调用，指定 `{"entry":"sketch","storage":"fields","inputMask":1,"outputMask":1}`。

```c
struct Tint { int first; int second; };
void show(int v) {}
void panel(struct Tint box) { show(box.first); }
void sketch(int x, int y) {
    struct Tint ink = {x, y};
    struct Tint saved = ink;
    ink.first = y;
    panel(saved);
}
```

此处的依赖是第一个入口位 x。改成传入 ink 后，依赖变成第二个入口位 y。赋值时复制各字段最后写入的来源，后续覆盖只改变对应副本。按需生成字段声明、结构体布局、分配点、复制点、接收者和写入位置。跨过程读取会将成员与布局一起带回实参。完整报告可以检查 `layout`、`declaredMember` 和 `copies`。缺少这些证据的否定答案不会从待审队列中延期。

## 支持边界

- 对 [C 的普通初始化](https://en.cppreference.com/c/language/struct_initialization)和 [C++ 聚合初始化](https://eel.is/c++draft/dcl.init.aggr)，要求单一顶层定义，成员为 int 或布尔量，按声明顺序完整赋值。[C++ 的逐成员复制](https://eel.is/c++draft/class.copy.assign)限简单值类型。指针、引用、联合体、成员方法、构造函数、继承、位域、预处理和需要外部声明的情形保持未知。
- 依据 [Rust 的结构体表达式](https://doc.rust-lang.org/reference/expressions/struct-expr.html)按字段名称配对，普通整型或布尔成员均须显式写出。对别名形式的局部赋值，限定[可复制类型](https://doc.rust-lang.org/std/marker/trait.Copy.html)，仅认可紧邻的内置 Clone 与 Copy 双派生。其余属性、引用、宏、显式实现与更新语法保留未知。没有模拟借用检查器。
- 条件是源程序有效、写入和调用没有隐藏效果、函数直接且按值传递。每个文件最多 256 个顶层项，单个布局 1,024 个语法节点和 64 个字段，前缀最多 16 个对象和副本。独立的绑定与调用视图只在显式要求原生字段时使用，不改变常规标量或指针问题的假设。

## 教学回归

[预登记的 48 张题卡](native_cards_cases.md)在三种语法分别呈现。最初的通用规则包包含本组用不到的 ArkTS，定位器因缺少该扩展拒绝加载。实际[规则包](results/native_cards/calls.yml)只取原有 C、C++ 和 Rust 三条，选择器与题面不变。沿用[本地提示与调试色号](field_reads.md)及[转交出错色卡与个人色号](field_pass.md)的角色约定，分别记录 CWE-210、215、209、359 的条件事实。题面已指定私有输入与输出目的地，不推断真实权限、故障和信息泄露。

共 261 个语法命中，144 个有标注的目标全部命中。其余 117 个无标签。两组各 72 题，分别 24 正、24 负、24 保护。合计常规 96 项均与人工标注一致，48 个正例及 48 个保护项均保留，待审量 144 → 96，误留反例 48 → 0。Linux 单次定位 24.5 ms，审查 171.5 ms，上下文与队列生成 4.9、33.4 ms。含空页字节数 95,422 → 89,154。运行 `python -m evaluation.quality.native_cards_study` 核对[结果](results/native_cards/checks.json)。
