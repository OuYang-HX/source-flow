# 入口下的 Java 目标声明

```java
class Page {
    void paint() { this.outline(); }
    void outline() { brush(2); }
    private native void brush(int size);
}
```

选择调用 `brush(2)`，用 `--match --facts call_contexts --queue call-contexts` 和以下契约。

```json
{"model":"entry-declaration","entry":"paint","receiver":"exact","modifier":"native"}
```

这里 `paint` 距离调用所在的 `outline` 一步。匹配到实际声明的 `private` 和 `native`，虽然没有方法体，仍可回答声明问题。查询 `synchronized` 会返回 `absent`。查询入口能否调用此声明与分析方法体是两个问题。[Java 声明语法](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.3.4)允许把本地实现放在源文件之外。工具不加载该实现。

接受同一顶层普通类的唯一直接方法和普通位置参数。可问 `public`、`private`、`protected`、`static`、`final`、`synchronized`、`native`。省略 `receiver` 选择静态入口与静态目标。实例方法需要[已知动态类](exact_receiver.md)。不带方法体时必须是 `native`。重载、可疑遮蔽、实参数量不符、抽象声明、其他对象与延迟求值保留未知。假定类型检查成立，不解析外部库。与 [`entry-use`](entry_use.md) 共享入口查找预算，独立检查每个调用和声明。负结论核对调用图、声明范围、修饰符集合、方法体及证据摘要。

## [事前登记](entry_modifier_plan.md)

两个问题各 9 个校准、9 个留出，每组各 3 正、3 负、3 保护。Linux 和 Windows 均命中 36 个位置，24 条常规题的声明、方法体、修饰符和入口距离全部正确，12 条保护全部未知。常规误报 12 → 0、漏报 0 → 0。未标注 50 个位置保留，候选总计 86 → 74，非空上下文 25396 → 19044 字节。Linux 和 Windows 的单次求解为 23 和 74 毫秒，队列上下文约 2 和 4 毫秒，不含定位。两端复查 `entry_use` 与 `nested_escape` 共 236 条旧答复及评分相同。

只有 `native` 组在假设调用由 JNI 实现时对应 CWE-111 的直接调用子问题。修饰符不能证明 JNI 的具体实现方式或代码是否安全。同步组只作对照。
