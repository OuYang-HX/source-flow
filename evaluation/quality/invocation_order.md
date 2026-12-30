# Java 调用顺序开发回归

这个面板来自开发审查中已经见过的反例和新写的对照，单独计数。题目全部是绘图算术练习，向 `Inspector` 传入显式的内存源码。只在 `allocation_contexts` 的公开入口查询，不编译、加载或运行 Java。结果不能估计独立留出表现。

## 固定问题

每个快照包含一个目标方法，实际读取两个 `int` 形参并计算 `a * 7 - b`。分别选取两处读取和完整表达式。入边按从内层至外层的完整方法调用定位，位置包括文件、从 1 开始的行号和从 0 开始的 UTF-8 半开字节区间。相同行的两个相同调用具有不同位置。

12 组各有 6 个快照，共 72 个快照和 216 个查询。每一题的实参对及分支标签手写，结果按 Java 有符号 32 位算术计算。任何引擎应答都不参与标签生成。

| 组 | 对照要点 |
| --- | --- |
| actual-fresh、actual-alias、actual-class | 六种有写回的实参对，分别通过直接新建、局部别名、静态限定名调用 |
| receiver | 空工厂返回值、局部复制和直接空引用，对照确定新建与通过空引用调用静态方法 |
| order | 调用前的整除零、求余零、等值计算实参、单独前置语句，对照非零和调用后的除零 |
| guard | 恒真、恒假、嵌套类型的恒假条件、可变类状态和短路 |
| promotion | byte、short、char、移位和窄化后的实参值，目标另有 long 重载 |
| imports | 同包通配、其他包通配、显式单类型导入和同名类型 |
| shadow | 局部类、成员类、字段、同名块作用域、别名及改写为子类 |
| selection | 实参类型、宽化、重载的元数和调用选择 |
| relay | 跨文件两跳的静态及实例混合、重复括号、局部别名 |
| incoming | 同行多调用、等值调用、互斥调用、部分开放调用和无关子类 |

输入摘要为 `5f117a531bc2d62cef3f0ae1a2df08f921592ab3f793b94e4ad9ab49ea1cc672`。标签摘要为 `e2194ca0c2863656172fcd815cf7040b55b7a7d121ae75ce4ea68e42c194fa10`。两者在单测中分别核对。

## 判据

按 Java SE 21 的[名称遮蔽](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.4.1)、[方法调用转换](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3)和[重载选择](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2)确定声明。调用时依据[目标引用](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.1)、[实际分派](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.4)和[实参从左至右求值](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7.4)。既定实例的普通方法允许没有 `final`。静态方法经表达式限定时会求出并丢弃目标引用，空引用本身不阻止进入静态方法。

查询条件是无参外层入口被调用，观察时间为选中读点执行时。按[二元操作的求值顺序](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7.1)，左侧确定先抛出的异常阻止进入右侧调用。调用后才出现的异常不抹掉已发生的读。除特意写出的控制外，假定普通单线程求值和类初始化正常完成。可变类字段在入口的值没有外部约定，不能用默认初始化替代任意入口值。

| 模式 | 查询数 | 记录方式 |
| --- | ---: | --- |
| hit | 153 | 检查完整调用链、到达与整型结果，全部匹配为 exact |
| stop | 30 | 不进入目标，证明跳过记 skipped，保守拒答记 protected |
| absent | 21 | 选中了另一声明，不能给目标编造入边 |
| open | 6 | 守卫取决于外部可变值，协议要求拒答 |
| mixed | 6 | 保留已知子集且说明整体未闭合时记 known-subset |

`protected` 只说明未给出不应承诺的答案。尤其对开放条件，本协议要求完整应答能判定到达性，单纯未排除到达不满足该约定。已知应答、保守未决、漏链、多余链、重复链、错误到达和错值均分列。每行核对完成标志和原因，拒答行不得携带值。证据位置必须落在给定文件，行号与字节位置一致。证据是否足以独立重建任意执行路径不在该评分承诺内。

## 重放

`freeze()` 返回输入与标签。无参 `run()` 返回分组统计、首答、稳定性和内容摘要，`run(reverse=True)` 同时反转查询及源文件输入顺序后恢复输出行序。每个快照复用一个 Inspector，每个选点立即重复，若答复变化则保留第二次答复。输出不含耗时或本机路径。

```sh
python -B -m unittest discover -s tests -p test_invocation_order.py
python -B -m evaluation.quality.invocation_order freeze panel.json
python -B -m evaluation.quality.invocation_order run first.json
python -B -m evaluation.quality.invocation_order run reverse.json --reverse --verify first.json
```

比较两版时，使用同一脚本的绝对路径，分别将 `PYTHONPATH` 设置为各自包含 `jstring` 的源码根目录，输出到不同的新目录。每条命令各用新进程。

## 首轮开发回归

先固定上述输入、标签、判据和单测，再询问两个已复制的源码快照。脚本 SHA-256 为 `1ebdafd92f5e66e2674f1699d581bbf6267445f3b7ff5b7d3eba305d5b8cc634`。两个快照的重复应答都稳定，各自正逆序的完整报告逐字节相同。

| 引擎源码摘要 | 完整报告 SHA-256 |
| --- | --- |
| `1f0dc39d949f8b58149d7bb38523a3248dd9490fad5a8ad088ff7e951fc6e26c` | `c9d94114eedb0041781b19c3572bc9cc5a0aca6bed62257e943a5d5f77957eca` |
| `336e31a9f7600d15c9c580165fdaa3e9f5bbf3c954c0e2fbb8462d97431aff90` | `1b36fa73992ae70ba3b20763cdff5847cfdb4e541ff7ddf24d0b22e657ed7083` |

| 查询组 | 首版 | 复核版 |
| --- | --- | --- |
| hit 153 | 84 精确，69 未决 | 90 精确，63 未决 |
| stop 30 | 6 明确跳过，9 保守拒答，15 误报到达 | 6 明确跳过，24 保守拒答 |
| absent 21 | 21 保守拒答 | 21 保守拒答 |
| open 6 | 6 超出协议的完整回答 | 6 保守拒答 |
| mixed 6 | 6 个已知子集正确 | 6 个已知子集正确 |

复核版保留 78 个原精确回答。同包和通配导入中有 12 个选点由未知变为精确。两个场景的 6 个选点由精确退为未决，分别是工厂方法确定返回新实例以及调用之后才遇到除零。两版的 54 个实参写回选点和 3 个空引用限定静态调用选点始终未决。

15 个误报到达来自工厂返回空引用及其副本、先行整除和求余采用零除数、嵌套类的恒假条件。复核版在这些位置均保守拒答。此变化和 6 个开放条件上的改进表示减少无依据的完整回答，不能算作新证明了 21 次不可达。
