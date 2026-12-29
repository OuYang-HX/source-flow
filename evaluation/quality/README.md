# 0.13 专项分析与评测

[0.19 的五组公开质量测试与局部控制流对照](selected.md)和[累计矩阵](results/selected/overview.csv)单独列出。离线运行 `python -m evaluation.quality.catalog 696 go` 可查看一个限定问题及其证据。下文保留原始协议。

0.16 的[局部存储和求值时序](lexical.md)包含独立留出组的首次结果、修复后回放、上游对照和[合并矩阵](results/lexical/overview.csv)。

后续的[调用方回溯、有限域、参数、数值和架构实验](advanced.md)及[跨函数上下文、增量复用和契约对照](contextual.md)单独记录。此处保留 0.13 的原始证据和失分。

在 ast-grep 已给出位置时，可以从该位置沿值的局部依赖反查。下面的示例从第 8 行的 `wide` 出发，找到第 4 行的赋值、这一行读取的 `base` 和第 3 行的初值。程序只解析显式输入文件。

```sh
python -B -m jstring inspect examples/analysis/Layout.java \
  --line 8 --column 16 --facts slice,initialization
```

单个读取的 `slice.roots` 指向 `uses` 中的读取编号，`uses[].definitions` 指向候选定义，`definitions[].inputUses` 再指向上游读取。合流可以有多个候选，回边可以形成环。编号只在同一函数和快照内有效。跨版本对照使用文件和 UTF-8 字节范围。选定的局部边已求完，不能推断参数来自哪里、运行时一定会读取，或可以自动免审。需要具体取值时单独请求 `state`。

## 能力与边界

| 查询 | 依据和验证 | 已知边界 |
|---|---|---|
| [slice](slice_oracle.md) | 在十种过程式语法的 196 个小函数上核对 1,110 个读点。用一跳定义代替完整闭包只能匹配 610 个，新查询匹配 1,110 个。检查 2,442 个应收和 5,840 个应排除的定义，均与独立手写边相符 | 只含显式局部数据依赖，不包含隐式控制依赖、对象内容或外部系统 |
| [initialization](initialization.md) | 按声明在控制流图上传播初始状态。72 个位置含 31 个已赋值、8 个语言初值、15 个混合、11 个未赋值及 7 个未知 | 有初值的语言不必先显式赋值。不能证明程序通过编译 |
| [obligations](read_paths.py) | 追踪一次写入在下一次覆盖或出口前是否会被读取。324 个路径题中 21 个必读、197 个可能读、106 个不读 | 语句图中的读取不意味着值有实际用途。见下文被否决的策略 |
| [relations](order_relations.md) | Java 差分约束的 1,306 次查询中，260 个真、260 个假、24 个路径已排空。其余 762 个有两种解，保留未知 | 结论以到达且正常求值为前提 |
| [conversions](numeric_conversions.md) | Java、Go、Rust 共 3,760 个有标注的显式整数转换。另有 11 个不适用对照 | 整数值改变可以符合设计意图。浮点、平台宽度等另行处理 |
| [identities](identity_paths.py) | Java、JS、TS、TSX、ArkTS、Python 各有相同的 144 个双分支题。每种 25 个相同、70 个可能相同、49 个分离。旧别名投影在其中 14 个分离题上只能确定可能相同 | 追踪各分支的局部引用，调用写入及对象内容仍查 `aliases` |
| [dependencies](dependency_graph.md) | 从给定快照的直接调用生成文件图，计算强连通分量。四种语言分别枚举 64 张图 | `subgraphComplete` 只针对解析到的子图，`complete` 保持假。横向层级由使用者给出 |

全部通过按需查询启用，默认检视集合不变。`--facts all` 保持常用的 16 项，`--facts full` 加上专项事实。对于整段函数，不适用的专项事实可以令报告不完整。原有 `reachability` 还会核对明确中断的语句，包含少量只能抛出且能解析到唯一目标的直接调用。无法确定、超预算或动态分派时不作该推断。

## 同一批语法位置，增加数据流

[事先约定](protocol.md) · [选择器和基线结果](results/initial/anchors.json) · [上游读点](results/initial/expanded.json) · [全部机器无关摘要](results/initial/summary.json)

| 教学任务 | 命中或送审的标注正例 | 命中或送审的标注反例 | 无正反标签的边界 |
|---|---:|---:|---|
| [返回语句中的标识符](results/initial/initialization.yml) | 17 / 22 | 40 / 43 | 7 个，6 个命中 |
| 同一位置查询初始化 | 17 / 22 | 0 / 43 | 6 个未知，1 个未命中 |
| 沿定义与使用边增查上游读取 | 22 / 22 | 0 / 43 | 6 个未知，1 个未命中 |
| [显式整数转换](results/initial/conversions.yml) | 1,020 / 1,020 | 2,740 / 2,740 | 11 个，10 个命中 |
| 同一位置查询是否保值 | 1,020 / 1,020 | 0 / 2,740 | 10 个未知，1 个未命中 |

前五个漏报被观察过，读取任务属于开发集。追溯增加 11 个位置，其中 5 个新送审。2 个起点没有完整切片，仍保留原决定。展开后另有 12 个无对应标注的位置，转换另有 442 个。不能据上述表格断言所有多余位置都已消失。输入、选择器、传输标记和命中位置的摘要均可核对。

