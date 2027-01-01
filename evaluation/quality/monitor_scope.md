# Java 写入位置和同步范围

`monitor_scope` 只读一段 Java 源码。对 ast-grep 的 `assignment_expression` 整体命中，给 `review --match` 传 `--facts monitor_scope --contract '{"model":"common"}' --queue monitor-scope`。从明确分配了角色的候选中，暂缓有完整否定证据的条目。没有分配角色的候选要另行保留。

| 提问 | present 的含义 | 练习关联 |
| --- | --- | --- |
| shared | 写入静态整数时没有持有指定的声明类锁 | 567 |
| monitor | 写入处持有任一显式监视器。需由使用者指定禁止此操作的角色 | 574 |
| common | 两个方法写同一静态整数，不能证明有共同的稳定监视器 | 662 |
| singleton | 第一次判空时没有持有指定类锁 | 1096 |
| double | 两次判空中，仅内层持有类锁，且字段未声明 volatile | 609 |

类锁依声明类匹配。独立调用的实例可能不同，所以不能把两个 `this` 当成共同锁。私有静态 final Object 仅在分别以新对象初始化时受支持，按声明区间区分。同步语句退出就丢弃相应锁。每次判空记录自己的区间及当时的持锁深度，复核时按这些区间重建先后关系。语义依据见 Java 规范的[同步方法](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.3.6)、[同步语句](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.19)与[内存模型](https://docs.oracle.com/javase/specs/jls/se21/html/jls-17.html#jls-17.4.5)。

限普通顶层类、直接写、明确绑定、只计方法内的显式同步。假定源码有效、没有外部改写或额外调用约定。common 要求两个不同的方法各写一次，其他模型要求一次。延迟创建限默认初始化的引用字段和直接无参构造。double 要求第二次判空已持有类锁。复杂分支、显式继承、额外写入、可变锁或不明确的名字保留待审。类上限 64 KiB、4096 个语法节点、64 个成员、32 个方法、64 次写入、12 层嵌套。没有证明并发可达、整体线程安全、容器角色或完整 CWE 条件。

## 冻结练习

[同步题](monitor_cards.md)与[判空题](lazy_paints.py)在实现前按题族标注。两组各 30 题，均有 10 正、10 负和 10 道范围外题。两组分别保留全部正例和范围外题，暂缓 10 负例，没有误判或未到达。完整命中由 75 条减少为 55 条，其中 15 条没有指定角色，保留。没有把这些位置计入精度分母。原始候选位置和契约均由练习提供，未验证自动分派能力。

Linux 一次分项计时为定位 13.86 ms、60 次求解 37.82 ms、带队列的上下文构造 10.12 ms。原始上下文 37,375 字节，带队列 35,256 字节。计时只描述本次小样本。运行 `python -m evaluation.quality.monitor_scope_study` 核对[记录](results/monitor_scope/checks.json)，追加 `--capture 新目录` 可重跑。
