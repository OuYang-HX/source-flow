# Java 接收者分支合流的独立预登记

[源码问题与语义标注](receiver_joins_cases.py)、[采集脚本](receiver_joins.py)、[模拟校验](../../tests/test_receiver_joins.py)和本说明在读取被测引擎前锁定。输入只含手写的普通颜色计算课堂源码，调用选择只使用文件名和 UTF-8 字节区间。不会执行、编译或导入 Java 代码。不得根据引擎结果删题、修改语义标签、改变阈值或重新划分分母。开封后这批题只能作为可见回归。

## 语言前提

依据 Java SE 21。普通局部变量的声明、赋值和别名以一次进入给定方法为单位。外部提供的两个布尔形参相互独立，重复读取的是当时的值。局部变量之间复制引用后，后续给其中一方写入其他引用不会改变另一方。不同 new 表达式的成功分配产生不同对象，两个对象可以属于同一个类。只计选中调用可达且正常返回的值，不声称一定到达。局部声明和条件赋值参见 [JLS 16](https://docs.oracle.com/javase/specs/jls/se21/html/jls-16.html)，引用相等、短路和条件分支参见 [JLS 15.21.3–15.25](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.21.3)。

根据 [JLS 15.12](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12) 分别登记编译期声明与正常运行时可能执行的实现。实例分派只在已选择的签名上查找覆写，不改用子类新增的重载。静态方法按限定表达式的编译期类型选择。限定表达式的值可以是 null。实例接收者为 null 的路径无正常返回。依 [JLS 8.1.6](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.1.6)，只有抽象 sealed 根下所有允许的直接子类均 final 且全部给出的场景，才将这组直接子类作为完整对象域。普通可继承类型的输入参数不因只看见某些子类就被假定为封闭。

## 独立真值

1. 手写 Java 调用点及具体实现所有者集合。标记消去时按字节换算完整调用、接收者、声明及返回表达式位置，含文件和 1 基行号。用显式变体区分目标身份与返回值。多个分配类可能继承同一实现，多个实现也可能给出相同值。
2. 对每个问题另写数学映射，按两个布尔值的四种组合与可选抽象输入逐项复核各位置可能收到的对象。映射只接收布尔值和一个类别符号，不能访问 Java 字符串或分析结果。P 表示普通根类，A、B、C 是有覆盖实现的颜色，F、D 沿用父类的同签名方法。N 表示 null，横线表示没有到达或无正常返回。X 表示一个可以任意返回 int 的外部覆写，其可达性足以排除比 int 全集更窄的无条件断言。问号表示缺少声明，此时可合法补入返回不同值的实现。X 与问号均不作为有限样本推断所有外部输入。
3. 构造器核对映射给出的实现集合和手工标签。独立测试另按实参语法、有限输入表、固定类名和手算常量，逐位校验文件、方法、返回区间及可能值。所有标记和模拟应答只用于复核，不交给被测入口。

59 个快照，82 个精确位置，72 个已知非空有限集合中，19 个有单一实现，8 个有两个等值实现，29 个有两个不同值的实现，16 个有三个或四个实现。7 个开放输入和 3 个不完整上下文另计。每个布尔取值、单个对象候选、追踪标记和复查都不单独计位置。清单 UTF-8 紧凑 JSON 的 SHA-256 为 `c92e464c4306df4ddaed6c940ee7847b1d08ca57cdaede4c612aafab6c2876b4`。

## 固定采集与计分

每个快照按文件名字典序新建默认 `Inspector(files)`。在登记选区调用 `at(file,start,end,facts="inferred_constraints")`。同一视图先按登记顺序采集再逆序复查，保存首答副本及后续变化。另一方向同时反转快照、文件和调用次序。基线在登记后首次取样。候选须单独冻结才可接触题目。两个方向均保留原始响应、异常类型及耗时，新快照首次含构造，额外位置首查与复查另计。最近秩 p50、p95 及总量只描述这次样本。

完全复用[独立评分器](receiver_sanity.py)，其文件 SHA-256 为 `3a6f31ee397534a76a4f7f9b7c4a6e7d8a97cbe83316faa7d99f62db2c52a20d`，新增分组只按手工实现数及不同值数量汇总。区间和有限值集取 int 域内交集。单点区间或等值的有限集都可证明精确。覆盖真值并带多余值记 wider，排除任何真值记 excluded，仅给 int 全集记 type-only。开放和不完整项的过度结论分别报告，首答未决和未决中的残留值分开。

call、receiver、callee 和 return 分别按精确位置核对。多个实现对应的证据取位置集合去重。静态声明与实际目标不同、仅有部分证据、额外证据、无证据均另列。位置差异不会改写数值判定。withRuntimePositions 要求精确值、完整元数据、精确选区、调用、全部实际方法及返回表达式位置。接收者使用和 storageType 不参与这项联合计分。

```sh
python -B -S -m evaluation.quality.receiver_joins
python -B -S -m unittest discover -s tests -p test_receiver_joins.py
python -B -m evaluation.quality.receiver_joins --engine "$DIGEST" --out forward.json
python -B -m evaluation.quality.receiver_joins --engine "$DIGEST" --reverse --out reverse.json
python -B -S -m evaluation.quality.receiver_joins --rescore forward.json
```

引擎摘要按同一评分器的 `engine_digest` 计算。复算支持 JSON 和无损 gzip。重采必须使用新文件名以保留首轮。