[事实对照表](results/initial/quality13-facts.csv)只纳入有正反两种见证的语言。按现行编号取并集，原[85 个有练习的编号](../cwe/catalog.md)之外添加 7 个编号、27 个语言组合，合计 92 / 957。尚有 865 个编号没有相应练习。转换方向 195、196 复用 681 的部分输入。456 的自动局部变量视角和 457 的读取视角复用部分样例。Go 只有 9 个反例，纳入总表而不单列为双侧验证。1047 和 1054 使用同一批模块图。没有沿 CWE 的父子关系扩充数量，也没有将这些结果加入 6 类 Java 计分。

## 外部语料与失败的策略

- **[Juliet Java 局部写入](results/initial/write-trial.json)**。对全部 218 个用例、250 个文件和 1,156 个位置重放。其中有正反配对的 214 个用例，原语法命中 152 个正例，另有 62 个未命中。只要可能读取就移出会再丢 24 个正例。即便要求所有路径都先读取，也会再丢 4 个，仅余 148 个。反例仍送审 492 / 494。两种免审策略均未启用。
- **[PointerBench](pointer_bench.md)**。45 个文件中的 120 条关系，46 条不适用。余下 74 对里原别名可回答 18 对，合并局部身份后可回答 22 对，另有 52 对未知。11 个肯定和 11 个分离均与标注一致。语料已用于开发。
- **[Pylint W0101](python_corpus.md)**。已证明不可达的位置从 4 / 12 增至 5 / 12。35 个静默位置中另有 2 个给出了不可达结论。**[ESLint no-unreachable](ecma_corpus.md)** 在有作用域的函数题中从 18 / 22 增至 20 / 22。16 个静默函数没有多报不可达。直接调用扩展在两组上都未带来额外命中。静默项缺少独立真值。
- **[Pylint E0601 与 E0606](unbound_corpus.md)**。冻结的 90 个警告中，原到达定义与 33 个一致，1 个相反，38 个未知，18 个无对应位置。初版初始化查询与 5 个一致，85 个未知。127 个静默处，原查询另报 17 个，初始化另报 1 个。新能力更保守，不能替换旧事实或把未知当成通过。

### 普通实参、索引和字面量中的读取

[第二轮](eager_reads.md)在入口、接收者、索引等求值位置补充局部读取的证据。120 个新片段内，90 个有确定答案的位置从 1 个答对增至 90 个，30 个边界都保留未知。在原有 72 个样例上结果不变。

把[初版](https://github.com/OuYang-HX/source-flow/tree/4b70df7756edb6f17a5ce40ac67a6af3e7ec8dbf)和本轮重放输出按 Pylint 原始位置[逐项配对](pairs.py)。原 5 个命中全部保留，另 4 个未知变成命中，剩余 81 个警告未知。127 个静默位置中，3 个未知变为提示，8 个未知变为明确静默。现在额外提示 4 个、静默 11 个、未知 112 个。两个语料的结果差距很大。不得将缺乏答案的 81 个位置计作正确，也不能根据这组数据替换 `reaching`。

```sh
python -B -m evaluation.quality.pairs dist/quality-initial dist/quality
python -B -m evaluation.quality.pairs dist/quality-initial dist/quality --fact reaching
```

## 性能和复现

[24 轮计时原始数据](results/initial/perf-quality13a.json)来自同一台 Linux x86-64 设备。基线 `releasecwe` 为 [934f109](https://github.com/OuYang-HX/source-flow/tree/934f109b1710ec2499747fef1bce2d1ed401f006)，`quality13a` 为[初版摘要](results/initial/summary.json)记录的引擎。每版 8 个独立进程，逐对交换次序，每进程预热一次后测 3 次。用换算前的返回值摘要检查两版结果相同。

| 负载 | 基线中位 / p95，毫秒 | 初版中位 / p95，毫秒 |
|---|---:|---:|
| 150 文件 300 个 `state,constraints` 首查 | 146.242 / 163.350 | 144.586 / 165.108 |
| 同快照复查 | 10.449 / 13.227 | 10.471 / 11.874 |
| 同批 `reachability` 首查 | 129.734 / 150.287 | 129.461 / 134.670 |
| 同快照复查 | 5.323 / 6.984 | 5.355 / 6.668 |
| 100 函数改一处的状态检视 | 21.892 / 26.606 | 21.990 / 26.297 |

首查中位数接近，个别尾部或复查略慢。这里没有同时请求所有专项能力，也未计入外部扫描器耗时。专项计时见各自说明。复现需要两个受信任的 Source Flow 源码目录和同一套 Python 依赖。

```sh
python -B -m evaluation.quality.benchmark ../source-flow-base . > timings.json
python -B -m evaluation.quality.replay --out dist/quality-local
python -B -m evaluation.quality.evidence evaluation/quality/results/initial --out dist/initial-facts.csv
```

完整重放时按上文外部语料各自的固定版本和相对路径放入 `python`、`ecma`、`unbound` 和 `pointer` 四个子目录。`python` 放两个原文件，`ecma` 放原测试文件，`unbound` 放夹具目录中的配对文件，`pointer` 保持上游的 `src` 路径。[SARD #111](https://samate.nist.gov/SARD/test-suites/111) 提供原始 Java 压缩包。只读取教学源码，不编译或执行。使用新的空输出目录并预装 ast-grep 0.51.4。

```sh
python -B -m evaluation.quality.replay --out dist/quality \
  --fixtures "$FIXTURES" --ast-grep "$AST_GREP" --juliet "$JULIET_JAVA_ZIP"
python -B -m evaluation.quality.evidence dist/quality --out dist/facts.csv
```

重放生成的 `measurements.json` 单独保存时间，`summary.json` 保存当前引擎与各项证据的摘要。历史数据不会被重写。
