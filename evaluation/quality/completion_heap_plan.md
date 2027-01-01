# Java 的退出方式与对象身份

给定方法和语句，观察每个能正常执行到该语句之后的布尔输入，以及两个局部引用在这些路径上的关系。需要区分异常抛出、捕获、提前退出、正常到达和求解预算耗尽。循环里的同一分配点可以产生多个实例。显式选择 `object_paths` 的 `scope="completion"`。约定为源码中的顺序执行、普通对象和可核实的 Java 内置语义，无外部异步异常。

[练习](completion_heap_cases.py)两组各 10 道常规题和 4 道保护题，按手写输入行、相等行和关系一起判定。开发期间复核过题卡，两组均视作回归，不能宣称盲测。保护题要保留未知。列出求解时间、错答、未知和保护失败。

[固定评分](completion_heap_study.py)沿用 [PointerBench](pointer_bench.md) 的 45 份输入和 33 个位置、74 对关系，以及[上一次合并](member_heap.md)的 61 对已判和 13 对未知。单列本次独立结果、各步骤合并结果、冲突与退步。已检查过未判定材料的控制流形态，公开结果仍为回归。正常执行根本没有到达选区时，别名和分离都仍记未知，不能据此减少 74 的分母。其余 46 对适用性不变。模型不能读取题号、标签或特定路径。

参考 [Java SE 21 语句和非正常完成](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.20.2)、[字段访问](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.11.1) 和 [Integer 的标准转换](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Integer.html#parseInt(java.lang.String,int))。
