# 调用和聚合表达式中的局部读取

这项评测扩展了[初始化查询](initialization.md)支持的表达式范围。查询的前提是执行到所选的局部读取。它描述该绑定在读取前的状态，不保证运行时一定读到这个位置。

以 `panel.draw(measure(), pad)` 为例，`measure()` 可能抛出异常。如果执行到 `pad`，就可以查询它的初始化状态。换成 `panel?.draw(pad)` 后，即使整条语句正常结束，也可能跳过实参，当前分析保留 `unknown`。若前一局部读取本身可能因缺少绑定或初始化而失败，同一指令中后续读取也保留 `unknown`。对 `width = draw(pad)`，只有正常完成赋值的路径才会得到新写入。未建模的异常合流不会据此证明初始化。

## 求值位置

- Python 覆盖普通调用的函数表达式、位置参数和关键字值，以及属性基对象、索引、切片、集合元素和字典键值。普通属性或下标赋值按[右值先于目标](https://docs.python.org/3/reference/expressions.html#evaluation-order)处理，增量赋值先读取目标。[调用](https://docs.python.org/3/reference/expressions.html#calls)中的关键字名不构成局部读取。[生成器](https://docs.python.org/3/reference/expressions.html#generator-expressions)保留未知。
- Java 覆盖方法接收者、普通实参、构造参数、字段基对象、数组元素及维度。依据 [JLS §15.7.4](https://docs.oracle.com/javase/specs/jls/se25/html/jls-15.html#jls-15.7.4)，前一个参数异常完成会阻止后续参数的求值。方法名和字段名不当作同名局部变量。
- ECMAScript 覆盖[常规调用参数](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-argument-lists-runtime-semantics-argumentlistevaluation)、被调用对象、索引、数组与对象字面量，包括简写属性和计算键。还需向前检查接收者或函数链上的[可选链标记](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-optional-chains)，包括语法树中的匿名标记。TypeScript、TSX 和 ArkTS 只沿用这部分运行时模型。

展开参数、条件分支、短路右侧、装饰器、默认参数、捕获、未求值操作数及未建模形态继续保留未知。没有新增跨函数展开、调用成功假设或通用物件别名推断。评测只解析自造源码，不构建、不执行片段。

## 预先固定的输入

[生成器](eager_reads.py)在修改分析器前固定了 120 个 ASCII 片段和每个片段的一个 `@pad` 位置。解析前移除该位置的标记。按语言、角色、标记源码和手工标签组成的 JSON 行计算 SHA-256，得到 `c0bd7ab8b7c244f887a5e76a7a77bc4b0cb8b04d6157396aeef2286fb4bdca0d`。

- 可判定分母为 90。三种语言、八种表达式位置和三种初始状态组成 72 项，另有 12 个语言专属位置及 6 个调用结果或属性写入位置。逐项核对读取偏移、状态、来源集合、是否明确赋值和是否已初始化。
- 保护分母为 30。Python 10 项、Java 6 项、JavaScript 12 项，C 与 C++ 各 1 项。要求保留带原因的未知。两组都核对同一快照重复查询是否一致。

| 可判定位置 | 数量 | 初版正确 | 增强后正确 |
| --- | ---: | ---: | ---: |
| Python | 32 | 0 | 32 |
| Java | 28 | 0 | 28 |
| JavaScript | 30 | 1 | 30 |
| 合计 | 90 | 1 | 90 |

初版其余 89 项为未知。两版的 30 项保护都通过，均无确定误判或复查差异。原有 72 项[独立初始化样例](initialization.py)的结果没有变化。这组定向开发样例集中在初版不支持的语法，覆盖率不能外推到实际项目。

## 成本与复现

每个片段新建一个 `Inspector`，对同一位置做两次公开查询。七轮交替运行初版和增强版，每次使用独立进程。下表计时是每轮 120 项合计时间的中位数，排除了实例创建、序列化和计分。字节数仅统计第一次查询中 `initialization` 事实的紧凑 JSON。

| 指标 | 初版 | 增强后 |
| --- | ---: | ---: |
| 首次查询合计 | 44.86 ms | 47.46 ms |
| 同快照复查合计 | 2.77 ms | 2.75 ms |
| 事实总字节 | 56,344 | 53,503 |
| 单项最大字节 | 494 | 490 |
| 读取记录 | 111 | 111 |
| 候选定义链接 | 119 | 119 |

首次查询多用约 2.6 毫秒。返回结构和候选链接保持不变，部分未知原因被具体状态替代。每次向上检查或核对相邻调用链最多 32 层，父节点超过 16 个子节点时保留未知。仍按声明缓存结果，沿用每个声明 16,384 个传播工作单位的上限。

在包含初版 `jstring/initialization.py` 的独立副本中运行第一条命令。初版模块 SHA-256 为 `470a8d68e96f0716c7ecb74c881c36b82420c06abe7aee79953366b193531ca8`。`--baseline` 只允许可判定位置返回未知，版本由运行目录决定。其余命令在增强版仓库根目录运行。

```sh
python -B -m evaluation.quality.eager_reads --baseline
python -B -m evaluation.quality.eager_reads
python -B -m evaluation.quality.initialization
python -B -m unittest -q tests.test_ir tests.test_reaching tests.test_initialization tests.test_eager_reads
```
