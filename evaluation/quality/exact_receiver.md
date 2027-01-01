# 指定 Java 入口对象的实际类

[Java 方法选择](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.4)可能取决于运行时对象。只有当调用方能够确认 `paint` 的接收者就是声明它的类时，才使用 `receiver=exact`。不提供该条件时，原有静态入口规则不变。

```java
class Page {
    void draw(String text) {}
    void album(String flag, String title) {
        if (flag.equals("a")) draw(title);
    }
    void paint(String x, String y) { this.album(x, y); }
}
```

对 `draw(title)` 用 `--match --facts argument_language --queue argument-language` 和下面的契约。固定 y，改变 x 只能改变调用条件，无法得到不同标题。将 `inputMask` 改成 2 就可以得到不同标题。

```json
{"entry":"paint","receiver":"exact","inputMask":1,"model":"text","question":"changes","selection":"sequence","conditions":"local","guardInputs":"parameters"}
```

`argument_transfer` 及 `call_contexts` 的 `entry`、`reentry`、`shared-target` 也能用同一个前提。调用关系只判断源代码中的直接路径，不证明路径条件成立。倒查沿用不可变快照中按名查找的调用候选与声明索引。接收者解析器只属于本次问题，不向普通解析器写入条件结论。证据记录顶层类位置；送审前还要核对入口、目标和各步位置是否落在类内。

范围限于同一个顶层普通类、隐式或显式 `this`、无同名重载的实例方法。继承、其他对象、延迟执行、嵌套类或存在无法确认的相关调用时保留未知。该模型不推断框架代理、动态分派、对象别名或反射。

## [固定回放](exact_receiver_plan.md)

[旧题](gated_words.md)的 20 条 Java 源码保持不变。额外明确接收者类型后，16 个普通未知得到 8 个稳定与 8 个可变，4 个保护题保持未知。再加上显式 `this` 版本和 64 个干扰项，合计 104 条。校准和留出分别命中 16 个常规、36 个保护。双端总计 32 条常规结论与来源均正确，保护 72 条全部未知。相对选点全送审，常规误报 16 → 0，漏报 0 → 0。保留全部 208 个未标注位置，总候选 312 → 296，非空上下文 78416 → 71776 字节。

Linux、Windows 单次求解约 93 和 284 毫秒，生成队列上下文 10 和 35 毫秒，不含定位。两端复查原有 140 条旧契约，答复与评分保持一致。此测试复用了已知材料，独立计分，不增加 CWE 覆盖。
