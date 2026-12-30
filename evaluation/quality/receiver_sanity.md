# Java 名称绑定、改写合流与分派的第二组预登记

[手工标注器](receiver_sanity_cases.py)与[评分器](receiver_sanity.py)先于任何一臂的首查冻结。全部是新的教学源码文本，只含画格和绘图颜色。无编译、运行或导入 Java 样例的步骤。采用 Java SE 21，按选定调用可达且正常返回判断。显式的非法输入另设观察项。判定不要求引擎采用某种搜索或求值算法。

## 真值与范围

共 94 个快照、113 个完整方法调用位置。按位置分为以下各组，正反序和同一视图复查不另加分母。

| 组 | 位置 | 语义依据 |
| --- | ---: | --- |
| fields | 15 | 局部、参数、字段、继承字段、隐藏、类型转换和限定访问 |
| patterns | 15 | 模式变量的真分支、反向早退、短路、循环及局部类型的作用域 |
| prefix | 7 | 看似包名的前缀在调用处仍可能指向表达式或类型 |
| imports | 13 | 跨包的显式导入、同名字段、静态导入、按需导入、限定访问和歧义 |
| join | 22 | 布尔改写、别名、支路退出、合流、强制转换、switch 和单次循环 |
| static | 17 | 继承的重载、静态隐藏、数值提升、拆箱与歧义 |
| virtual | 15 | 声明类型决定签名，实际分派只在该签名上选择 |
| unknown | 9 | 开放动态接收者、不完整源码和非法调用 |

- 依据 [JLS 6.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.3)、[6.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.4) 和 [6.5.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.5.2) 在实际使用位置判断作用域、遮蔽和歧义名的重分类。对限定名从最左段逐步确定。单个静态导入可引入字段。字段名与类型名可以同名，参见 [JLS 7.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-7.html#jls-7.5)。
- 按 [JLS 8.4.8](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.8)、[15.11](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.11)、[15.12](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12) 分别标出字段选择、编译期选中的声明、所有正常执行可能选择的具体实现。形参类型适用性依 [JLS 5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3)。实例调用为空或向下转换失败的分支不提供正常值。静态调用可以通过值为 null 的引用限定。
- 手写选择和各目标的语义标签。方法均直接返回标记的十进制整数。按指定目标取字面量作为值，独立将标记消去换算为 UTF-8 半开字节区间和 1 基行号。每个合流点手工追踪有限布尔选择、改写顺序和保留下来的别名。两个不同运行时目标可以给出同一个数。
- 101 个可证位置有非空、精确的有限结果。92 个单值、9 个双值。其中 91 个有一个可执行目标，10 个有两个。另有 3 个开放的实例调用，任何 int 值均可由未知覆写实现产生。3 个不完整输入缺失的类型、父类或静态导入可以改变调用绑定。6 个非法或歧义表达式单列，不能将其结果当成合法 Java 的错值。所有未决、异常和证据差异原样保留。

## 取样与判定

入口为默认 `Inspector(files).at(file,start,end,facts="inferred_constraints")`。仅选中完整方法调用，含接收者及参数，不选周围语句。两臂分别按登记顺序和反序各采一次，反序同时反转快照、文件与选区顺序。每个快照新建视图，每个首答先复制保存，再在同一视图按相反顺序复查。检查输入、引擎、复查结果和已返回容器是否变化。单核串行采集，首位置含构造时间，其他位置与复查单列。耗时取最近秩 p50、p95 与总量。两臂只在这组已有位置上作有限对照。

- complete 为真时，同时考虑 interval 和 values，按 int 域内的交集解释。单点区间和单元素集合均可单独证明精确值。若排除任一可达真值记 excluded，覆盖全部但包含多余值记 wider，只有类型全集记 type-only。给出单例值但可能目标不止一个时，仍按实际可得值判断。
- 开放接收者给出严格窄于 int 全域的结论记 excluded-open。缺失上下文给出限制记 unsupported-assertion。非法源码给出结论记 invalid-assertion。三者分开报告。未决记 unresolved，仍含区间或值集另记 residual。
- 单列精确调用位置、接收者、声明与返回位置。证据角色使用 call、receiver、callee 和 return。运行时方法位置与返回表达式位置按集合比较，单独区分静态声明、仅部分目标、额外位置、其他位置和缺失。证据差异不成数值误判。withRuntimePositions 要求值精确、完整性元数据一致、调用选区精确、全部实际执行目标及返回位置精确。storageType 和 receiver 单列。初始完整清单 SHA-256 为 `81b0c8266e9328f8a3c1920a07627b4d44b78621a23ee9fa4cfb2b8e31465824`。

```sh
python -B -S -m evaluation.quality.receiver_sanity
python -B -S -m unittest discover -s tests -p test_receiver_sanity.py
python -B -m evaluation.quality.receiver_sanity --engine "$DIGEST" --out forward.json
python -B -m evaluation.quality.receiver_sanity --engine "$DIGEST" --reverse --out reverse.json
python -B -S -m evaluation.quality.receiver_sanity --rescore forward.json
```

通过 `engine_digest(Path(jstring.__file__).parent)` 获取正在使用的引擎摘要。采集创建新文件，复算支持 JSON 和无损 gzip。开封后本组只能作为可见回归集。
