# Java 数值返回表达式的独立位置验收

## 范围

以小型画板与计数文本为输入。所有题均为手工独立留出，从未将课堂代码送入 Java 编译器或运行时。闭合题以正常进入选定静态调用的所在方法为条件。参数是基本类型，方法无副作用。除声明和标注位置外没有外部类路径。部分边界题有意缺失声明或无法适用。本评测只检验选区的数值与语法证据，不判断整个编译单元能否编译。一个不适用的兄弟调用不会改变另一个独立方法中的有效调用。无正常完成结果的递归不作数值推断。

依据 [JLS §5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3)、[§15.12](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12) 和 [§15.25](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.25) 手工判定参数转换、条件式静态类型和重载，整数常量在普通方法调用中不获得赋值上下文才有的隐式窄化。按 [§15.7](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.7) 和 [§14.17](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.17) 分别登记求值步骤和实际返回表达式。结果由小整数手算和布尔真值表逐项确定，同一布尔形参的重复出现保持相关。非闭合调用不推断返回值。

## 人工标签

独立文本标记生成文件名、从 1 起的行号和 UTF-8 半开字节区间。调用是完整方法调用表达式，声明是完整方法声明，返回点是 return 后的整个表达式，保留书面外层括号，排除前后注释、空白、关键字和分号。返回调用时同一位置可同时承担 call 和 return。相同值的不同表达式均保留。同一位置在多条路径出现时以角色和位置去重。某个选区内共享声明的内层调用可能有多种可行返回点，取它们的并集。另选内层位置时重新按该位置本身所在方法的一般入口判断，不从外层查询传入参数。现有扁平证据不带中间值，也不表达单条边的精确上下文配对，故不声称已验证每条运行时调用轨迹。

* primary 登记选定调用、完整目标和可能到达的直接返回表达式。
* inner 登记对结果有数据依赖的内层调用、目标和返回点。
* decision 登记仅参与结果选择的调用。eager 登记已被求值但不贡献最终结果的调用。两者均单列，允许出现在值证据中。它们不能弥补漏掉的 primary 或 inner。
* allowed 限定保护题可能出现的合法静态痕迹。当签名或目标无法绑定时只允许调用点。对可解析但递归、值域未收窄或方法体开放的目标，合法位置不代表存在已证实的正常返回结果。

集合按 primary、inner、decision、eager、allowed 的优先级去除重复。所有证据只在同一个查询内部去重。不同位置查询共用字节范围时仍独立计分。

## 预登记分母与评分

45 个手写快照，共 110 个精确查询，97 个有确定值域，13 个保护题。单值 85 个，两值 11 个，三值 1 个。97 个定域查询合计 106 个直接返回点、43 个另计的内层返回点。仅用于分支选择和仅被求值的返回点各有 4 个。相同快照内的多位置查询有相关性，不作独立统计样本。同一项可以同时触发多种指标。

使用 `Inspector.at(file,start,end,facts="inferred_constraints")`。严格命中要求选区、文件、行号无误，complete 为真、无理由，整数返回类型与精确集合、区间均正确，包含所有 primary 和 inner 位置，且无未登记的 call、callee、return 位置。报告 narrower 区间时需要与手工值集逐值等价。finite 列表需去重并与区间一致。过宽、漏值、未决、结构异常分开。with-decisions 另要求 decision 齐全，all-evaluated 再要求 eager 齐全。超过可行集但属于同一声明中其他已标注返回点的证据记作 additional-return。错方法与错误区间另列。位置多给是严格不符，保守的候选集合过宽单列，不能据此称数值过窄。保护题必须未完成、有理由、无强数值和非许可位置。可合法保留的类型提示独立计数，不计作数值答案。

正序按清单顺序，逆序同时反转快照与同快照内的查询位置。每个快照只建一个 Inspector，每个位置立即再查，再于其他查询完成后复查。首答全部保留，变化和异常另存。异常不会从分母删除。首次查询包含快照构建，同快照后续首次查询另计，同位置重查另计。按最近秩给出耗时分位数。结果摘要基于题号映射，排除计时。

## 验证和重算

清单为 UTF-8、排序键、紧凑 JSON，文件不加尾换行。SHA-256 为 `8ab1ca067abd118cc24646a91149f980eab6a01a56fa5238215c78d3a0c6f802`。查询时必须显式指定待核引擎摘要。旧侧为 `b93c403522713bf1df3c4416c27c50ba79807edf4ca8316bc7d29eefe8c98e90`。基线和候选各自使用独立副本，先冻结双方引擎，再运行双向测量。输出文件拒绝覆盖。

```sh
python -B -m unittest discover -s tests -p test_return_evidence.py
python -B -m evaluation.quality.return_evidence
python -B -m evaluation.quality.return_evidence --engine "$DIGEST" --out first.json
python -B -m evaluation.quality.return_evidence --engine "$DIGEST" --reverse --out reverse.json
python -B -m evaluation.quality.return_evidence --rescore first.json
```
