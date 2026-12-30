# 同一谓词在不同有限输入域中的位置与见证

## 独立预登记

只使用中性的颜色、坐标和尺寸表达式。课堂文本不编译、不执行、不导入。SQL 仅作语法文本处理，不使用数据库或实际表。清单和手工数学标签均在接触待测引擎前固定。评分器和模拟单测仅依赖 Python 标准库。输入内容及坐标均来自独立构造的文本，未取用引擎实现、测试或其他题库。

|面板|源码快照|查询契约|确定表|语义未决保护|无效输入或预算保护|确定表中的坐标|
|---|---:|---:|---:|---:|---:|---:|
|portable|148|414|308|66|40|5,516|
|sql|37|78|62|10|6|650|

按语法与领域分别报告。多个契约可复用完全相同的源码，10 种语法也共用一部分数学关系，快照、契约与坐标数不能当成同一种独立样本。每个面板的确定表都包含恒真、恒假和混合结果，SQL 另有 8 个总为逻辑 UNKNOWN 的表。标签不是按分析结果筛选产生的。

- [过程语言清单](predicate_transfer_portable.json) SHA-256 为 `21745602d5250e1bcdf934f6b389c1a870dbcfb4d6ab1deb89e8115096a525dd`。
- [SQL 清单](predicate_transfer_sql.json) SHA-256 为 `b799fc7cbdb82f1a459c8b507125e8f676dfebaa973732ae57fcfd2a35af54a2`。
- 两者均为 UTF-8、键排序、紧凑分隔符和无尾换行的 JSON 数组。每项记录文件、源码、整段选区、语言、家族以及一个或多个显式契约。输入假设、预期、标识符位置均不依赖引擎反馈。

## 数学模型

过程语言组选择完整的单个普通函数。按形参声明次序给出 1 至 4 个整数闭区间。显式布尔参数用 0 和 1 表示，其他参数即使用同样两个端点也保留整数含义。Java、C、C++、Go、Rust、Python、JavaScript、TypeScript、TSX、ArkTS 的整数工作范围沿用接口说明。C 与 C++ 取 ±32,767 以内，其余取 ±2,147,483,647 以内。假设标准基本类型和语法，调用者只传入指定范围值。

为每个语法族单独书写函数文本，再用整数关系、符号分类、代数等式和阈值手工推导参照函数。例子包括把两个差值条件改写为一个正距离集合，以及按 x 的符号和开关值划分半轴。逐点枚举只在这些手写数学定义上进行，未解释、求值或调用被测文本。动态乘法在短路未选中时不要求它落在范围内，选择后任一点越界则整组退让。即使被短路，未绑定名称、超出工作范围的常量算术仍不能据此通过。静态拒答的部分是本接口工作范围，不表示所有语言都会拒绝该表达式。

语言差异参照 [C11 §6.5.13](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)、[C++ 逻辑与](https://eel.is/c++draft/expr.log.and)、[Python 布尔运算](https://docs.python.org/3/reference/expressions.html#boolean-operations) 和 [ECMAScript 二元逻辑运算](https://tc39.es/ecma262/multipage/ecmascript-language-expressions.html#sec-binary-logical-operators)。C 和 C++ 逻辑上下文按零与非零判断整数，负数同样可以为真。Python 和 JavaScript 的 and 或 && 可能返回原操作数，本接口只接受能证实布尔结果的子集。除法未列入此工作范围，负数除法只作保守对照。

SQL 面板假设 PostgreSQL 18、UTF-8、内建可空 int4、普通布尔运算、transform_null_equals 关闭。选择单表查询的完整 WHERE、完整谓词或无 WHERE 时唯一布尔投影。每个参与列用一次准确的标识符锚定。按提交的列次序及值列表次序取笛卡尔积，最后一个轴最快变化。NULL 保持在提交位置，重复读取同一列共享同一坐标。混合大小写、引号、重复列引用和重排均按明确列身份处理。

以 [三值表](https://www.postgresql.org/docs/18/functions-logical.html)、[空值比较](https://www.postgresql.org/docs/18/functions-comparison.html) 和 [成员关系](https://www.postgresql.org/docs/18/functions-comparisons.html) 为依据，单独列出 3×3 的与、或和非运算关系。普通比较遇到 NULL 产生 UNKNOWN，两个边界比较的合取给出 BETWEEN，逐个相等比较的析取给出 IN，最后才取反。无论判断过程如何，SQL 不假定从左至右执行或靠短路忽略不支持的操作。[WHERE](https://www.postgresql.org/docs/18/queries-table-expressions.html#QUERIES-WHERE) 只保留 TRUE。没有结果的见证是 null，包含一个空值的见证是 [null]。

## 计分

每个源码快照新建一个 Inspector，通过 `assess(file,start,end,fact=...,contract=...)` 在同一个选区依次变更契约。过程语言使用 `predicate_table`，SQL 使用 `sql_predicate`。每个契约立即复查，试完其他契约后再回查旧契约和原始返回容器。反向运行同时反转快照及每个快照内的契约次序。正反结果按原编号还原，时间独立保存。

1. 完整项须匹配外层文件、从 1 起的行号和 UTF-8 半开字节区间，形参名或指定列名位置、索引、类型、区间或有序值列均需逐项一致。对应位置不能替换为同名的其他出现。
2. 要求 complete、status、verdict、reasons、inputs 及各结果的计数、位串与首个完整见证。每个点恰有一位为 1。SQL 另核对 unknownBits、unknownWitness 和 passed，投影的 passed 应为 null。首个见证按提交的域顺序选取，不以数值大小重排 SQL 轴。
3. 位串长度及选区均有效时，把最小反例定义为第一个不同的坐标索引，报告完整坐标、预期和实际结果。若只缺位置证据、总数或首个见证，则严格不符但不杜撰反例。确定位数、错误位数、没有可核位串的点数分别保留。
4. 未决要求 complete 为假、非空理由、空轴证据、状态和判词均 unknown，不能残留计数、输入点数、见证或位串。未决保护使用 withheld，非法域或超限契约若由公开入口直接抛出 ValueError 则单独记 requestRejected。在其他位置抛错一律单计。预算内上限为 256 点，SQL 的显式成员列表另核对 64 项边界。
5. 预登记的每一项都保留，未决、错位、错误确定、异常和复查变化不从分母中移除。变更契约或返回容器检测另存 changes。计时按首个快照查询、后续契约首查和同点复查分别取最近秩 p50、p95，不据此推导任意程序性能。

## 离线运行

```sh
python -B -m unittest discover -s tests -p test_predicate_transfer.py
python -B -m evaluation.quality.predicate_transfer
python -B -m evaluation.quality.predicate_transfer --panel portable --engine "$DIGEST" --out portable.json
python -B -m evaluation.quality.predicate_transfer --panel sql --engine "$DIGEST" --out sql.json
python -B -m evaluation.quality.predicate_transfer --rescore sql.json
```

测量前复核引擎摘要，输出文件独占创建。反序添加 `--reverse` 并更换输出名。离线重算接受原始 JSON 及其无损 gzip 文件。
