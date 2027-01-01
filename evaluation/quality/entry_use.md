# 从一个 Java 类型操作反查入口

```java
import java.awt.Point;
class Page {
    void paint() { this.dot(); }
    void dot() { new Point(); }
}
```

用 ast-grep 选中 `new Point();` 的整条语句或内部的 `new Point()`。选择 `--match --facts call_contexts --queue call-contexts`。

```json
{"model":"entry-use","entry":"paint","receiver":"exact","ownerType":"java.awt.Point","operation":"new"}
```

这里直接调用距离 `hops=1`，且源码类型与构造操作均符合，返回 `present`。如果改为显式导入另一包里的同名外部类，`ownerMatch=false`。如果移除 `paint` 到 `dot` 的调用，`linked=false`。两者都会令这个具体问题的答案为 `absent`，不能据此判断整个语句安全。还可给定类型限定的方法名，例如 `java.lang.Math` 与 `abs`。省略 [`receiver`](exact_receiver.md) 时沿用静态入口和静态调用路径。

## 判断与验算

- 假定输入是合法 Java、提供了当前项目完整的相关名称空间、外部类型及操作可用。解析简单的全限定名称、[单类型导入](https://docs.oracle.com/javase/specs/jls/se21/html/jls-7.html#jls-7.5.1)及契约指定的 `java.lang` 类型。检查[名称遮蔽](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.5.5)和同包竞争。通配导入、歧义、匿名类构造、变量接收者、延迟执行或无法确认的调用边一律保留。该问题判断类型名称及操作的语法关系，不加载外部库或推断参数签名。
- 从观察点所在方法反向广度优先搜索。到达入口即可停止。报告不连通需要每个发现的方法都已经展开。环通过方法身份去重。最多 8 层、64 个方法、128 条入边，受快照更小预算限制。超限保持未知。
- 报告只存名称摘要、位置和布尔结论。对否定结果复核声明、调用位置、发现顺序、闭合情况、入口距离和名称匹配。复核针对内部生成的完整记录，不能把外部任意构造的数据当作可信源码。交给模型的摘要不包含全部调用图。

## [条件实验](entry_use_plan.md)

| 假定入口角色 | 给定类型操作 | 对应的 CWE 子问题 |
| --- | --- | --- |
| 容器应用 | DriverManager.getConnection、构造 Socket、System.exit、构造 Thread | 245、246、382、383 |
| 组件 | 构造 JPanel、StringReader、ServerSocket、ClassLoader.getSystemClassLoader | 575、576、577、578 |

这些只涉及指定 API 在入口下的引用。场景使用教学类，入口角色由题目给出。没有验证真实部署、资源生命周期或完整框架约束。八个 Java 单元格各增加条件事实，均未变更旧评分。

96 条全部定位。校准和留出各 16 正、16 负、16 保护。Linux、Windows 两端 64 个常规结论、类型、操作与距离都正确，32 个保护全部保持未知。按全送审计，常规误报 32 → 0、漏报 0 → 0。120 个未标注位置全部保留，候选 216 → 184。非空上下文 68527 → 51297 字节。单次求解约 43 和 120 毫秒，上下文排队约 5 和 11 毫秒，不含定位。另复查 `exact_receiver`、`escape` 共 416 条，双端答复及评分无变化。运行 `python -m evaluation.quality.entry_use_study --capture NEW` 可独立重测。
