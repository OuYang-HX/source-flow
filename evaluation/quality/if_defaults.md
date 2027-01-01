# 0.121 · Java 新建对象的字段初值

[辅助写入与旧对照](stamp_effects.md) · [同一回放程序](if_writes.py) · [新结果](results/if_defaults/checks.json) · [测试](../../tests/test_field_initial_values.py)

```java
class Brush { int shade; }
class Lesson {
    static void tint(Brush p, int v) { p.shade = v; }
    static void sketch(int x) {
        Brush a = new Brush();
        Brush b = new Brush();
        tint(b, x);
        draw(a.shade);
    }
}
```

在 `draw(a.shade)` 上查询 `argument_dependency`，使用 `{"entry":"sketch","inputMask":1,"outputMask":1,"storage":"fields","writes":"local"}`。两个对象的分配位置不同，b 上的写入没有改变 a 的字段。结果为 `absent`，证据包含 `default-value` 节点，分别指向字段声明和分配位置。把第二次分配改为 `Brush b = a;`，会读到辅助函数写入的 x，结果为 `present`。

[Java 语言规范 4.12.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.12.5) 和[对象初始化顺序](https://docs.oracle.com/javase/specs/jls/se21/html/jls-12.html#jls-12.5)给出了语义依据。当前只在启用辅助写入的简单字段类上按需建立初值，支持 int 的零、boolean 的假、String 引用的 null。没有把局部变量、JavaScript 缺失属性或 Python 缺失键当作这些值。自定义构造、显式初始化、显式继承、方法、静态字段、volatile、未知调用等继续复核。对保留旧值的条件分支，初值可作为一个选择参与合并。新增的声明、分配和辅助写入位置也占用证据预算。

## 同一 IFSpec 教学回归

沿用[固定范围](if_classroom_plan.md)和上一版两个契约的比较。已有 22 个题目中的 19 个定位成功，3 个定位缺口仍按未知保留。19 对新旧观测中，18 对完全相同，一对从未知变为无依赖。没有改变任何已确定的答案。字段模式与旧组合的那一处结构和语义分歧仍在，有限语义答案优先。

| 合并后 | 正例未知 | 负例未知 | 误留负例 | 漏送正例 | 待审 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.120 | 4 | 7 | 8 | 0 | 17 |
| 0.121 | 4 | 6 | 7 | 0 | 16 |

原留出组待审由 6/7 降到 5/7，校准组为 11/15。9 个正例保留，只有 5 个得到确定的有依赖判断。Linux 含重新创建视图的单轮辅助写入模式耗时 44.5 ms，普通字段模式 93.3 ms，上次为 44.4 和 44.8 ms。前后顺序有交替，单轮不足以解释普通字段的波动。可用 `python -m evaluation.quality.if_writes --verify evaluation/quality/results/if_defaults` 离线重算。
