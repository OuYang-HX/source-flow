# 四种过程语法的调用实参来源

## 首测前登记

只使用手写绘图计数的短文本。C、C++、Go、Rust 分别使用 .c、.cpp、.go 和 .rs 后缀。所有位置均在明确提供的内存快照中，不运行、编译或导入课堂代码。未提供的函数只表示快照的开放边界。实验不涉及指针或内存行为。

每个快照只选一个位置。按手写路径，从形参声明或局部读点向上游逐跳给出全部书面来路和末端。模板内嵌标记支持嵌套，独立计算文件名、从 1 开始的行号与 UTF-8 半开字节区间。生成器和评分器均不需要分析器。计数只表示这组模板的复现结果，跨语法投影不作为独立抽样。

|开发语法|快照|预期完整|开放|不支持选择|深度压力|路径与叶子|不同路径前缀|不同形实边|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|C|17|9|6|1|1|23|35|23|
|C++|17|9|6|1|1|23|35|23|
|Go|16|8|6|1|1|21|32|22|
|Rust|16|8|6|1|1|21|32|22|
|合计|66|34|24|4|4|88|134|90|

开发组含直接参数、第二位置、同值异址、多调用者、局部与形参覆盖、条件写入、通过局部赋值转交、加法拆分、无调用者、已解析或未解析的调用结果、递归、未支持的乘法、非读点和深度压力。C 与 C++ 另含条件式结果臂。两组按语义家族划分，未重复使用家族或整个源码快照。开发组和留出组预先独立固定，留出文本与标签单独封存，候选冻结并获准后方可使用。仅公开开发生成器。清单摘要按 rows 列表、UTF-8、排序键、紧凑分隔符及保留非 ASCII 的 JSON 计算。

* 开发清单为 `e5762895df607880805c573b8b850428176be1e1459bbcb6f990ff57deb393c1`。
* 留出清单承诺为 `33865463f18479e4a16824d31c5d314b5dfe47e23175f289834107471a461f01`。
* 基线引擎为 `4a3c64a7d323eeed47547900c58809b18fda587cbcd720a7ec2655539b8811ee`。它已含尚未发布的六语法 argument_sources。

## 位置与判定

调用 `Inspector(sources).at(file,start,end,facts=key)["facts"][key]`，先核对外层选区。单独查询 `callers` 和 `argument_sources`。两次查询采用不同的 Inspector，避免借用另一项预热的局部图或反向索引。

* `parameter-argument` 记录完整调用、形参名、实参表达式与从 0 起的形参索引。形参读直接接入对应声明。已被重赋覆盖的旧值不进入该读点。
* `copy` 记录读、到达的写名和右侧表达式。若结构上存在多个可能写入，逐条登记。加法的 `operand` 和结果臂的 `alternative` 都记录父表达式与索引，前者始终保持路径不完整。这里不判断算式的值或选择分支是否可行。
* `literal` 记录词法种类和位置。`opaque-call` 停在调用结果，并检查 `resolution`，已绑定时核对完整目标函数位置。不给调用实参加上返回值含义。开放形参、递归和未知表达式分别要求 `open-parameter`、`cycle` 与 `unknown` 的确切位置。未支持的选择要求无路径且保持未完成。
* 路径按多重集合比较，内部步骤有序，叶子保留次数。另计每条路径的所有非空前缀，公用前缀仅计一次。共同的去重形实边仅比较调用者文件、调用和实参区间、被调文件、形参区间与位置索引。旧 callers 只比较这一项，不把它的完成标志与逐路径协议等同。
* 检查路径和总体的 `complete`、理由有无、`scope`、`indexUsed`、`unresolvedSites` 和 `truncated`。非空理由需是文本，不按措辞评判。没有索引时未决点数为 null。只统计显式快照可解析的结构关系，不推断完整调用者全集。
* 深度压力组同时有一条直接路径及一条七跳路径。默认上限六跳，要求非空正确真子集、无额外路径、显式未完成和截断。所有未交付路径、边及前缀仍计入缺失。普通题要求精确集合。任何异常、无法对齐、过强、无回答、截断和额外路径均保留在原分母内。

## 离线复验

```sh
python -B -m unittest discover -s tests -p test_native_sources.py
python -B -m evaluation.quality.native_sources freeze --out dev.json
python -B -m evaluation.quality.native_sources callers --baseline --out old-callers.json
python -B -m evaluation.quality.native_sources argument_sources --baseline --out old-sources.json
python -B -m evaluation.quality.native_sources argument_sources --out candidate.json
python -B -m evaluation.quality.native_sources argument_sources --reverse --out candidate-reverse.json
```

`--baseline` 只允许在冻结原引擎副本上运行。另存逆序记录，按原编号复排再比较回答摘要。首次计时包含快照构建，原位再查询一次，纳秒按最近秩报告 p50、p95。时间独立于判定和回答摘要。文件以排他创建模式输出。默认仅访问开发数据，`--holdout` 只能显式传入解封后且摘要相符的清单。
## 开发组旧版观测

首测使用单个 Linux 核心。评分器文件 SHA-256 为 `ca2fb31cddc4ff63bc42623a0a5938fd2becafb51885c4e58d13caf4dc82988b`，生成的开发清单文件 SHA-256 为 `b410fcb0d47207d937eb9b2fba7fc7bd26c3228d7e0bd50eaba310ed1d3c07c8`。文件另含汇总和缩进，因此与仅按 rows 计算的摘要不同。

|旧版查询|对齐|有边或路径|自报完成|共同边|冷 p50 / p95（微秒）|重查 p50 / p95（微秒）|
|---|---:|---:|---:|---:|---:|---:|
|callers|66|50|44|90/90|353 / 1,355|21 / 43|
|argument_sources|66|0|0|0/90|70 / 528|13 / 19|

旧 callers 的边集合在全部快照相符，含没有形实边的 16 个位置，未多报。旧 argument_sources 尚未接纳四种语法，88 条路径、88 个末端和 134 个前缀均未交付。34 个要求完整的快照未回答，另外 28 个的开放或截断边界不符，4 个非读点保留未决。没有将未决速度当作完整分析成本。

两项查询分别按原序和逆序运行，逐位置重复查询后结果不变。按原编号还原的响应和评分摘要在 callers 下为 `7cc2b71f254d4a64bc5cdc28c4979c7f354105986b6ed27a3bfbc65d84102fad`，argument_sources 下为 `339fd09d3178b2865af0a0192eeba1545fa0d71b20afa7db7ab9cbe5762ef48c`。本轮没有对留出组运行引擎。
