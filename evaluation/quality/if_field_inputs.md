# 0.122 · 从观察调用回溯到入口静态字段

[求解契约](../../jstring/entry_fields.py) · [预登记程序](if_field_inputs.py) · [原始观察](results/if_field_inputs_before/checks.json) · [成员调用回放](results/if_field_inputs/checks.json) · [原返回值分组](if_classroom_plan.md)

```java
class Studio {
    static int palette;
    static class Pen {
        int shade;
        Pen(int v) { this.shade = v; }
    }
    static void sketch(int x) {
        Pen p = new Pen(palette);
        canvas.lines.draw(p.shade);
    }
}
```

对 `canvas.lines.draw(p.shade)` 提问。下列契约把入参 x 设为第 0 位，类级输入 palette 设为第 1 位。结果是 `dependencies: [2]`。没有读取或运行目标工程。

```json
{"entry":"sketch","inputs":"parameters-and-fields","inputMask":2,"outputMask":1,
 "storage":"fields","writes":"local","conditions":"definitions"}
```

* `inputs` 是显式边界假设。它按声明次序把当前 Java 类的可变静态标量字段追加到本方法形参之后，共至多 8 个。`parameters` 和 `staticFields` 分开标明位置。既可用于 `argument_dependency`，也可用于 `argument_policy`。字段被视为入口时已有的独立输入，哪怕声明处带有初始值。该选项不能证明字段受外部控制。
* 入口为当前顶层类的静态方法。仅支持普通 int、boolean 和 String 声明。显式继承、volatile、final、数组、可见的同名字段写入等继续复核。假定观察前没有反射、外部改写和并发影响。
* 显式开启本地写入后，还支持单一、直接复制标量形参的构造方法。记录实参、形参、构造声明和赋值位置。构造重载、隐式转换、分支或未知调用会停止求解。
* 参数依赖与权限问题还可选中接收者由普通名称及点号组成的调用。只判断实参，假定接收者读取无副作用，不推断成员实现。计算属性、可选链、调用结果作接收者、指针访问和未解决的本地引用仍保留。七种语法有正反例，C、C++、Rust 的测试仍要求保留未解的间接存储及传参语义。

## 独立的 10 题

在原 [IFSpec 教学目录](https://github.com/statycc/ifspec/tree/916bdac9f17b25f4edf6c53151589d7ab560f9fb/JavaSourceCode) 39 题里，之前只对其中 22 个返回值题计分。剩下 17 题里 10 题符合静态字段到单类输出形参的标准，余下 7 题保持原状态。本页不改变原分母和 CWE 计分。

使用 RIFL 的角色、允许方向和输入声明确定位置，规则只定位方法调用。15 个候选中有 11 个输出位置，另外 4 个没有标注。两次求解使用完全相同的位置。每题可有多个位置，任意确定的路径都要保留，未能排除的未知也保留。输出对象按课堂题面约定，只校验写法。数组与字段两种查询都尝试，若结论冲突则保持未知。

| 分组 | 待审 | 正例保留 | 误留负例 | 漏送正例 | 未知 |
|---|---:|---:|---:|---:|---:|
| 原入口拒绝成员观察 | 10 | 4 | 6 | 0 | 10 |
| 允许成员观察，只比较参数值来源 | 6 | 3 | 3 | 1 | 4 |
| 再保留受控位置 | 8 | 4 | 4 | 0 | 6 |

**只根据参数值会漏掉 1 个正例。** 两种输出位置可能展示不同常量，是否执行本身也可传递信息。预登记的保护策略把非方法体直接语句中的未知或否定答案保留。这里的保护是评测适配器的结构检查，普通值查询不会自动考虑调用是否发生。即使采用保护策略，4 个正例仍有 3 个靠未知保留。历史校准组 9 题送审 8 题，原留出组只有 1 个负例，不能据此估计整体精度。

Linux 首次定位 10.0 ms。成员调用回放先用字段，再复用同一视图检查索引，分别累计 72.0 与 2.0 ms。耗时不可直接比较。使用 `python -m evaluation.quality.if_field_inputs` 离线重算。重采集用 `--java-source JavaSourceCode目录 --capture 新目录 --reuse evaluation/quality/results/if_field_inputs`。
