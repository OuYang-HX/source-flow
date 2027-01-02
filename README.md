# source-flow 0.330.0

[![Tests](https://github.com/OuYang-HX/source-flow/actions/workflows/tests.yml/badge.svg)](https://github.com/OuYang-HX/source-flow/actions/workflows/tests.yml)

**Source Flow 是一个基于 Tree-sitter 的源码级代码检视与程序分析求解工具。** 项目目标是让检视工具能够围绕一段源码提问，得到有依据的答案，或了解哪些信息仍然缺失。只读取显式提供的 UTF-8 源码，无需构建、导入或运行目标项目，也无需数据库、JDK 或 CodeGraph 服务。

主要场景是 PR 增量检视。可以直接比较指定文件中的函数，在编辑器里按源码位置查询，或者沿用现有 ast-grep 规则，只求解命中位置关心的事实。输出中同时保留结论、源码位置和无法确认的原因，供人工或模型继续检视。

**已有 ast-grep 规则时**，可以[直接读命中记录并比较 PR](docs/pr-guide.zh.md)。用 `source-flow capabilities --fact argument_sources` 查看[支持的选项](evaluation/quality/capabilities.md)。单版用 `decide --ast-grep`，对比 Git 提交用 `review --capture` 或 `review --match`。显式契约在两侧分别绑定。依赖外部假设、未求解或无法确认的结果仍需复核。

| 要完成的工作 | 入口 |
| --- | --- |
| 用两条已有命中检视一个跨文件对象改动 | [Java PR 完整示例](docs/object-sharing.zh.md#只改辅助函数的-pr) |
| 从 `Canvas.emit($TITLE)` 自动倒查跨文件输入 | [运行 ast-grep 示例](docs/caller-components.zh.md#从带接收者的调用开始) |
| 用仓库中的四条命中跑通数据流 | [一分钟试用](#一分钟试用) |
| 比较两个提交并生成模型上下文 | [PR 增量检视](#pr-增量检视) · [按问题缩小队列](docs/review-queue.zh.md) |
| 查看相同输入在 PR 前后是否得到同样的文字、长度或格式 | [跨版观察](evaluation/quality/ribbon_pairs.md) |
| 为模型输出跨文件、逐跳的来源位置 | [来源路径](docs/origin-paths.zh.md) · [可空值见证](docs/optional-value.zh.md) |
| 从调用参数倒查值和依赖 | [实参追踪](docs/caller-components.zh.md) · [跨文件对象](#看一次跨文件的对象变化) |
| 复用相同基线或辅助文件的语法 | [滚动基线](docs/rolling-base.zh.md) · [公共声明](evaluation/quality/scoped_signatures.md) |
| 核对能力边界与实测结果 | [语言支持](#各语言支持范围) · [验证](#验证) · [已有证据和缺口](evaluation/quality/overview.md) |

## 一分钟试用

安装 Git 和 [uv](https://docs.astral.sh/uv/) 后，在终端执行以下命令。两个演示都只在内存中修改 Java 源码。无需安装 JDK、ast-grep 或 jq。

```sh
git clone https://github.com/OuYang-HX/source-flow.git
cd source-flow
uv sync --locked --python 3.12 --no-build --no-install-project
uv run --no-sync python -m examples.dataflow_review
uv run --no-sync python -m examples.program_facts
```

[第一个演示](examples/dataflow_review.py)复用仓库内的四条 ast-grep 匹配，修改无关局部量和另一个文件的辅助方法。两条记录保持不变，`mirrored` 受影响，`bounded` 只能得到 3 到 10 的区间。精简检视清单只保留后两条。

```sh
uv run --no-sync python -m jstring annotate --capture WIDTH --facts state,constraints \
  examples/dataflow/Panel.java examples/dataflow/Layout.java < examples/dataflow/matches.ndjson
```

[第二个演示](examples/program_facts.py)在内存中把 `base` 从 4 改为 6，推得 `wide` 为 12。报告保留已改的 `Layout.columns` 和引用了同名定义的 `Screen.gridWidth`，过滤未变的 `Screen.showLabel`。

单独查询[原文件中第 8 行的变量](examples/analysis/Layout.java#L8)，可以看到它的声明、读写位置和原值 8。

```sh
uv run --no-sync python -m jstring inspect examples/analysis/Layout.java \
  --line 8 --column 16 --facts symbols,value
```

上面的命令只安装锁定的二进制依赖，直接运行本仓库的 Python 源码。没有适配当前平台的依赖包时，`--no-build` 会终止安装。Apple Silicon macOS、Linux x86-64 和 Windows x64 随仓库提供 ArkTS 解析包，其他平台需自行提供兼容的 ArkTS wheel 才能处理 `.ets`。见 [解析器来源](vendor/README.md)。已安装命令行入口的用户也可直接用 `jstring` 代替 `uv run --no-sync python -m jstring`。

## PR 增量检视

模型只需要待审上下文时，使用 `--format context` 或 `--format context-pages`。Python 接口的 [`review(..., pending_only=True)`](evaluation/quality/pending.md) 会保留完整统计，按原顺序只返回待审记录，包含未决和无法配对的项。

`review --units` 会尝试复用未变函数。`--stats` 将实际求解、复用和缓存命中次数作为一行 JSON 写到标准错误。需要在多次运行之间保留部分无值事实时，可显式指定 `--cache-dir`。见[复用条件与缓存边界](evaluation/dataflow.md#增量复用)。在同一进程重复比较相同基线时，可显式传入 [`PreparedBase`](evaluation/review.md#多次比较同一个基线)。

直接使用两个本地提交和显式文件清单，默认比较结构、符号、控制流、变量活跃性和调用候选。无需生成任何匹配记录。

```sh
uv run --no-sync python -m jstring review --units --base HEAD~1 --head HEAD \
  --format context-pages -- examples/analysis/Layout.java examples/analysis/Screen.java
```

也可以先用已有的 ast-grep 规则选定位置，再比较这些位置在两个版本里的求值结果和依据。只有位置、作用域、已知候选集合及证据都对应得上，记录才会退出待复核清单。未知、证据不完整和无法配对的记录都会保留。可以把清单交给人工或大模型继续检视，工具本身不调用模型。

从仓库根目录执行[演示](examples/review.py)。它在内存中只改一个定义，调用方一行都不改。

```sh
uv run --no-sync python -m examples.review
```

在 16 条已有记录中，10 条事实未变，5 条仍然未知，1 条受影响。报告把变化定位到 [panel.py 第 5 行](examples/linked/py/panel.py#L5)，标题从「【今日简报】」变为「【明日简报】」。

要接入 Git，可以先用同一个提交做对照，确认 11 条稳定记录被排除，5 条未知仍在待复核清单里。

```sh
uv run --no-sync python -m jstring review --base HEAD --head HEAD \
  --after examples/linked/matches.ndjson --capture TITLE \
  --format context-pages examples/linked/*/*
```

默认先验证各页，再逐页写出。`--format context-pages --spool-pages` 允许较大输出暂存到系统临时目录，适合能接受本地临时文件的环境。

安装命令行入口后可用 `source-flow` 或 `jstring`。详见 [PR 接入、输出格式与性能](evaluation/review.md)。已有完整的基线记录时，可以[只扫描新版有变化的文件](docs/pr-guide.zh.md#新版只扫变动文件)，未改调用点仍会参与判定。范围由命中和显式文件清单共同决定，工具不会自动补齐清单之外的调用方。

## 看一次跨文件的对象变化

运行[Java 示例](examples/interproc_review.py)。示例在内存中改动 [Layout.choose](examples/interproc/Layout.java#L11)，让它在选中分支返回新对象。[Panel.preview](examples/interproc/Panel.java#L12) 的代码完全相同，`resize(shown)` 对 `original` 的影响却变了。

```sh
uv run --no-sync python -m examples.interproc_review
uv run --no-sync python -m jstring inspect examples/interproc/Panel.java \
  --line 16 --column 11 --unit --facts aliases --with-source examples/interproc/Layout.java
```

第一条命令同时展示数值求解、形参角色和两版检视。第二条查看原版本的完整别名证据。检视中能看到 `Panel.preview` 标为 `impacted`，而无关的 `Panel.columns` 仍为 `unchanged`。

## 按问题选择分析

**查看可复核的练习和缺口时**，用 [概览命令](evaluation/quality/overview.md) 按语法、所需证据和 CWE 编号查阅。只合并离线结果，不会启动扫描。教学计分、条件事实和语法对照分别统计。

**接在 CI 的扫描步骤后面时**，可用 [`--scan-receipt`](docs/scan-receipt.zh.md) 核对生产者声明的完成状态、选定文件全集和原始记录，避免把缺失的输出当成零命中。核对失败时不输出部分报告。

**从调用的某个实参倒查时**，可以选中[整个实参并追到调用方](docs/caller-components.zh.md)，同时保留同一次调用的参数组合。用 `--explain-differences` 给待审的前后版本标出一处差异。只看来源类别无法判断实际值或外部可控性。

**两边选区本身都改了**，可用 [`--pair-by-context`](docs/paired-positions.zh.md) 试着合并原本无法配对的记录。只有外围字节相同且语法位置能唯一对应时才配对，仍需复核。碰到无关的未解析调用，可在确认名称绑定假设后使用 [`resolution="direct-names"`](docs/paired-positions.zh.md)。Java、Python 小型布尔流程也可查看每个指定组件的第一条调用路径。

**判断其他调用是否可能改变当前读到的值时**，单文件 C++ 的少数直线程序可以显式选择[局部标量写入证明](docs/native-borrows.zh.md)。布尔条件可以从[形参或所读列取得输入顺序](docs/boolean-inputs.zh.md)，也可在 SQLite 无表查询中[核对某一结果列](docs/sql-columns.zh.md)。这些契约都沿用原有的 `decide` 和 `review` 入口。

**实参含计算或引用时**，用 [`operators="eager"`](docs/eager-operators.zh.md) 追溯算术的所有操作数。C++ 可以显式选用[标量引用分析](docs/scalar-aliases.zh.md)，识别共享写入和此前保存的副本。如果改写发生在此前调用的函数里，使用 [C++ 辅助函数分析](docs/scalar-calls.zh.md) 按引用与副本的实际绑定追踪。两版布尔表达式的真假计数相同，也可能在不同的输入上为真。用 [`--align-boolean-inputs`](docs/boolean-pair.zh.md) 查看变化行数。三项都按需开启。

**两版都能证明文本固定时**，内容仍可能变了。对布尔输入、局部字段别名和简单同文件辅助函数，可用 [`choices="composed-text"` 和 `--align-text-parameters`](docs/paired-text.zh.md) 按形参位置核对。结果区分文本变化与到达条件变化，只把行号或计数写入报告。

**先查看一个表达式的局部状态时**，建议用 `--facts state`。 它沿命中表达式的控制流前驱查找赋值、条件、直接调用和对象写入，输出可核对的证据。需要追问时加 `reaching` 查定义与使用，或加 `constraints` 查区间和空值。见[四条真实匹配的完整示例](evaluation/dataflow.md)和[适用边界](evaluation/dataflow.md#支持范围)。

**连续检视多个 PR 时**，用 [PreparedBase.updated](docs/rolling-base.zh.md) 复用未变的语法树，命中模式可以跳过函数清单。路径太多时，用 [review --files-from](docs/review-files.zh.md) 读取 JSON 路径数组。已知直接调用保留名称时，用 [callerIndex="by-name"](docs/named-callers.zh.md) 只绑定相关候选。见[适用范围和实测](evaluation/quality/canopy.md)。

**批量处理 ast-grep 记录时**，可以在同一个 Python 进程里为每个版本新建 `Inspector`，用 [`annotate` 接收 ast-grep 记录](evaluation/quality/batches.md)。100 个 Java 小文件合计约 51 KiB，200 个查询，从扫描到输出的中位耗时在两台 Linux 机器上为 140 和 266 毫秒，在 Windows 上为 274 毫秒。每批另起 Python 进程时分别为 278、486、811 毫秒。数据来自受控的双文件示例，未包含 Git 或模型耗时。

**文件多或命中密集时**，用 [`--java-index declarations` 和 `--window 256`](evaluation/quality/scaling.md) 按需扩展直接调用查询，逐行消费 NDJSON。窗口会重新分配局部分析预算。源码和语法树仍保存在内存中，能答出更多问题也会增加总耗时。

**每个位置要查的问题不同时**，可用 [`source-flow decide FILE...`](evaluation/quality/wire.md) 接收 NDJSON。每行指定文件、字节范围、事实和可选契约，逐行返回答案和处理状态。若匹配时的源码片段已过期，可通过 `text` 显式校验。生产者每发一条就等待答复时，用 [`--interactive`](evaluation/quality/line_plan.md) 逐条刷新。

## 程序分析能力

用 `source-flow inspect` 查询一个位置，用 `source-flow review --units` 比较两版函数。用 `--facts` 选择一项或用逗号分隔多项。详见[接口、分析边界和基准](evaluation/analysis.md)。

| 事实 | 可以问什么 | 支持范围 |
|---|---|---|
| `syntax` | 这段代码是什么结构？ | 语法节点、父节点和所属函数。SQL 另给出投影、关系、连接、分组、排序与子查询 |
| `symbols` | 这个局部名称在哪里声明、读取或改写？ | 形参、局部变量、词法范围、遮蔽和部分确定的初值 |
| `control` | 当前位置属于哪条分支？提前返回后还有哪些路径？ | 函数内控制流图、条件、循环、跳转、结构可达性、分支复杂度 |
| `flow` | 哪些变量的当前值在后续路径上还可能被读取？ | 按声明区分变量，迭代计算每个块的读取、写入、入口与出口活跃集 |
| `calls` | 当前函数调用了哪些名字？哪里出现了同名调用？ | 限显式文件，列出调用位置、参数个数、同名候选定义与引用。动态分派仍需复核 |
| `value` | 表达式或各个返回位置能求出哪些值？ | 布尔、整数、部分精确浮点、空值、数组与对象字面量、局部常量传播、有限字符串集合 |
| `interproc` | 已知实参时，多层辅助函数会算出什么？ | 直接调用、简单局部初值、条件选择、数值与布尔结果、调用和定义位置 |
| `parameters` | 没有具体实参时，哪些形参参与计算、控制分支或未被读取？ | 小型标量函数的形参角色，按调用位置重排实参，跨层保留声明证据 |
| `aliases` | 哪些名字指向同一对象？调用会修改谁？ | 语句后的对象关系、字段和下标、分支合并、引用参数的读写及返回关系、调用点映射 |
| `ir` | 一条语句包含哪些读、写、测试和返回操作？ | 复用原语法树与语句图，以声明区分局部槽位，保留操作的文件内坐标 |
| `reaching` | 一次读取可能来自哪些赋值？一次写入还会影响哪些读取？ | 到达定义、双向的定义使用关系、可能未赋值的路径 |
| `state` | 在这一行，表达式有哪些可能的值？ | 按需传播标量、字段、固定下标和部分库操作，按实际参数应用直接调用及写回 |
| `constraints` | 当前路径上整数的范围和空值情况怎样？ | 单侧和双侧整数区间、空值、提前返回后的条件收窄、循环扩大 |
| `reachability` | 条件收窄后还可能走到选中的语句块吗？ | [块级可达性](evaluation/dataflow.md#条件收窄后的可达性)、被排除的分支、求值记录及其来源。SQL 无过程式控制流图 |
| `dominance` | 哪些分支控制这一行？清理代码如何影响退出？ | 支配、后支配、控制依赖、多路分支与结构化异常处理 |
| `types` | 能从源码确认哪些类型？ | 声明和有限表达式类型、Java 精确重载与部分封闭实例调用 |
| `slice` | 这次读取沿局部定义回溯，会遇到哪些上游读取和形参？ | 函数内传递的定义和使用边，含合流与回边 |
| `initialization` | 读到的值已经初始化吗？ | 语言初值、局部赋值、未赋值与混合路径 |
| `obligations` | 这次写入后，在覆盖或离开前能确定会读吗？ | 语句图上所有路径、部分路径、没有路径与不确定 |
| `relations` | 前面的条件能证明两个整数之间的次序吗？ | Java 局部整数的差分约束，分开报告条件值和不可达 |
| `conversions` | 显式整数转换会改变哪些可能的值？ | Java、Go、Rust 已知位宽的整数，含有符号和无符号转换 |
| [`identities`](evaluation/quality/picks.md) | 分支合并后，两个局部引用还指向同一对象吗？ | 追踪分支中的局部引用关系，可选沿简单形参返回追到实参。仅适用于 Java、Python 和 JS 系四种语法 |
| `dependencies` | 哪些文件通过直接调用形成环？ | 已解析调用图的强连通分量，可另外提供显式分层契约 |
| [`call_contexts`](evaluation/quality/context.md) | 指定入口能否经直接调用到达目标，能否共享或重入？ | 限快照内的声明路径 |
| [`argument_language`](evaluation/quality/open_words.md) | 在任意长度的输入下，文本能否满足指定性质？只改[指定入口参数](evaluation/quality/word_slots.md)能否改变结果或[原文](evaluation/quality/exact_words.md)？ | 十种过程语法，支持单个实参或整组顺序拼接，重复读取共享同一输入，七种支持[局部分支](evaluation/quality/guard_words.md) |
| [`argument_relation`](evaluation/quality/joint.md) | 下标、区间、容量或[联合不等式](evaluation/quality/inequalities.md)是否可能超出约定？ | 十种过程语法，实参共享形参和调用组合，支持直接调用、局部返回和[乘积](evaluation/quality/product_ranges.md) |
| [`handle_state`](evaluation/quality/handle.md) | 副本是否仍有效？是否已清理、正确归还或超过[峰值用量](evaluation/quality/disposition.md)？ | 十种过程语法，显式标记、同文件直接调用、[条件分支](evaluation/quality/branch_inventory.md)、[派生视图](evaluation/quality/view_frames.md)和[批量撤回](evaluation/quality/view_obligations.md) |
| [`argument_policy`](evaluation/quality/channel_map.md) | 每个输出分别引用了哪些未经许可的入口位？ | 传入一个或两个逐项许可向量，检查双方约束，复用多根依赖图 |
| [`argument_dependency`](evaluation/quality/entry_slots.md) | 只追调用中的几个实参，它们分别依赖指定入口的哪些形参？ | 十种过程语法，按直接调用、局部赋值与返回值倒查 |
| [`input_influence`](docs/input-influence.zh.md) | 只改变指定的一组输入，能否改变选区的值或到达条件？ | 过程布尔、SQL 三值逻辑和有限文本分支 |
| [`text_structure`](evaluation/quality/structure.md) | 拼接后的一个字段会被解释成多个吗？ | 七种语法，显式给出引用和转义等格式规则 |
| [`text_shape`](evaluation/quality/sigil.md) | 哪些布尔输入会让文本的指定部分出现某个符号？ | 七种语法，保留分支组合和未到达的行 |
| [`callers`](evaluation/quality/caller_oracle.md) | 读点依赖的形参来自哪些调用、哪些实参？ | 按快照中的直接调用向上追溯，支持重排、改名和部分跨文件调用。未解析的边界单列 |
| [`contexts`](evaluation/quality/contextual.md) | 同一读点在各条直接调用链上分别取什么值？ | 分开求解成组实参、调用方的局部计算和短路分支。整数与布尔子集，保留未闭合的边界 |
| [`uses`](evaluation/quality/uses.md) | 局部写入完成后，是否必定在覆盖或退出前被读取？ | Java、[JS、TS、TSX 和 ArkTS](evaluation/quality/ecma_writes.md) 的直接局部访问，按操作数顺序记录首读、覆盖、退出和循环 |
| [`use_paths`](evaluation/quality/repeated_guards.md) | 更完整的控制流下还能知道哪些首读？ | Java 重复条件按布尔赋值分组。[JS 家族](evaluation/quality/ecma_effects_oracle.md) 扩展到解构、局部异常、成员访问、调用和循环，单列假设 |
| [`truth`](evaluation/quality/lexical.md) | 选中的表达式在正常求值时能确定真假吗？ | Python 与 ECMAScript 子集。处理短路、词法绑定、别名写入和有限闭包，保留正常完成前提。Java 的封闭表达式可显式使用 [`model="java32"`](evaluation/quality/umber.md)，含 32 位整数及字符串长度，不推断路径可达性 |
| [`declared_truth`](evaluation/quality/structural.md) | 严格 TypeScript 的类型信息是否足以判断条件？ | 保留可选参数和空值，尝试擦除类型再算一次。条件依赖声明时继续送审 |
| [`array_ownership`](evaluation/quality/array_ownership.md) | Java 原始类型数组返回或写入后仍共享存储吗？ | 区分同一对象、不同对象与完整独立副本 |
| [`invocations`、`path_counts`、`boxing`](evaluation/quality/structural.md) | 调用频率、无环路径和隐式转换各有多少？ | 计量和上限分开提供。调用次数可为区间，结构路径不保证可行 |
| [`number_formats`、`data_models`](evaluation/quality/structural.md) | 改变数字格式或机器表示后结果会变化吗？ | 指定进制、字节序或 C/C++ 数据模型 |
| [其他局部事实与显式约定](evaluation/quality/structural.md) | 哪些结果被丢弃？声明、字段图和记录比较符合约定吗？ | 用 `Inspector.assess` 或 `inspect --contract` 指定单次要求 |
| [`text_units`](evaluation/quality/units_of_text.md) | 这个长度是字节数、UTF-16 单元数还是 Unicode 标量数？ | 十种语法的有限直接长度和短文本，可另给所需单位。[C23 与 C++23 的限定形式](evaluation/quality/portable_text.md) |
| [`extensions`](evaluation/quality/extension_oracle.md) | 显式整数加宽实际填了哪些位？ | Java、Go、Rust、[C 和 C++](evaluation/quality/portable_extensions.md) 的已知位宽。可给出要求的补零或符号扩展方式 |
| [`argument_origins`](evaluation/quality/portable.md) | 每个实参从哪个声明或常量传来？ | Java、C、[Go 和 Rust](evaluation/quality/positional_origins.md) 的直接调用。Go 支持同一包内已提供的多个文件。按目标形参位置提供约定后，区分顺序交换、超额重复和其他替换 |
| [`binding_paths`](evaluation/quality/binding_paths.md) | 到达这个 Python 读取位置的执行分支里，哪些给局部名赋过值？ | 单函数，区分已赋值、缺失、两者都有和未知 |
| [`event_order`](evaluation/quality/event_order.md) | 到达一个语句时，另一个语句是否已经执行？ | 十种过程语法的普通语句路径，含 [Rust 的限定子集](evaluation/quality/rust_events.md)。指定前序位置，区分首次与再次到达。[批内复用与错误分类](evaluation/quality/hue.md)保留每个请求的独立校验 |
| [`comparands`](jstring/comparands.py) | 比较两侧的语法结构是否相同？ | 十一种语法，保留操作数位置，不推导值、纯度或真假 |
| [`sql_output_segments`](evaluation/quality/projection_segments.md) | 无别名表达式、星号和合并列分别来自哪里？ | 保留未知宽度，支持显式 [PostgreSQL 列绑定](evaluation/quality/postgres_bindings.md) |
| [`sql_lineage`](evaluation/quality/public_lineage.md) | 这条 SELECT 或 INSERT SELECT 的每个输出读了哪些列？ | SQL 按位置绑定 CTE、派生表、限定 JOIN 与 UNION，不查询数据库 |
| [`sql_projection`](evaluation/quality/sql_projection.md) | 这个排序或分组引用对应哪一个投影项？ | PostgreSQL 直接序号或独立名称。需要数据库元数据才能判定时保留未知 |
| [`copy_members`](evaluation/quality/copy_members.md) | 这个类的复制构造与赋值如何声明？ | C++23 顶层无继承类的有限成员，分别给出形式、删除条件和位置 |
| [`text_comparison`](evaluation/quality/text_comparison.md) | 比较了整段文本还是一个范围？ | Python、Java、Go 已知文本。可要求全文相等并验证匹配结果 |
| [`return_origins`](evaluation/quality/return_origins.md) | 静态调用返回的是哪个实参的副本？ | Java 基本类型，可逐层代入调用点、合并结构路径。多个候选不当作唯一结论 |
| [`call_binding`](evaluation/quality/call_binding.md) | Python 的每个实参如何绑定到形参？ | 显式声明、默认值、限定位置或关键字、可变形参、可确定的展开，区分语法、展开与绑定阶段 |
| [`object_sharing`](docs/object-sharing.zh.md) | 两个实参或返回值是否共享对象？ | 辅助函数、嵌套容器、浅复制和 Go 切片的可见范围 |
| [`object_writes`](evaluation/quality/palette_writes.md) | 标记后谁改动了本应只读的对象？ | 在指定函数及其转调链中识别写入，保留写后恢复的证据 |
| [`object_comparison`](evaluation/quality/content_comparison.md) | 引用比较和内容比较结果是否一致？ | 递归比较普通数组或记录，定位第一处内容差异 |
| [`object_paths`](evaluation/quality/object_paths.md) | Java 两个引用在选中语句后一定、可能还是从不指向同一个对象？ | 在受限布尔输入域内追踪分配、字段更新、别名与调用上下文，按到达情况给出见证，支持[循环和异常](evaluation/quality/completion_heap.md)与[容器遍历](evaluation/quality/encounter.md) |
| [`event_protocol`](evaluation/quality/event_protocol.md) | 每条到达路径上的事件顺序都符合给定约定吗？ | 指定事件的字节区间和有限状态转移，查询语句前、后或函数正常出口，单列未达和未知 |
| [`completion_order`](evaluation/quality/completion_order.md) | 选中的语句之后，还会依次执行哪些语句？ | Java 和 Python 的有限布尔输入，分别查询正常结束、返回、抛出及清理后的出口 |
| [`argument_sources`](evaluation/quality/positions.md) | 一个形参或局部读取能沿哪些赋值和调用追到实参？ | Java、Python、JavaScript、TypeScript、TSX、ArkTS，以及 [C、C++、Go、Rust 的值传递子集](evaluation/quality/native_sources.md)。区分字面量位置、未展开调用、开放参数、循环和预算截断。可选[字面量端点](evaluation/quality/calls.md)。用 [`returns="parameters"`](evaluation/quality/axis.md) 沿同文件直接返回的形参追到本次调用的实参。[同快照复查](evaluation/quality/glaze.md)最多保留 16 份完整的形参返回结果。用 [`boundary="function"`](evaluation/quality/ochre.md) 查看局部组成及每次写入的证据。加 [`returns="expressions"`](evaluation/quality/cobalt_plan.md) 展开同文件的直接返回表达式，或加 [`choices="boolean-text"`](evaluation/quality/tempera_plan.md) 比较布尔输入下可达性和文本等价类 |
| [`input_contexts`](evaluation/quality/input_contexts.md) | 指定 Java 调用链和联合实参后，这个位置能到达吗？值是多少？ | 明确给出最多四次静态调用、32 行输入，不推断所有调用方 |
| [`argument_slots`、`named_inputs`](evaluation/quality/positions.md) | 展开后传了几个参数？有必需项缺失、同层重名或约定外的键吗？ | JS 系位置参数和普通对象，Python 关键字收集器。ArkTS 限位置形状 |
| [`class_state`、`assignment_pairs`](evaluation/quality/positions.md) | 哪些字段被哪些方法读写？多重赋值的每对局部位置是否一致？ | Java 类内直接字段访问、Go 局部普通赋值与可确认的固定下标 |
| [`local_uses`、`local_slots`](evaluation/quality/paths.md) | 写入以后第一次可能被谁读取？该读点还有哪些定义能到达？ | 十种过程语法。局部标量，区分可能、必然、未读与未决，不能推断可安全删除 |
| [`switch_routes`](evaluation/quality/switch_routes.md) | 哪些标签组会沿结构边到达下一组？ | Java、JavaScript、TS、TSX、ArkTS、Go、C、C++。空标签与依赖正常返回的路径分列 |
| [`doc_bindings`、`serialization_methods`](evaluation/quality/paths.md) | 文档附在哪个声明上？参数标签对应哪里？Java 类是否写出了指定方法？ | 十种过程语法的局部文档，Java 普通 final 类的声明形状 |
| [`copy_policy`、`destructor_dispatch`](evaluation/quality/paths.md) | C++ 复制声明符合约定吗？析构函数是否具有虚派发语义？ | 直接声明的指针字段和受限的单继承，不推断资源所有权 |
| [`projection_names`](evaluation/quality/projection_names.md) | SQL 投影中哪些结果标签同名？ | PostgreSQL 局部命名约定。缺少星号展开结果时不报告唯一 |
| [`predicate_table`、`sql_predicate`](evaluation/quality/finite.md) | 在声明的有限输入域上，哪些组合会被额外接受或错误排除？ | 过程语法中的整数与布尔表达式，另支持 PostgreSQL 子集的三值逻辑 |
| [`byte_order`](evaluation/quality/byte_order.md) | 拼合出的位来自哪个输入字节？ | 十种过程语法中的受限移位、掩码与按位或，要求明确各字节来源及期望顺序 |
| [`alias_events`、`interleavings`](evaluation/quality/finite.md) | 换了引用后，操作是否仍落在同一个对象上？两条事件序列有哪些可行交错？ | 使用显式声明的课堂协议，分别追踪身份与调度。模型外的真实同步和资源行为仍需检视。选择 `returns="parameters"` 可[追踪标量票号的直接返回](evaluation/quality/badge.md)。选择 [`returns="forwarded"`](evaluation/quality/pastel.md) 可追踪同文件内最多六层直接转发 |
| [`guard_effects`](evaluation/quality/guard_effects.md) | 条件里的短路会跳过哪次写入？ | Java 简单静态方法，少数布尔输入与局部整数。按路径保留求值次序 |
| [`object_relations`](evaluation/quality/object_relations.md) | 影响对象身份的布尔输入有哪些？ | Java 局部对象的分配和别名，按相关变量分组并保留未决 |
| [`type_partitions`](evaluation/quality/type_partitions.md) | 哪些原始类型会通过条件？ | Python、JS、TS、TSX、ArkTS，须给出有限类型域。可选传入预期集合 |
| [`query_outline`](evaluation/quality/query_outline.md) | 最外层查询直接引用哪些关系、连接与子查询？ | SQL 单条 SELECT 的外层结构，嵌套查询只报告位置 |
| [`field_mapping`](evaluation/quality/mapping_exercises.md) | 从记录转换成新记录或列表时，指定字段的整数值是否保持？ | Python、JS、TS、TSX 简单转换，须给出输入范围与目标字段或下标 |
| [`receiver_constraints`](evaluation/quality/joins.md) | 局部对象经过分支合流后，会执行哪些方法？ | Java 最多四个确定的候选分配点，按声明选择重载，按对象选择实现，合并正常返回的整数结果 |
| [`storage_values`](evaluation/quality/joins.md) | 给定 SQLite 列亲和性，写入的字面量会以什么类型保存？ | 普通表单行显式 INSERT，可选给出每列允许的存储类，需提供契约 |
| [`boolean_outcomes`](evaluation/quality/logic.md) | 表达式在给定输入域上会得出几种结果，哪些输入能改变结果？ | 11 种语法，独立布尔输入，最多 65,536 种组合，PostgreSQL 可含 NULL。可按[形参声明或列首次读取的顺序](docs/boolean-inputs.zh.md)推导轴 |
| [`correlated_constraints`](evaluation/quality/updates.md) | 不同分支同时修改接收对象和整数参数时，实际会返回哪些值？ | Java 在有界布尔分区内解释纯整数方法体，附实现和返回点，遇到开放参数可保留未知 |
| [`call_totals`](evaluation/quality/totals.md) | 一次进入函数后，多个指定调用总共执行几次？ | 同一入口条件下给出上下界和阈值关系。Java、Python 的结构化循环与八种语法的简单分支，须传入精确的 `sites` 和 `maximum` |
| [`input_transfer`](evaluation/quality/transfers.md) | 接收形参的每条直接调用链都复制了指定的入口形参吗？ | 十种过程式语法，显式 `entry` 契约。区分全部、部分、没有复制和未决，保留逐步位置。 |
| [`transfer_graph`](evaluation/quality/graphs.md) | 调用链反复汇合时，能否保留所有来源关系而不逐一列出路线？ | 和 `input_transfer` 相同的选择与契约，按有向无环图返回步骤与精确的结构路线计数。 |
| [`local_assertions`](evaluation/quality/assertions.md) | 完整断言在启用、禁用两种模式下，哪些输入失败、通过、提前返回或未抵达？ | Java 和 Python，至多 8 个布尔形参。Java 支持部分局部字符串和整数表达式。 |
| [`stable_constraints`](evaluation/quality/stable.md) | 局部整数复制、偏移和有符号回绕后，这个表达式有哪些可能取值？ | Java，无环路径，至多四次稳定复制。默认一次常量偏移，[显式开启多次偏移](evaluation/quality/ruler.md) |
| [`finite_assertions`](evaluation/quality/branches.md) | 一条断言首次通过后，在循环后续访问中还会失败吗？ | Java，区分两种断言模式，支持有界循环、传统 switch、局部写入、部分私有常量和静态助手。可另选[本类常量、结构化循环和 32 位整数](evaluation/quality/brush.md)，可[显式提供其他类](evaluation/quality/chalk.md)、[只读指定类的常量](evaluation/quality/swatch.md)或[展开当前实例的不可覆盖方法](evaluation/quality/pigment.md)。 |
| [`loop_work`](evaluation/quality/nests.md) | 输入规模改变时，最内层执行多少次？所有层合计的多项式次数是多少？ | 十种过程语法中由单个整数参数界定的 1 至 6 层规则循环。可选具体规模与上限或最高次数约定。保留循环和边界的字节证据 |
| [`sequence_state`](evaluation/quality/palettes.md) | 这次下标读取对应哪个存储、哪些写入与别名？复制以后值还会变吗？ | 十种过程语法的有界局部整数数组和固定下标，支持元素间复制。SQL 只回答单条整数投影。可加长度、标记数量或[行宽与列关系](evaluation/quality/tiles.md)约定 |
| [`scoped_symbols`、`allocation_contexts`](evaluation/quality/numeric.md) | 标识符属于哪次声明？新建的具体对象能否确定调用目标？ | Java 传统 switch、异常参数与普通对象分配，区分完整、部分和未决的调用链 |
| [`inferred_constraints`、`finite_influence`](evaluation/quality/numeric.md) | 结果比静态类型的范围更小吗？只改变一个形参会改变结果吗？ | Java 整数表达式的额外限制，含[调用适用性和返回位置](evaluation/quality/calls.md)、[接收者与实现定位](evaluation/quality/projections.md)。形参影响需要明确给出有限输入区间 |
| [`native_updates`、`go_updates`、`number_bits`](evaluation/quality/numeric.md) | 一次赋值或位操作保留了数学整数结果吗？ | C、C++ 的数据模型和输入区间，Go 的计数器更新，JavaScript、TypeScript、TSX 的 Number 位操作，可[单独查询无变量表达式](evaluation/quality/number.md) |
| [`partition_state`、`partition_constraints`](evaluation/quality/partitions.md) | 多次读取同一布尔参数时，哪些整数结果能一起出现？ | Java，最多按四个布尔形参的入口值分组，给出实际组数、预算回退与未解析调用标记 |
| [`event_requirement`](evaluation/quality/event_requirement.md) | 是否有输入能到达当前调用且违反显式前置条件？ | 以布尔参数和局部变量控制动作，可[跨辅助函数](evaluation/quality/event_helpers.md)反向求状态，按输入行重放否定结论。使用 `event-requirement` 队列，或[归并辅助动作](evaluation/quality/event_roles.md) |
| [`guarded_events`、`event_balance`](evaluation/quality/partitions.md) | 计入守卫后，约定的顺序是否成立？当前余额和此前每一步是否在界内？ | 传入事件的精确位置与转移表或增减量。按结构路径或受支持的布尔输入给出见证和未知原因。用 [`comparison="condition"`](evaluation/quality/gouache.md) 检查整个 `if` 的条件是否与允许状态一致，支持[局部布尔量](evaluation/quality/local_flags.md) |
| [`integer_state`、`integer_constraints`](evaluation/quality/storage.md) | 整数存入窄类型、经运算或调用后还可能取什么值？ | Java 声明位宽、局部副作用、字段和数组单元。对外数值受 JSON 可精确表示范围限制 |
| [`int_summaries`](evaluation/quality/int_summaries.md) | 哪些输入组合会使方法的整数运算改变数学结果？ | Java 静态方法，明确给出各参数闭区间。最多 128 组输入，提供运算与调用位置 |
| [`exception_routes`](evaluation/quality/exception_routes.md) | 抛出的异常如何越过处理和清理代码？ | Java 和 Python 的显式异常，分别报告原异常和最终退出方式 |
| [`assertion_paths`](evaluation/quality/assertion_paths.md) | 启用或禁用断言时哪些输入抵达、通过或中止？ | Java 和 Python 的有限布尔域，可显式限制输入 |
| [`module_bindings`](evaluation/quality/module_bindings.md) | 读到的是模块名称还是内建名称？ | Python 模块路径分别计算模块字典与最终名称查找 |
| [`declaration_binding`](evaluation/quality/declaration_binding.md) | 导入的函数与本地实参如何绑定？ | 仅使用给出的 Python 源文件，保留声明与参数证据 |
| [`size_measure`](evaluation/quality/size_measure.md) | 选中的 `sizeof` 度量什么对象？ | C、C++ 的局部对象、形参和简单类型。可指定数据模型查询字节数，或显式声明需要整个数组的大小 |
| [`shift_operands`](evaluation/quality/go_integers.md) | Go 位移左操作数有什么类型与位宽？ | 补充同包声明、别名、上下文转换和复合赋值，沿用已确认的 `shifts` 答案 |
| [`guards`](evaluation/quality/guard_oracle.md) | 某个完整分支判断可能为真、假还是不可达？ | 至多八个布尔参数的有限域，保留相同变量各次读取的相关性和提前退出。附加假设保留复核 |
| [`binding`](evaluation/quality/py_bindings.md) | Python 的读取是否有局部绑定？ | 函数词法作用域、局部删除、分支及部分异常处理 |
| [`arity`](evaluation/quality/arity.md) | 实参数量与绑定满足本地声明吗？ | 区分书写个数和语言约定。支持 Java、Go、Rust、JavaScript、TypeScript、Python 的普通直接调用 |
| [`arguments`](evaluation/quality/arguments.md) | 实参类型与各位置声明兼容吗？ | Java、Go、Rust、TypeScript 单文件基本类型。另可给出锚定在声明上的整数区间，包括 Python |
| [`promotions`](evaluation/quality/promotions.md) | 整数运算前如何提升和共同转换？ | Java、C、C++。分别检查类型的全范围与已知常量能否保值，默认不假定平台位宽 |
| [`representation`](evaluation/quality/representation.md) | 数字字面量使用什么进制，指定浮点格式能精确表示这个小数吗？ | 数学可表示性与程序要求的容差分别处理。按语言和声明限制格式 |
| [`shifts`](evaluation/quality/shift_counts.md) | 位移计数在位宽范围内吗？ | 计数集合、位宽、负数与越界时的语言行为，含 ArkTS、TSX |
| [`quotients`](evaluation/quality/quotients.md) | 整数除法、余数和取整如何影响结果？ | Java、Go、Rust、Python 的有界整数子集，除零和商溢出单列 |
| [`loops`](evaluation/quality/loop_progress.md) | 假设到达入口，计数循环能退出吗？ | Java 和 Python 的单计数器与固定条件，Java 需排除环绕影响 |
| [`iterations`](evaluation/quality/iterations.md) | 到达循环后进入多少次循环体？ | Java、Python 的有限单计数器及部分 Python `range`。可额外提供上限 |
| [`sql_logic`](evaluation/quality/sql_logic.md) | 闭合常量查询返回 NULL 还是零行？ | SQLite 风格的整数、三值逻辑和有限单行过滤。显式声明方言与标准函数可查询[闭合标量](evaluation/quality/tint.md) |

支持 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++、Rust 和 SQLite 风格的 SQL。各语言的支持深度不同，SQL 主要支持查询结构、表达式及闭合单行投影。分析不完整时给出 `complete: false` 和原因。工具不判定输入是否外部可控，也不作安全结论。

扩展分析均按需启用。`inspect` 默认仍返回前六项，`review --units` 默认仍比较前五项。已有 ast-grep 批次可以按规则加 `--facts aliases` 或 `--facts interproc`。参见[跨过程与对象分析指南](evaluation/interproc.md)中的语言范围、性能对照及输出示例。

`--facts all` 保留 0.12 的 16 项常用事实。`--facts full` 才会同时请求专项分析。建议只选需要的事实，例如 `--facts slice,callers`。选中的任一事实缺乏证据，记录都会保留复核。架构约定另用 [Architecture](evaluation/quality/architecture.md) 接收显式设计文档。见[专项分析的实验和反例](evaluation/quality/advanced.md)。

## 同一次选择决定多段文字

当一个分支同时决定前缀和后缀时，求值器会保留它们的对应关系。试试 [三个分支的 Java 样例](evaluation/paired/three/Panel.java)。

```sh
uv run --no-sync python -m jstring at evaluation/paired/three/Panel.java --line 15 --column 18
```

结果为 `组1栏1`、`组2栏2`、`组3栏3`。若两段文字由独立条件决定，全部组合仍可能出现。SQL 的 `UNION ALL` 也保留同一个投影行内各列的配对。见 [25 条专项样例](evaluation/paired/manifest.json)。

只在同一分支合并或同一组投影中建立关联，不尝试证明不同位置的条件等价。每个值至多跟踪 16 条路径，每条最多 12 个选择。超过预算会放弃部分关联，因此可能包含额外组合。不同字符串超过 8 个时返回 `unknown`。

## 批量回放 ast-grep 记录

```sh
uv run --no-sync python -m jstring annotate --capture TITLE examples/polyglot/src/* \
  < examples/polyglot/matches.ndjson | jq -c '[.language,.text,.stringValue]'
```

样例输入是已保存的 ast-grep 0.51.4 输出。去掉 `| jq ...` 即可得到完整 NDJSON，无需安装 jq 或 ast-grep。14 条界面文案记录包括 10 个固定值、2 组有限候选和 2 个未知。每一条都保留原始信息，追加 `stringValue`，不按求值结果自动丢弃记录。

| 输入示例 | 结果 |
|---|---|
| ArkTS 的 `Text(section + "简报")` | `constant`，今日简报 |
| ArkTS 的 `Text(this.subtitle)` | `unknown`，组件状态可能变化 |
| Go 的 `title` 经 `if/else` 赋值 | `finite`，今日简报、今日详情 |
| C 的 `const char *title = "今日" "简报"` | `constant`，今日简报 |
| SQL 的 `'今日'` \|\| `'简报'` | `constant`，今日简报 |
| SQL 的 `CASE WHEN compact THEN '小窗' ELSE '全屏' END` | `finite`，小窗、全屏 |
| SQL 的 `display_name` 列 | `unknown`，未读取数据库中的行 |

只查一个表达式可以直接用行列号。在前两行中，列号位于拼接运算符上。

```sh
uv run --no-sync python -m jstring at examples/polyglot/src/ui.ets --line 10 --column 20
uv run --no-sync python -m jstring at examples/polyglot/src/ui.sql --line 1 --column 13
uv run --no-sync python -m jstring at examples/polyglot/src/ui.go --line 10 --column 13
uv run --no-sync python -m jstring at examples/polyglot/src/ui.c --line 5 --column 13
```

## 多文件示例

可在一个批次内解析显式提供的常量定义和简单字符串包装函数。SQL 的列名解析限于当前查询。文件清单中需要同时包含调用方和相关声明，工具不会按源码中的路径读取其他文件。

```sh
uv run --no-sync python -m jstring annotate --capture TITLE examples/linked/*/* \
  < examples/linked/matches.ndjson | jq -c '[.file,.text,.stringValue]'
```

例如 [Panel.ets](examples/linked/arkts/Panel.ets) 从 [labels.ets](examples/linked/arkts/labels.ets) 导入了常量和包装函数。`badge(prefix + '简报')` 得到 `【今日简报】`，`badge(this.suffix)` 使用可变状态，保留未知。也可单独查这个位置。

```sh
uv run --no-sync python -m jstring at examples/linked/arkts/Panel.ets --line 9 --column 14 \
  --with-source examples/linked/arkts/labels.ets
```

同一批 [16 条记录](examples/linked/matches.ndjson) 用不同源码清单回放的结果如下。SQL 文件本身包含临时结果定义，所以两组中均可解析。

| 显式输入 | 单一值 | 有限候选 | 未知 |
|---|---:|---:|---:|
| 仅命中所在的文件 | 1 | 1 | 14 |
| 另提供对应的定义文件 | 9 | 2 | 5 |

样例只验证语言适配能力。未求出的 5 处包括 3 个方法形参、1 个 ArkUI 状态和 1 个数据库列。求值不会把未知实参替换为上次调用的字符串。[测试](tests/test_linked_examples.py) 还验证了倒序输入和更新源码后重建快照。

## 各语言支持范围

下表专门介绍字符串查询。通用程序分析见[六类程序事实](evaluation/analysis.md)。

| 语言或语法 | 已覆盖 | 主要边界 |
|---|---|---|
| Java | 赋值、分支、拼接、内联 `StringBuilder`、跨文件静态常量与简单静态方法 | 不做完整类型检查及动态派发 |
| JavaScript / JSX、TypeScript / TSX | 局部变量、模板字符串、条件分支、冻结对象的固定键、相对路径 ES 模块的具名/默认/命名空间导入、导出常量和简单箭头函数 | 不加载包管理器、路径别名配置或动态模块，不展开复杂函数 |
| ArkTS `.ets` | 专用语法，`@Component struct`、`build()`、ArkUI 组件内的表达式与相对路径导入 | 不假设 `@State` 运行时值固定 |
| Go | `const`、`var`、`:=`、原始字符串、条件分支，同目录且同包的字符串常量和单返回函数 | 不加载外部包、构建标签和整个模块图 |
| C | `const char *`、常量数组、相邻字面量、条件赋值、显式提供的本地头文件和简单字符串返回函数 | 不模拟通用指针别名或宏展开 |
| C++ | `std::string`、简单 `auto` 与 `constexpr`、拼接、引号包含的本地头文件和简单包装 | 不实例化模板、不选择重载。传给函数后可能按引用变化 |
| Python | 赋值、简单 f-string、单层字符串字典、分支、同目录和相对导入、`as`、唯一大写模块常量、简单单返回函数 | 不查询 sys.path，不导入模块。不推断复杂格式、动态模块或闭包 |
| Rust | `let`、普通和原始字符串、简单 `if`、`mod`、`use` 和别名、公开字符串常量、简单函数 | 不展开宏，不解析 Cargo 依赖或通用引用语义 |
| SQL | SQLite 风格 SELECT 列表、拼接、CASE、普通 WITH、单一来源的子查询、UNION / UNION ALL 候选、`coalesce`、`ifnull` 和字符串 `concat` | 不读取数据库，不推断真实表的列值、多表连接、递归查询或其他方言 |

模块查找只使用提供的文件名和源码。ES 模块只接受相对路径，省略扩展名时要求候选唯一。Python 只在给定文件中按路径查找，不模拟安装顺序。C/C++ 支持相对路径的双引号包含、`#pragma once` 和最简单的整文件头保护，不展开系统头文件。SQL 假设使用 SQLite 内置函数语义，参见 [WITH](https://www.sqlite.org/lang_with.html) 和 [核心函数](https://www.sqlite.org/lang_corefunc.html)。

假设输入是语义有效、编码一致、依赖关系明确的源码。重名、循环、缺文件和不支持的运行时行为可能导致未知。这里的字符串查询结果只描述当前模型下的字符串值，不能证明外部可控性，也不能代表调用是否安全。

- `at` 和 `annotate` 默认按扩展名分发。`.h` 由本批次中引用它的 C 或 C++ 文件确定语法，支持多层包含。两种语言同时引用或没有引用时保留未知，可通过 `--lang c` 或 `--lang cpp` 明确指定。无后缀的名称沿用 0.1.0 的 Java 默认值。
- `--lang` 在 `at` 中仅覆盖主文件，在 `annotate` 中覆盖所有显式文件。混合批次通常不需要此参数。命中记录的 `language` 若与选定的解析器不符，结果为 `unknown`。
- Python 中可以用 `Evaluator(sources, languages={"title.h": "cpp"})` 逐文件覆盖。文件和捕获坐标均使用同一版本的 UTF-8 源码。示例见 [test_polyglot.py](tests/test_polyglot.py)。

### 静态文案表

- JavaScript、TypeScript 和 ArkTS 支持 `const labels = Object.freeze({ home: "首页" })` 后读取 `labels.home` 或 `labels[key]`，键需要能确定为一个字符串。假设标准内建函数未被替换，发现 `Object` 遮蔽或其他可疑用法时会保守放弃。普通可变对象、动态字段、展开和 getter 不参与求值。
- Python 支持 `{"home": "首页"}["home"]`，也支持在函数中给局部变量赋予字面量字典后紧接着用一条简单语句读取它。中间隔有其他操作、存在别名或键值不明确时保留未知。
- 两种表最多 32 项、128 KiB 源码。重复键和缺失键均返回未知。分析器只看语法树，不调用 JS 或 Python 代码。

## 用 ast-grep 重新生成混合样例

这一步可选。下方命令只针对本包内的样例和语法库。示例 [sgconfig.yml](examples/polyglot/sgconfig.yml) 为 ArkTS、SQL 配置了两份额外的本机语法库，其他语言使用 ast-grep 内置语法。附带的原生库适用 Apple Silicon macOS。仅在已核对配置与本机库来源时为本次命令开启 `--custom-languages allow`，不改变任何项目的持久信任配置。

```sh
ast-grep --custom-languages allow scan --config examples/polyglot/sgconfig.yml \
  --json=stream examples/polyglot/src |
  uv run --no-sync python -m jstring annotate --capture TITLE examples/polyglot/src/*
```

[示例规则](examples/polyglot/rules/labels.yml) 的 C 模式提供了完整语句上下文，再用 `call_expression` 选择调用节点。各语言的规则共用捕获名 `TITLE`，也可以通过下文的 `--bindings` 配置分别指定。

多文件样例沿用同一套规则。将上面命令中第一行输入目录改成 `examples/linked`，将求值器文件清单改为 `examples/linked/*/*` 即可重建匹配结果，输出顺序取决于 ast-grep。

## Java 示例与原有规则

```sh
uv run --no-sync python -m jstring annotate examples/src/demo/Panel.java examples/src/text/Titles.java \
  --bindings examples/bindings.json < examples/matches.ndjson
```

示例已附带 ast-grep 的输出。命令逐行输出完整 JSON，保留每条原始记录的字段和顺序，追加 `stringValue`。可在命令末尾接 `| jq -c '.stringValue'` 只看结果。

| Panel.java 中的表达式 | kind | 值或原因 |
|---|---|---|
| `label` 第一次使用 | constant | 收件箱 |
| `Titles.brackets(label)` | constant | 【收件箱】 |
| `Titles.brackets(name)` | unknown | 方法形参 `name` 的值未知 |
| `headline` | constant | 【今日简报】 |
| `label` 在条件赋值后 | finite | 小窗、全屏 |
| `last` | constant | 退出。赋值覆盖了此前的未知值 |
| `Titles.REGION` | unknown | 字段由运行时调用 `getProperty()` 初始化 |

同一变量在不同位置可有不同结果。同一包装方法的不同实参也分别计算。`finite` 是候选上界，分支条件可能影响选择，组合后的候选未必都可达。`unknown` 表示证据不足。三类结果只描述字符串的值，不判定具体使用场景是否安全，也不判定外部可控性。工具不会删除命中。

## 接入现有规则

例如 [caption.yml](examples/caption.yml) 已捕获 `caption($TITLE)` 中的 `TITLE`，可直接用 `--capture TITLE`。以下命令需要可执行的 `ast-grep`，随包的示例用 0.51.4 生成。

```sh
ast-grep scan -r examples/caption.yml --json=stream examples/src |
  uv run --no-sync python -m jstring annotate --capture TITLE \
    examples/src/demo/Panel.java examples/src/text/Titles.java
```

各条规则使用不同捕获名时，用 `--bindings bindings.json` 代替 `--capture TITLE`。映射的键是 `ruleId`，值是一个 `metaVariables.single` 捕获名。示例配置如下。

```json
{
  "ui-caption": "TITLE",
  "ui-tab": "TEXT"
}
```

- stdin 接受 NDJSON 或 JSON 数组。输出统一为 NDJSON。NDJSON 每 1,024 条成批处理，数组会整体载入。每条只求一个捕获表达式。
- 文件名以运行目录为基准。请在同一目录使用同一版源码。只有参数中列出的文件会被读取，记录里的路径不会触发文件读取。跨文件的定义需要把对应源码列出来。
- 同时校验命中和捕获的 `range.byteOffset` 及原文。范围错误、缺少定义、规则未映射、缺少单个捕获均保留记录并给出 `unknown` 原因。该校验无法发现命中范围以外的等长改动，改过源码后应重新生成记录。
- 指定的文件无法读取、JSON 格式错误或已有 `stringValue` 字段会以非零状态退出。较早的批次可能已经输出。不要对输入文件原地重定向。

## Java 单一位置示例

```sh
uv run --no-sync python -m jstring at examples/src/demo/Panel.java --line 17 --column 17 \
  --with-source examples/src/text/Titles.java
```

```json
{"kind": "constant", "values": ["【今日简报】"], "reason": null}
```

行和列从 1 开始，按 Unicode 码点定位最内层表达式。需要精确指定整个拼接式时，使用 `--start N --end M` 代替行列，区间为从 0 开始的 UTF-8 字节范围 `[N,M)`。前者便于手工验证，后者适合程序调用。

## 查看求值依据

`at` 和 `annotate` 都可加 `--explain`。默认输出保持不变。先从 Java 示例看一条跨文件结果。

```sh
uv run --no-sync python -m jstring at examples/src/demo/Panel.java --line 17 --column 17 \
  --with-source examples/src/text/Titles.java --explain
```

结果仍是 `【今日简报】`。`explanation.steps` 会指向 [Titles.java](examples/src/text/Titles.java) 第 4、5 行的常量和第 9 行的返回表达式，以及 [Panel.java](examples/src/demo/Panel.java) 第 15 至 17 行的声明、调用和读取。批量模式的步骤位于每条记录的 `stringValue.explanation.steps`。

```sh
uv run --no-sync python -m jstring annotate --explain --capture TITLE examples/linked/*/* \
  < examples/linked/matches.ndjson
```

- `op` 是操作，`kind` 是该步的求值结果类别。步骤按结果依赖关系组织，不代表运行时执行顺序。对应语法节点的步骤有 `file`、从 1 开始的 `line` 和 UTF-8 字节区间 `byteOffset`。拼接和分支合并等内部操作可没有独立位置。
- 步骤不附加源码片段或中间字符串。命令行使用相对路径，当前目录外的文件显示为 `@序号/文件名`。原始 ast-grep 记录及最终候选值仍会保留。
- 已求值的两个分支合并后为未知时，`join` 步骤中的 `inputKinds` 列出两侧的类别。例如 `["constant", "unknown"]` 表示一侧有固定值，另一侧尚未确定。顶层 `values` 仍为空。
- 最多保留最后 64 步。更长的记录会标记 `truncated: true`。无法定位表达式时步骤可以为空，原因见 `reason`。

## Python 接口

```python
from jstring import Evaluator

src = 'class Tab { String title() { String t = "书"; t += "签"; return t; } }'.encode()
start = src.index(b"return t") + len(b"return ")
ev = Evaluator({"Tab.java": src})
value = ev.at("Tab.java", start, start + 1, text="t")
assert value.values == ("书签",)
print(value.to_dict())
```

用 `Evaluator({"Tab.java": src}, explain=True)` 开启解释，调用 `value.to_dict()` 读取。文件名沿用传入的键。

批量使用 `ev.at_many(file, [(start, end, text), ...])`。预期原文可填 `None`。复用同一个 `Evaluator` 时，每份输入只解析一次。每个实例仅供串行调用。

### 让 PR 检视器判断下一步

用 `Inspector.decide_many` 在同一个快照里混合不同文件、位置和事实。每项返回 `Decision`，只有 `reason == Reason.SOLVED` 表示该问题在给定前提下有完整答案。业务判定还需要检查答案本身。未决项保留在检视队列中。[示例、分类依据与限制](evaluation/quality/decisions.md)给出了输入错误和预算耗尽的处理方式。

### 只重新解析有变化的文件

```python
from jstring import Evaluator

files = {"panel.py": "from labels import TITLE\ncaption(TITLE)",
         "labels.py": 'TITLE = "首页"'}
current = Evaluator(files, explain=True)
new = current.updated({**files, "labels.py": 'TITLE = "目录"'})
assert new.at_position("panel.py", 2, 10).values == ("目录",)
assert current.at_position("panel.py", 2, 10).values == ("首页",)
```

`updated` 接收下一版**完整文件映射**，省略的文件会移除。`explain` 自动继承，如果有语言覆盖需要重新传入 `languages=...`。同名、同语法、字节相同且上次解析成功的文件共享语法树。修改过的文件整份重解析。每次重建头文件归属、声明索引和求值缓存，避免沿用旧结果或旧位置。单独启动的命令行进程之间不共享缓存。

非 Java 适配器会在第一次查询对应语言时建立索引。[snapshot.py](jstring/snapshot.py) 按声明和实参组合缓存已知值，每个缓存最多 1,024 项，定义嵌套深度最多 40 层，单次顶层解析最多 4,096 次定义查找。各快照的语义缓存独立。

## 实现与 Java 细节

1. [engine.py](jstring/engine.py) 通过 [languages.py](jstring/languages.py) 加载对应语法和适配器，解析指定文件并定位、去重查询节点。Java 的方法分组由 [java.py](jstring/java.py) 实现。独立命令和 ast-grep 通过 JSON 交换位置，命中文件会在本工具中再解析一次。
2. [flow.py](jstring/flow.py) 在同一批次内按方法顺序遍历一次，跟踪局部声明、作用域、复制、`=`、字符串 `+=`、`if/else` 和提前返回。未知分支合并时保留未知。循环、`try` 等可能写入的变量会失去原有的确定值。
3. [symbols.py](jstring/symbols.py) 为顶层类与接口建立轻量索引。支持同包、明确导入、明确静态导入及可唯一定位的全限定名。仅传播简单 `static final String` 常量。字段初始化中的方法调用和条件表达式保守返回未知，避免依赖类初始化顺序。
4. [expressions.py](jstring/expressions.py) 计算普通字符串字面量、括号、字符串 `+`、`concat`、三元式及可唯一解析的静态包装方法。包装方法要求单条 `return`、参数和返回值均为 String、无重载和泛型。每个快照最多缓存 1,024 个已核实的方法签名和 1,024 个已知调用或字段结果。命中签名缓存时仍会检查作用域与实参数量。
5. [model.py](jstring/model.py) 每个结果最多保留 8 个候选，每个值最多 4,096 个码点。表达式递归深度限制为 48，每次顶层求值最多访问 4,096 个表达式节点。超过上限或遇到循环引用时返回未知，不截断后冒充完整结果。

基础求值支持直接写在同一表达式中的 `new StringBuilder("今日").append("简报").toString()`。构造器可为空或传入已知字符串，追加操作只支持单个已知字符串参数。无法确定类型、存在别名或跨语句修改时保留未知。见 [Java 测试](tests/test_java_text.py)。跨语句的局部 `StringBuilder` 另有显式 [实参来源查询](docs/caller-components.zh.md)。

仅适用于语法和类型有效、文件集一致的 Java 源码。没有完整类型检查或类加载模型。未覆盖动态派发、通用调用者追溯、通用可变对象、复杂控制流和跨进程缓存。语法错误、非法 UTF-8 或含 Java Unicode 转义序列的文件整体返回未知。解析时不执行 Java。若有 CodeGraph 索引，可以用现有索引选择相关源码，求值器本身不依赖该索引。

## 验证

[原始证据表](evaluation/quality/results/easel/overview.csv)逐一列出 CWE 5.1 的 957 个现行编号和 11 种语法。运行 `python -m evaluation.quality.layers` 查看最新统计，或 `python -m evaluation.quality.layers 1094 --language sql` 核对某个位置的契约和来源。0.184 按最强证据去重后，373 个编号至少有一项练习，其中公开教学专项计分 7、条件事实 291、仅语法例对 75。其余 584 个编号仍没有练习。原始表和 `gaps` 保留历史统计。条件事实依赖显式约定，不能按真实项目的检出率解读。 [离线溯源](evaluation/quality/fact_history.md)能逐格查首份统计表、行号和定位依据。

[固定 6 类 Java 场景的同口径对照](evaluation/quality/numeric.md)中，ast-grep 初筛后送审 47,669 项，接入默认数据流后送审 42,385 项，可选位宽与作用域分析进一步减到 39,891 项。后一组依靠场景回退保留 13,592 个原正例。取消回退、只看精确命中会漏掉 25 个，仍有 26,299 个反例进入队列。这是教学样例中的实验配置。不同编号的评分分母和单位各自独立。

### 历次对照

<details>
<summary>展开各版本方法、输入与旧结果</summary>

**PR 计时的口径**　[统一基准](evaluation/quality/benchmark.py)在一个 Python 文件里改动 100 个函数中的一个，显式执行 `review(..., facts="state")`。早期记录和冻结方案里把这一组简称为“默认 PR”，容易与不传事实选项时的行为混淆。实际 `review --units` 默认查询 `syntax,symbols,control,flow,calls`。下方的 `state` 计时只适用于前一种工作量。旧输入、计时、评分和登记文件均保留。

[初版跨语言目录与对照实验](evaluation/cwe/catalog.md)按 11 种语法列出 957 个现行 CWE 的评估范围。85 个编号有课堂样例，涉及 672 个编号与语言组合，其中 6 个 Java 编号有固定的送审评分。可以用 `python -m evaluation.cwe.example 484 C++` 查看一对示例和对应规则。目录中 `open` 表示还没有相应证据。

[NIST Juliet Java 1.3](evaluation/cwe/catalog.md#固定规则下的引擎对照) 的 112 类、28,881 例均参与运行。对其中 6 类，带条件的 ast-grep 基线送审 47,669 个场景，接入 Source Flow 和保守策略后送审 42,385 个。入队反例从 34,077 个减至 28,793 个，减少 15.51%。固定全部规则，只比较是否读取同类常量字段时，少送审 124 个反例，另有 12 个回到队列，净减少 112 个。13,592 个原本命中的正例场景都保留，命中官方标注行的仍有 4,740 个。单独的模拟 PR 实验减少 56.84% 的方法复核，所有编辑目标均保留。结果限于合成样例。

[语言矩阵](evaluation/cwe/results/catalog/matrix.csv) · [逐类结果](evaluation/cwe/results/catalog/java-coverage.csv) · [按方法比较](evaluation/cwe/results/catalog/primitive-fields.csv) · [模拟 PR](evaluation/cwe/results/pr.csv) · [历史基线](evaluation/cwe/full.md)

[0.13 的独立实验](evaluation/quality/README.md)新增 7 个有局部事实正反例的编号，合计 92 个有练习，另 865 个尚无相应练习。新的 27 个语言组合没有加入原始规则矩阵或 6 类 Java 成绩。写入后读取实验会额外漏掉 4 个正例，因而未启用该过滤策略。

[0.14 的扩展实验](evaluation/quality/advanced.md)另增加 9 个有局部事实正反例的编号，累计 101 个有练习，仍有 856 个未覆盖。54 个[补充组合](evaluation/quality/results/advanced/facts.csv)只计对应的分析事实。目录项、语法候选、局部事实、场景分数分别统计。检查已有 ast-grep 二元表达式时，可用 `annotate --match --facts shifts --check-operator`，获得[逐条适用性标记](evaluation/quality/operator_trial.md)并保留原始记录。

[0.15 跨调用链与契约实测](evaluation/quality/contextual.md)增加 4 个有局部练习的编号，共 105 / 957。新[合并矩阵](evaluation/quality/results/contexts/overview.csv)逐格区分 666 个语法例对、6 个场景评分、75 个局部事实、263 个选定构造的范围限制和 9,517 个空缺。用 `python -B -m evaluation.quality.catalog 686 Java` 可离线查证。保留原始规则状态、正反例分母和额外送审数。

[0.16 局部存储和求值时序](evaluation/quality/lexical.md)将 Java 独立重复条件组的可定向首读判定从 25/94 提到 88/94。新增 135、192、194 三个编号的局部证据。[当期矩阵](evaluation/quality/results/lexical/overview.csv)中 108/957 个现行编号有练习。原始规则、未决、失败版本与上游测试的静默位置单独保留。

[0.17 结构事实和项目约定](evaluation/quality/structural.md)在 2,230 个冻结查询上验证了 13 种专项事实。[覆盖矩阵](evaluation/quality/results/structural/overview.csv)中 125/957 个编号有练习，79 个仅有语法正反例，40 个有局部事实对照，6 个有 Java 场景评分。每个选点与问题只取一份合格约定。其余 832 个编号继续标为空缺。

[0.18 实参来源与跨语言度量](evaluation/quality/portable.md)在 864 个冻结问题中选取 334 个独立位置做双向对照。[合并矩阵](evaluation/quality/results/portable/overview.csv)有 127/957 个编号具备练习，新增 9 个语言组合。性能改动前后重新核对了 [140 份结果](evaluation/quality/results/portable/unchanged18.json)。Linux 同机 PR 检视的中位数从 22.71 降至 21.29 毫秒。

[0.19 局部路径、声明与投影](evaluation/quality/selected.md)的 2,119 个教学查询中，450 个不同位置用于新增的 14 个语言组合。[矩阵](evaluation/quality/results/selected/overview.csv)计有 129/957 个编号具备练习。另用五组公开质量测试检查可迁移性。ESLint 的 44 个标注位置从命中 20 个到 22 个，另有 2 个未标位置被提示。计入有条件结论时分别为 39 个和 5 个。`state` PR 检视中位数 21.44 → 21.53 毫秒，未更换筛选规则。

[0.20 调用来源与度量](evaluation/quality/origins.md)统一了 Java 声明访问校验，新增静态调用返回来源和 Python 参数绑定。C、C++ 中 98 个不同的数组位置在明确要求度量整个数组的前提下，为 467 提供正反练习。[当期矩阵](evaluation/quality/results/origins/overview.csv)计有 130/957 个编号具备练习。192 次配对的 PR 中位耗时 21.71 → 20.66 毫秒，P95 为 26.36 → 27.30 毫秒。

[0.21 路径、对象与绑定](evaluation/quality/routes.md)在 PointerBench 74 对可比引用上，将新旧查询的合并答案从 22 对增加到 47 对，保留 27 对未知。在 mypy 78 个目标警告中，绑定复核提示从 32 个增加到 53 个。新增 47 个有明确前提的双向练习，[累计矩阵](evaluation/quality/results/routes/overview.csv)涉及 136/957 个编号。`state` PR 检视中位耗时 20.17 → 20.19 毫秒，64 个跨文件 Java 观察点的改动检视为 35.01 → 29.87 毫秒。

[0.22 整数存储与退出顺序](evaluation/quality/storage.md)在同一批 Java 语法候选中把位宽推导作为可选项。6 类的负场景入队数从 34,077（ast-grep）到 28,793（默认数据流）再到 27,007（位宽数据流）。新减少的 1,786 项全部来自同一方法。13,592 个正场景仍入队，逐点筛选仍会漏 25 个。[累计矩阵](evaluation/quality/results/storage/overview.csv)涉及 143/957 个编号。

[0.23 分支相关性与事件计数](evaluation/quality/partitions.md)在独立留出组把 156 个整数位置的联合精确结果从 24 个提高到 144 个。12 个保护位置中的过度断言也从 4 个增加到 8 个，单列为退步。Java 教学语料的送审结果与 0.22 位宽分析相同，`state` PR 检视的 96 对中位耗时为 20.44 → 20.42 毫秒。[累计矩阵](evaluation/quality/results/partitions/overview.csv)涉及 155/957 个编号，其中 6 个有独立场景计分。

[0.24 声明与数值推导](evaluation/quality/numeric.md)另做了只换声明表的对照。相同规则下，位宽实验的负场景送审数由 27,007 降到 26,299，正场景均保留，直接逐点筛选仍漏 25 个。默认检视未切换。增加 5 个有条件的语言组合，[矩阵](evaluation/quality/results/numeric/overview.csv)含 330 个专项事实组合。

[0.25 小型整数关系](evaluation/quality/relations.md)在单独封存的 51 题中，对 38 个有额外信息的位置给出有效约束的数量从 26 个增至 29 个，仍有 9 个未解。对象查询首次耗时下降、重复耗时上升，未增加独立计分类别。

[0.26 位置和参数](evaluation/quality/positions.md)沿调用和局部定义回溯，在 384 条预先标注的结构路径中恢复 372 条，预算下少 12 条。独立 Java 重载组 264 个可判位置的目标、返回类型和值域均相符，73 个仍缺返回表达式位置。[矩阵](evaluation/quality/results/positions/overview.csv)涉及 157/957 个编号。

[0.27 来源和局部证据](evaluation/quality/paths.md)把结构回溯扩到十种过程语法，单独检查嵌套分支、到达定义及声明约定。两组 Java 迁移练习的直接结果分别有退步和无增益，默认策略保持不变。[当版矩阵](evaluation/quality/results/paths/overview.csv)涉及 163/957 个编号，含 6 个独立计分类别。

[0.28 调用证据](evaluation/quality/calls.md)核对 Java 调用适用性和返回位置。十种过程语法可选用字面量端点以追溯更多实参路径，首次查询时间和内存开销也会增加。

[0.29 有限契约](evaluation/quality/finite.md)按给定输入域比较条件、字节次序、对象事件和双序列交错。[累计矩阵](evaluation/quality/results/finite/overview.csv)涉及 179/957 个编号，其中 6 个有独立评分，94 个有条件事实，79 个只有语法样例。新增事实不改变默认过滤策略。

[0.30 调用与条件](evaluation/quality/projections.md)区分 Java 声明和实际执行的方法，增加按需的分支写入、对象关系、类型划分和 SQL 外层结构查询。[累计矩阵](evaluation/quality/results/projections/overview.csv)涉及 186/957 个编号。6 个有独立评分，101 个有条件事实，79 个只有语法样例。固定 Java 算术实验证实，换用更复杂的求解器后送审量没有进一步下降。

[0.31 批量检视](evaluation/quality/batches.md)加入进程内 `Inspector.annotate`，复用求解器进程并校验匹配位置，提供三台机器的分项计时和可复现实验。新增字段映射契约后，[累计矩阵](evaluation/quality/results/batches/overview.csv)涉及 187/957 个编号，其中 6 个有独立评分、102 个有条件事实、79 个仅有语法样例。

[0.32 大批量查询和 Rust 实验](evaluation/quality/scaling.md)增加按声明计量的 Java 直接调用索引和 `annotate` 查询窗口。保留同一快照内的完整声明，分批释放局部分析结果。主包使用优化后的 Python 活跃变量求解器，Rust 实验独立复核。

[0.33 Java 接收者和 SQL 存储](evaluation/quality/joins.md)按字段声明区分同名成员。新增的按需查询在 72 个有限分派位置中有 54 个同时给准值和实际方法、返回位置，旧查询为 2 个。加入 SQLite 存储类条件练习后，[累计矩阵](evaluation/quality/results/joins/overview.csv)涉及 188/957 个现行编号，其中 6 个有独立评分。

[0.34 布尔结果和增量解析实验](evaluation/quality/logic.md)按显式输入域计算恒定性、首个见证和真正影响结果的输入。11 种语法的独立组首次通过 423/453。指定教学目标下，741 个来自 ast-grep 的候选保留 499 个，含 306 个无标签位置。定位漏选 6 个恒定表达式，另有 11 个超出契约上限的异常。

[0.35 局部修改与分派](evaluation/quality/updates.md)提供 `review --incremental-syntax` 和 `Inspector(..., incremental_syntax=True)`。11 种语法、三台机器每台完成 286 项等价性检查。宽改和小文件常有额外成本。Java 关联分派在独立组同时给准值和位置 72/76，4 项未决。Go 形参分组修正后，已见变体 118/130 → 130/130，保留首次记录。

[0.36 单次进入函数的联合调用次数](evaluation/quality/totals.md)按同一入口条件合并指定位置，支持十种过程语法的不同子集。首次盲测 148/188 个有界问题给出精确范围，40 个未决，另有 20 个保护用例全部拒绝。更新后[逐项矩阵](evaluation/quality/results/totals/overview.csv)含 190/957 个有练习的编号，公开场景评分仍为 6 个。

[0.37 逐项判定](evaluation/quality/decisions.md)提供 `decide` 和 `decide_many`，可区分超限、暂不支持、输入或源码问题，并为缺少分类依据的旧结果保留未决。Python 与 C 调用计数在独立确认组由 16/96 提高到 65/96，31 项仍未决。首次混合判定测试未通过，5 个不同问题的预期与结果不符。密集的 `value` 新接口有额外耗时。

[0.38 批量位置复用](evaluation/quality/packed.md)在同一文件的连续 `value` 问题间共享局部遍历。与 0.37 对照，三端各 152 个请求的完整返回一致。64 到 2,048 个不同位置的类型化接口耗时约为原 `at_many` 的 1.04 至 1.12 倍，另有小批次退步。

[0.39 指定形参来源](evaluation/quality/transfers.md)支持从接收形参反查调用与局部复制。在十种过程式语法的 120 道同构课堂题中，完整调用链与起源集合从 110 组增至 120 组。另有 40 道保护题，其中 30 道保留未决。调用方必须给出入口角色。

[0.40 共享调用路径](evaluation/quality/graphs.md)按需返回 `transfer_graph`，同一上游只存一次，保留平行边重数。24 组固定工作负载中，可完整作答的从 12 组增加到 18 组。浅层查询有额外开销，原接口和默认 PR 路径继续保留。

[0.41 局部断言](evaluation/quality/assertions.md)在 Java 617 单独计分的 94 个带标签教学方法中，34 个正例全部保留，误报从 60 降至 54。98 个断言位置中 86 个未决。[累计矩阵](evaluation/quality/results/assertions/overview.csv)涉及 192/957 个编号，其中 7 个有公开教学计分，106 个有条件事实，79 个仅有语法样例。

[0.42 稳定整数复制](evaluation/quality/stable.md)对 88 道独立 Java 算术题按需追踪局部复制和整数回绕，取值集合完全吻合的题数从 7 变为 37。双方均可回答的请求首次增加约 21% 至 23% 耗时，默认 PR 路径没有启用这一步。

[0.43 有限循环与断言](evaluation/quality/branches.md)在同一公开 Java 617 教学组保留全部 34 个正例，误报从 0.41 的 54 降至 46，另有 70 个位置未决。128 道独立题中首次抵达结果逐行正确的从 24 增至 120。增强查询额外计算了可能的后续失败。

[0.44 重复比较与分页](evaluation/quality/prepared.md)在 300 份短文件上用同一基线连续比较四个版本，含准备共节省约 16% 至 19% 的时间。单次比较没有稳定收益。8,192 条报告的默认分页输出分配峰值降低约 42%。[15 个 Java 教学组的独立对照](evaluation/quality/lesson_results.md)只有 38/310 个正例方法获得同号位置，追加可达性判断没有改变队列。

[0.45 有限断言的逐次访问与性能](evaluation/quality/visits.md)用 120 道新题核对 744 行输入，24 道题中有 75 行首次通过、后续失败。新旧答案相同。四个拒答对照按登记通过两个。358 个请求轮换顺序后，三端首次查询累计耗时下降约 23% 至 27%。固定顺序仍有分组变慢。

[0.46 多语言循环计数](evaluation/quality/nests.md)用十种语法各两套独立课堂题，核对最内层次数及全部层次的总次数。在明确预算下，两个送审队列分别从 1,140 行降至 180 行、从 240 题降至 120 题，未漏掉超预算项。50 道范围外题都拒答。[累计目录](evaluation/quality/results/nest/overview.csv)记录有练习的 193/957 个编号，7 个有公开教学计分，107 个有条件事实，79 个仅有语法例对。

[0.47 序列与别名](evaluation/quality/palettes.md)对相同的 330 个课堂数组读点，原 `state` 精确确定 210 个整数，新 `sequence_state` 确定 330 个。另有 36 个 SQL 投影和 41 个保护位置。首次查询更快，重复查询开销上升。三个显式约定为[累计目录](evaluation/quality/results/palette/overview.csv)补充了 15 个条件事实格。有练习的编号为 196/957，其中 7 个有公开教学计分、110 个有条件事实、79 个仅有语法例对。

[0.48 重复查询与 PR 结果隔离](evaluation/quality/isolation.md)在 11 种语法的课堂对照中，单查 `syntax` 时，未改目标因另一文件出错而送审的报告从 33 份降至 0 份，33 份改动全部保留。512 个不同位置的三份报告合计快约 10% 到 17%，但第三份本身慢约 1% 到 20%，独立可变结果也增加内存。不改变 0.47 的目录或规则。

[0.49 Java 断言与整数](evaluation/quality/brush.md)为 `finite_assertions` 增加本类常量、结构化循环和 Java 32 位整数选项。独立课堂题送审从 192 降至 106，首次查询耗时增至约 3.2–3.8 倍。SARD 111 仍有 70/98 个断言未决，送审方法数未变。默认检视不启用这些选项。

[0.50 只生成待审明细](evaluation/quality/pending.md)让 `review` 的两种上下文输出跳过已确认不变的明细构造。512 条命中中只有 1 条待审时，三台设备的成对耗时中位比下降约 2% 到 3%。128 处各命中 4 次、合计 4 条待审时下降约 16% 到 19%。完整报告仍是默认 API 输出。

[0.51 行宽与列关系](evaluation/quality/tiles.md)在 11 种语法上用相同的序列定位规则核对 288 道课堂题和 36 道保护题。显式约定四项检查时，待审从 288 减到 230，未漏掉违反任一条件的题。首查的成对中位耗时比为 0.99 到 1.06，复查为 1.18 到 1.27。[累计目录](evaluation/quality/results/tiles/overview.csv)有练习的编号为 199/957，其中 7 个有公开教学计分、113 个有条件事实、79 个仅有语法例对。

[0.52 显式 Java 类绑定](evaluation/quality/chalk.md)让有限断言在给定其他类源码时读取公开常量和简单静态助手。96 道独立多文件题从全部未决变为全部精确，8 道保护题均保留未决。原先快速拒答的场景，首查开销增加至约 2.28–2.64 倍。默认 PR 路径和 0.51 的目录不变。

[0.53 直接返回形参](evaluation/quality/picks.md)在六种语法中保留分支里的对象身份。216 个普通题从未决变为精确，按可能共享的条件从 216 个送审点中排除 72 个，24 个保护题仍未决。新选项的首查开销为原查询的 1.35 至 1.39 倍。

[0.54 Java 跨文件常量](evaluation/quality/swatch.md)允许只选择其他类中需要的不可变字段。SARD 111 的 94 个带标签方法里，原规则送审 94 个，上一档送审 80 个，显式提供声明后送审 76 个。34 个正例都保留，仍有 42 个误报。公开组首次查询耗时增加 36% 至 38%，归档读入另计。

[0.55 稀疏修改的作用域配对](evaluation/quality/pair.md)只为未匹配项建立回退索引。512 个表达式改一处，三台设备的 Python 分配峰值各减少约 27 KiB。`state` PR 中位数从 19.212 ms 变为 19.188 ms，尚无普遍加速的证据。

[0.56 跨函数跟踪显式票据](evaluation/quality/badge.md)从指定使用点回看实际返回的参数。十种语法的 240 道课堂题中少送审 80 道，40 项保护仍拒答。启用后首次查询的配对耗时比为 1.58 至 1.70。默认检视不启用这项契约。

[0.57 复用 Java 类头检查结果](evaluation/quality/reuse.md)保留每份快照内最多 9 份成功核对的声明信息。同类 32 个查询、12 个无关方法时，首批耗时的配对中位比在三台设备上为 0.62、0.64、0.41。单个查询和重复查询有变慢的组合。

[0.58 按调用点追踪返回来源](evaluation/quality/axis.md)在 10 种语法的 240 道绘画题中找回 360 条路径，40 道保护题均拒答。只在需要时开启。相比在调用处停止的默认查询，首查耗时约 1.55–1.61 倍，重复查询约 8.83–9.35 倍。

[0.59 事件状态与分支判断](evaluation/quality/gouache.md)在同一组输入和到达路径上核对两者是否一致。240 道课堂题精确 216 道，24 道缺少包声明的 Go 题未决，队列反例从 130 减至 13。完整 Go 文件的独立复核另计。

[0.60 Java 当前接收者方法](evaluation/quality/pigment.md)在声明可确定且只有一条纯返回语句时展开实例方法。96 道专项题均解出，16 道保护题均拒答。公开教学组仍有 62 个未决位置，未新增排除。

[0.61 JavaScript 位表达式](evaluation/quality/number.md)增加独立表达式选项。Test262 七个目录的 7,003 个已知整数位置中，61 个正确，6,942 个未决。其中 6,175 个受整文件预算限制。

[0.62 混合查询与类型比较](evaluation/quality/wire.md)支持逐行选择事实、锚点和契约。超长请求或文本不匹配只影响当行。PR 检视在比较列表和对象时也会区分嵌套的布尔值与整数。

[0.63 SQLite 标量](evaluation/quality/tint.md)在 182 道课堂题上由 79 道正确增至 173 道，官方子集由 11/16 增至 12/16。两套解析器有 8 处投影位置不一致，全部计入漏定位。扩展查询单独开启。

[0.64 Java 多步偏移](evaluation/quality/ruler.md)逐段检查数值提升与整数回绕。96 道独立题中，精确取值集合从 36 道增至 72 道，其余 24 道仍偏宽。

[0.65 逐层转发的对象身份](evaluation/quality/pastel.md)在每层调用中跟踪实参与形参的对应。240 道课堂题精确 216 道，待检视从 240 减至 185。24 道 Go 普通题仍未决。

[0.66 相同问题的复查](evaluation/quality/glaze.md)保留同快照内有界的直接形参返回结果。既有 280 个查询复查耗时下降约 65% 至 66%，首次 Python 分配峰值增加 17.4%。

[0.67 同批事件查询](evaluation/quality/hue.md)先校验每项选项，只复用成功答复，意外求解错误会向调用方暴露。192 项仅含六种请求时首查耗时下降约 67% 到 69%，全不同时增加约 4% 到 8%。

[0.68 局部表达式组成](evaluation/quality/ochre.md)从读取追溯每个操作数及备选定义。384 道普通题中可确认仅有字面量参与的从 9 道增至 192 道。条件仍可影响取值。显式开启后，三台设备的复查配对耗时中位比均大于 1。

[0.69 Java 条件真值](evaluation/quality/umber.md)在 SARD 111 已用回归组的 94 个方法中，把待审从 76 个降至 34 个，保留全部 34 个正例。16 处路径未决仍保留。显式开启后，单独查询公开组条件的复查耗时约为原来的 2.00 至 2.36 倍。

[0.70 合并测量](evaluation/quality/atlas.md)在十种过程语法的 240 对受控 PR 中，显式跟踪返回的形参后，待审从 240 对降到 120 对，需复核的 120 对都保留。该选项耗时约为停在调用处的 1.5 倍。仍有 60 对未决。两组保护题没有通过，未登记对应的条件事实。

[按 CWE 编号、抽象层级和语法查证据缺口](evaluation/quality/gaps.md)。这个索引保留每项的证据级别、适用限制和原表位置。

[0.330 跨文件切片](docs/text-window.zh.md#在辅助函数里截取标题) 可在十种过程语法下展开纯函数返回，记录实参、形参、裁剪位置及返回位置。只改辅助函数的 PR 也会重算原命中。

[0.329 数组来源和位置](docs/pointer-origin.zh.md) 在 C 和 C++ 中追踪固定数组、指针复制、偏移及条件重绑。可选中整个调用或 ast-grep 捕获的减法表达式，按到达的输入分组说明两个位置是否同源。

[0.328 切片的内容与边界](docs/text-window.zh.md) 用 11 种语法核对原始和保留长度，单独识别 UTF‑8、UTF‑16 切点是否落在字符内部。

[0.327 可空值的调用来源](docs/optional-value.zh.md#从形参倒查多处调用) 按实参位置反查同文件或跨文件入口。每条调用路径单独解释来源和可达组合，支持重复传参、嵌套转发和返回值选择。

[0.326 条件与初始化](docs/assignment.zh.md) 从实参回看赋值与提前退出，区分显式写入、语言初值和未赋值，并给出输入组合与对应定义。

[0.325 逐跳来源证据](docs/origin-paths.zh.md) 给 `review` 加 `--explain-origins`，让模型看到实参、形参、定义、返回和具体调用位置。跨文件改动优先显示变化路径。

[0.324 可空返回与跨文件传递](docs/optional-value.zh.md#追到辅助函数) 按调用位置绑定实参和返回值，支持多层备用值选择。只修改辅助函数也能重新判断原调用。

[0.323 可空实参](docs/optional-value.zh.md) 从完整调用追溯可空返回值，按每次调用区分来源，保留别名关系、重绑、组合判断和提前返回的影响。

[0.322 PR 增量命中](docs/pr-guide.zh.md#新版只扫变动文件) 用 `review-scope` 列出新版要扫的文件，用 `review --after-changes` 接上已有基线，保留未改调用处的跨文件影响。

[0.321 条件跨过程传递](docs/object-sharing.zh.md#把开关传给辅助函数) 在同一组输入下追踪多次调用及提前返回，列出触发共享和写入的输入。

[0.320 异常声明与覆盖关系](evaluation/quality/exception_declarations.md) 按类型层次判定 Java 和 Python 的通用声明、前序捕获覆盖和剩余类型。

[0.319 字典和对象字段](docs/object-sharing.zh.md#字典和对象字段) 经固定键和成员追踪读写、浅复制和内容比较。附[仅改辅助函数的 Java PR](docs/object-sharing.zh.md#只改辅助函数的-pr)。

[0.318 Go 切片区间](docs/object-sharing.zh.md#go-切片区间) 合成嵌套视图的偏移，比较当前可见元素并重放重叠区间的 `copy`。

[0.317 引用和内容比较](evaluation/quality/content_comparison.md) 给出比较表达式的实际值与约定值，定位第一处不同的元素、形状或长度。

[0.316 浅复制与末尾更新](docs/object-sharing.zh.md#浅复制与末尾更新) 区分新容器与复用的行，按求值顺序跟踪追加、取出和移除。

[0.315 间接下标](docs/object-sharing.zh.md#间接下标) 从局部整数、元素、形参、返回值和数组长度还原具体的读写位置。

[0.314 对象写入历史](evaluation/quality/palette_writes.md) 按标记时的对象身份识别指定角色及其下游函数写入，覆盖改写后又恢复原值的情况。

[0.313 跨函数对象共享](docs/object-sharing.zh.md#经过辅助函数的对象) 支持七种语法的同文件和跨文件调用，区分参数改绑、元素写入与返回对象。

[0.312 异常处理路径](evaluation/quality/handler_response.md) 区分空处理体、无响应地走到结尾、显式返回和重新抛出，给出触发路径的布尔输入。

[0.311 跨文件追加与对象别名](docs/caller-components.zh.md#追加函数在另一个文件) 在调用处绑定实际对象，按顺序应用多层辅助函数的写入，保留每段常量所属的文件和位置。

[0.310 局部容器与跨文件调用](docs/caller-components.zh.md#跨文件传递拼好的文本) 区分别名追加和重绑，按保存时刻追踪文本来源，再比较两版实参。

[0.309 分支与跨文件实参](evaluation/quality/switch_dispatch.md#实参在分支里怎样改变) 追踪 `switch` 对后续赋值、调用及返回值的影响，即使 PR 只改了上游文件也能比较同一输入的变化。

[0.308 分支覆盖与贯穿](evaluation/quality/switch_dispatch.md) 从整数输入倒查 `switch` 的未匹配值与可行贯穿路径，给出触发输入和到达的分支。

[0.307 局部变量的使用范围](evaluation/quality/local_scope.md) 按绑定区分同名变量，给出所有直接读写共同需要的最小代码块，并标出循环和遮蔽边界。

[0.306 两版开放输入比较](docs/paired-text.zh.md#跨文件调用在相同输入下有没有变化) 让 `text-change` 在同一路径、同一组输入上核对实参内容和调用可达性。

[0.305 模板插值和拼接调用](docs/caller-components.zh.md#模板插值和拼接调用) 支持 Python f-string、JS 系模板和 Java `String.concat`，可追到调用方或辅助函数中的插值项。

[0.304 分支选择比较值](docs/caller-components.zh.md#同一分支选择比较值与结果) 保留比较值和结果之间的路径关联，支持多种文本判断及嵌套条件。

[0.303 固定值上游的可达条件](docs/caller-components.zh.md#固定值上游的可达条件) 继续检查无参中转及只影响可达性的调用，跨调用校验同一形参的类型。

[0.302 局部比较值](docs/caller-components.zh.md#比较值来自局部赋值) 能在实际读取处还原由局部变量拼出的固定比较值，并给出定义行。

[0.301 已计算的条件](docs/caller-components.zh.md#把判断存进局部变量或交给辅助函数) 支持将判断存入局部变量、跨文件传递和从辅助函数返回，附一组可运行的 Java 标题示例。

[0.300 布尔控制与文本来源](docs/caller-components.zh.md#布尔控制与文本来源) 在同一条调用路径分别说明哪些参数提供文字、决定分支和真正改变结果。

[0.299 条件块与提前返回](docs/caller-components.zh.md#条件块内提前返回) 支持跨文件辅助函数中的连续返回、嵌套选择和显式兜底分支，包含 Go。

[0.298 辅助函数的条件返回](docs/caller-components.zh.md#辅助函数根据实参选择返回值) 为每次调用分别绑定条件，支持跨文件文本返回、嵌套使用和调用方再次判断。

[0.297 条件表达式](docs/caller-components.zh.md#条件写在表达式里) 对局部计算和实参中的三元表达式分别求值，将嵌套选择与后续检查关联。

[0.296 文本分支合流](docs/caller-components.zh.md#两个分支都改写同一变量) 从目标实参回看条件写入，把同一条路径上的多个片段放在一起比较，识别只通过分支影响结果的输入。

[0.295 倒查条件里的局部计算](docs/caller-components.zh.md#条件检查的是副本时) 追踪判断时读取的副本、拼接和直接返回值，分清条件与实际传参各自依赖的输入。

[0.294 条件控制的文本键](evaluation/quality/ordered_keys.md#受条件控制的文本键) 按同一组布尔输入对齐文本值，识别局部赋值、条件选择和提前返回对重复键的影响。

[0.293 同次调用中的重复键](evaluation/quality/ordered_keys.md) 在对应的输入和调用路径上比较多个实参，列出冲突位置和首个输入见证。

[0.292 跨文件整数表达式复用](evaluation/quality/reused_mix.md#跨文件的纯整数辅助函数) 逐次绑定实参，展开纯函数的局部计算和嵌套返回，比较存量结果与选中的表达式。

[0.291 整数表达式复用](evaluation/quality/reused_mix.md) 按结构路径追踪已存结果、复制、覆盖和作用域，分开报告所有路径和部分路径上的可用性。

[0.290 函数内求值条件](evaluation/quality/marker_gate.md#追踪调用前面的控制流) 合并提前退出、各分支的局部布尔值和表达式内的求值时机。

[0.289 短路与求值位置](evaluation/quality/marker_gate.md) 检查选定读取或调用在什么输入下会发生，并给出多执行和少执行的例子。

[0.288 每次写入的读取路径](evaluation/quality/stroke_lifetime.md) 区分从未读、可能读与必读，并报告覆盖和退出位置。原实验中的未知项分歧单独保留。

[0.287 返回值转交](evaluation/quality/brush_receipt.md#把整数返回给上层处理) 可沿直接调用点向上核对每个调用方是否检查结果，并给出跨文件路径。

[0.286 合并调用方的文字条件](docs/caller-components.zh.md#只有一部分输入能到达调用时) 从命中沿调用链求出能到达的文字，分开报告值依赖和条件依赖。

[0.285 返回值是否被检查](evaluation/quality/brush_receipt.md) 追踪整数返回值及其副本，列出未经检查即丢弃、被覆盖或退出的路径。

[0.284 带接收者的文字实参](docs/caller-components.zh.md#从带接收者的调用开始) 支持从单段限定调用倒查参数，比较 PR 时核对调用目标和实参位置。

[0.283 从命中自动发现开放输入](docs/caller-components.zh.md) 无需先指定入口，列出每个形参的文件、声明位置及其能否独立改变最终文字。

[0.282 哪个入口参数能改变结果](docs/caller-components.zh.md) 支持指定跨文件入口和参数位置，比较完整文字或指定字符属性。

[0.281 按调用方比较文字](docs/caller-components.zh.md) 同一命中可有多个常量来源，`text-change` 按函数链比较两版，给出首条变化路径。

[0.280 原生文字转交](docs/caller-components.zh.md) 支持 C/C++ 的只读文字原型和 Rust 文件模块，十种过程语法现可使用 `linkage` 跨文件倒查。

[0.279 跨文件文字来源](docs/caller-components.zh.md) 显式解析辅助函数和调用方，保留每次调用的参数绑定和来源文件，支持只改辅助文件的 PR 对比。

[0.278 检查实际返回值](evaluation/quality/paint_status.md) 让 `condition_state` 按辅助函数的返回值核对分支条件，能指出首个不符的输入、实际返回值和预期分支。

[0.277 返回和局部赋值中的调用](docs/integer-callers.zh.md) 直接支持 `return emit(x)` 和 `v = emit(x)`，可沿上游返回和初始化继续倒查。

[0.276 具名方法的实参](docs/integer-callers.zh.md) 支持 `canvas.emit(x)` 和部分语言的 `Canvas::emit(x)`，跨版比较会核对调用名称。

[0.275 指定输入能改变哪个实参](docs/input-influence.zh.md) 支持整数输入和 ast-grep 捕获，在同一调用路径上分别判断实参值和到达性变化。

[0.274 多实参联合约束](evaluation/quality/swatch_window.md) 保持入口和实际调用的参数组合，检查范围、总和、顺序与位置关系，按原始输入给出首个违反示例。

[0.273 固定入口与多路径 PR](docs/integer-callers.zh.md#无参入口和跨版对齐) 每条无参调用路径只计一次。用调用链身份对齐多条路径，并为无法消歧的重复调用保留复核。

[0.272 从形参跨文件倒查](docs/integer-callers.zh.md) 由一条 ast-grep 捕获回到调用方，十种语法支持在调用链上组合守卫、多个实参和辅助函数返回。

[0.271 SQL 投影](evaluation/quality/ink_ratio.md) 先按 WHERE 区分通过、未通过和空值导致的未知，再检查除数、范围及公式。支持同一行过滤条件的 PR 对照。

[0.270 十种语法的跨文件求解](docs/integer-helpers.zh.md) 补齐 C、C++、Rust 的整数辅助函数，统一验证仅改定义文件、等价重写和移除依赖三类 PR。

[0.269 跨文件整数辅助函数](docs/integer-helpers.zh.md) 让范围和条件查询跟进其他文件的辅助函数，PR 只改定义文件也能定位实参变化。

[0.268 比较条件](evaluation/quality/hue_compare.md) 按每个到达的原始输入核对预期比较式，提供首个差异、真假值及 SQL UNKNOWN。

[0.267 循环内取值](evaluation/quality/range_visits.md) 在显式无副作用标记处记录每个输入的参数序列。PR 可报告第几次取值发生变化。

[0.266 计数循环](evaluation/quality/range_counted.md) 在十种语法上跟踪计数器、迭代区间和循环退出后的变量，区分 `continue` 与 `break`。

[0.265 调用可达性](evaluation/quality/tile_arrival.md) 在指定输入域内独立判断有多少输入能到达调用，区分确实没有到达与求解失败。

[0.264 循环后的数据](evaluation/quality/range_loops.md) 在有限整数域处理条件循环、局部复合更新、嵌套、提前返回与循环控制。

[0.263 有限整数域](evaluation/quality/range_finite.md) 对小范围非线性乘积、取余与整除逐输入求值，可用于条件、下标、断言和公式。

[0.262 算术规格核对](evaluation/quality/tile_formula.md) 在可达输入上比较目标公式和实际计算，给出不一致的数量、首个反例和两侧的值。

[0.261 整数变化队列](docs/integer-change.zh.md) 对齐两版的同一输入，分别统计可达性和值的变化，给出首个差异。

[0.260 断言条件](evaluation/quality/drawing_assert.md) 对启用的单条件断言给出可能失败的输入数和第一例，支持 C、C++、Rust、Java、Python。

[0.259 条件真值分区](evaluation/quality/tone_condition.md) 计算到达 `if` 或 SQL `WHERE` 的整数输入有多少会得到真、假或 SQL 未知，按条件是否恒定筛选。

[0.258 表达式位置](evaluation/quality/range_locations.md) 允许直接选中局部右值、显式返回值或 Rust 函数尾表达式，复用区间、下标和除数判定。

[0.257 除数零值判定](evaluation/quality/scale_divisor.md) 针对每段可达整数计算零值的数量，并给出一组入口值和路径。

[0.256 零基下标](evaluation/quality/tile_index.md) 从局部数组及别名推出长度，对到达下标表达式的各段输入分别核对上下界。

[0.255 捕获实参](evaluation/quality/range_capture.md) 直接使用已有 ast-grep 参数捕获，演示只改调用方条件时的 PR 判定。

[0.254 从实参反查调用方](evaluation/quality/range_callers.md) 逐条检查本文件的直接调用路径，保留各实参对同一入口值的依赖。

[0.253 同文件整数函数](evaluation/quality/range_helpers.md) 可继续追踪参数计算和条件里的本地调用，核对每条可达的返回路径。

[0.252 整数范围与可达输入](evaluation/quality/shade_guard.md) 逐段计算分支和提前返回对实参范围的影响，另支持单整数列 SQL 过滤。

[0.251 布尔逻辑契约](evaluation/quality/palette_logic.md) 对照预期逻辑检查十种过程式语法和 SQL，区分真值与放行集合差异。

[0.250 分支内的数组写入和别名](evaluation/quality/storage_branches.md) 保留重复条件的关联，按输入组合核对到达调用的每条路径。

[0.249 Rust 和 Go 固定数组](evaluation/quality/fixed_handoff.md) 区分传值复制、指针、切片视图和显式借用。

[0.248 按两个实参位置比较存储](docs/object-sharing.zh.md) 无需写死局部变量名，附 Java 实际扫描和两条独立队列示例。

[0.247 C/C++ 数组共享](evaluation/quality/native_sharing.md) 追踪指针复制、改绑和有效下标地址，在调用和返回处比较存储身份。

[0.246 一条命中检查多个问题](evaluation/quality/review_questions.md) 同一条 ast-grep 记录可分别核对多个实参或契约，未决问题单独留队。

[0.245 调用实参上的序列边界](evaluation/quality/sequence_argument.md) 直接使用 ast-grep 的数组捕获，在调用前核对同次调用提供的长度。

[0.244 跨过程数组写入](evaluation/quality/sequence_helpers.md) 沿本地助手映射实参与形参，区分共享、复制和可变借用。

[0.243 终止标记和显式计数](evaluation/quality/sequence_boundary.md) 从最终读取倒查共享写入和值复制，区分窗口内标记缺失、提前和延后。

[0.242 源码模式的语言包含关系](evaluation/quality/pattern_delta.md) 分别判定多收和少收，给出各分支两个方向的最短差异长度。

[0.241 回调中途插入](evaluation/quality/callback_interrupt.md) 核对读取到提交之间的干扰和同键区间重入，提供插入点及结束位置。

[0.240 同批复用 Java 入口分析](evaluation/quality/visit_batch.md) 在共用入口的 16 个观察点上，两端中位耗时减少约 85%，另复核了 148 个公开位置的证据。

[0.239 Java 同次调用实参身份](evaluation/quality/qilin.md) 在 57 个独立留出的别名教学点上，符合标注的从 7 个增至 34 个，23 个未知。全体 148 个位置有 1 个相反判断。

[0.238 按批复用资源调用关系](evaluation/quality/keyed_batch.md) 在相同入口的 20 处命中上，两端五次复核中位数下降约 62% 到 69%。

[0.237 同一位置的多次资源访问](evaluation/quality/keyed_routes.md) 从指定入口传递实参和资源状态，保留每次调用效果，区分不可达与未知。

[0.236 按资源键回查状态](evaluation/quality/keyed_protocol.md) 在零测试和直接助手中保留相同形参的一致性，并核对不同形参恰好相等的情况。

[0.235 联合输入的完整文本](evaluation/quality/joint_words.md) 识别多个输入一起变动、拼接后却逐字不变的情况。

[0.234 双回调交错调度](evaluation/quality/callback_schedule.md) 检查两个访问能否同时就绪，或两条路径是否会相互等待。

[0.233 双回调资源访问](evaluation/quality/callback_overlap.md) 按回调独立输入、访问时的持锁集合或单向屏蔽，筛查同键且含写入的访问对。

[0.232 Java 调用目标声明](evaluation/quality/entry_modifier.md) 核对七种显式方法修饰符，可在没有方法体的情况下核实本地方法声明。

[0.231 多次调用的异常来源](evaluation/quality/nested_escape.md) 可从选中调用追到指定入口，区分原样重抛与同类型新异常，按零测试组合统计访问次数。

[0.230 批量复用入口路径](evaluation/quality/entry_batch.md) 同一方法的多个选点可共享入口查找，每个选点仍独立校验与出具证据。

[0.229 Java 入口与外部类型操作](evaluation/quality/entry_use.md) 结合导入和反向调用图，区分同名类型与不连通入口。新增 8 个 Java 条件事实。

[0.228 Java 实例入口](evaluation/quality/exact_receiver.md) 可在接收者实际类已知时，追踪同一个对象上的直接调用关系与文本参数。

[0.227 条件来源与输出来源](evaluation/quality/gated_words.md) 可将只控制是否调用的文本参数放进同一轮倒查。按调用分别报告两类来源。

[0.226 实参可变性与长度条件](evaluation/quality/length_words.md) 按源码语言的长度单位联立前缀、后缀及范围判断，支持空串和多个关联实参。

[0.225 先还原源码转义再比较接收策略](evaluation/quality/form_spelling.md) 在 `text_acceptance` 增加可选 `literals=common`，与普通字面量的求解结果和缓存隔离。

[0.224 比较百分号解码与表单策略](evaluation/quality/form.md) 先拼接源码片段再比较处理顺序，可核对有序重复字段、数量及未声明名字，附 WPT 独立对照。

[0.223 倒查 C、C++ 整数运算](evaluation/quality/int_event.md) 追踪传参、返回和赋值中的类型变化，区分小整数提升、回绕、变窄损失及移位距离。

[0.222 在 PostgreSQL 投影中核对浮点误差](evaluation/quality/precision_sql.md) 支持显式浮点转换、列别名及多级 CTE。同一列重复引用共享求解步骤，精度或范围不明确时保留。

[0.221 调用处的浮点误差](evaluation/quality/precision.md)比较精确数学值和每步存储后的值，按给定容差筛选。包含十种过程语法及独立的 CPython 数据对照。

[0.220 异常的跨过程来源](evaluation/quality/escape.md)区分原样重抛、替换和同一助手的多次调用。一次批量查询可复用相同的过程摘要。

[0.219 显式异常和清理](evaluation/quality/brush_unwind.md)检查分支、提前返回和捕获后的对象释放。可回放清理块覆盖或恢复原退出的顺序。

[0.218 C、C++ 和 Rust 句柄](evaluation/quality/native_key.md)延续对具名写入的追踪。用显式的创建和写入约定区分复制、重新绑定与不同对象的历史。

[0.217 写入的字段名](evaluation/quality/key_write.md) · 沿别名和助手找出最终传入对象实际经历的写入，对照不同名称输入。

[0.216 SQL 有限输入](evaluation/quality/choice_column.md) · 对照声明的输入列、行过滤和实际投影元组。

[0.215 有限输入与实参控制](evaluation/quality/dial_choice.md) · 固定其他形参，对照两次到达同一调用时实际传入的值，支持多位置联合约束。

[0.214 同一契约的批量复核](evaluation/quality/document_batch.md) · 多个位置共享解析结果，每个位置独立确认取值和证据。

[0.213 文档内引用](evaluation/quality/shape_documents.md) · 在声明了 2020-12 方言的结构契约中解析同文档资源、锚点和有界递归。

[0.212 回调内的可达操作](evaluation/quality/pigment_callback.md) · 从注册位置解析回调，沿条件和直接助手检查指定操作。

[0.211 回调注册](evaluation/quality/ribbon_callback.md) · 从一次注册出发，检查同一路径中同一函数是否还注册到别的频道。

[0.210 输入变化与文字性质](evaluation/quality/writer_words.md) 对辅助函数写入的文字区分来源、内容变化和约束命中。

[0.209 多个位置共享写入计划](evaluation/quality/caption_batch.md) 按声明和形参角色复用辅助函数分析，每个命中按实际对象重新绑定。

[0.208 辅助函数写入局部容器](evaluation/quality/caption_write.md) 按实参身份展开追加顺序，保留早先已取出的文字。

[0.207 字段名与文本模式](evaluation/quality/shape_patterns.md) 对每个不同字符串一次性计算匹配位，支持同一个键命中多项约束。

[0.206 字段与数组项组合检查](evaluation/quality/shape_coverage.md) 只沿文档内引用求解，分开计算每条成功路径检查过哪些成员。

[0.205 普通退出与释放义务](evaluation/quality/pencil_exit.md) 从指定取得点追踪对象在提前返回、别名改写和辅助调用中的去向。

[0.204 Java 实参对象图](evaluation/quality/paint_object.md) 追踪辅助函数返回、别名和条件下实际传入的对象，沿默认字段给出证据。

[0.203 Java 父方法调用](evaluation/quality/panel_hook.md) 核对每个可达的正常出口，附固定命中数的快照规模测试。

[0.202 Java 跨文件父类](evaluation/quality/panel_base.md) 按包和显式导入核对继承关系与当前类声明的字段。

[0.201 SQL 整数关系](evaluation/quality/pen_sql.md) 从投影调用沿列别名和 CTE 倒查多个实参，共用同一个输入域。

[0.200 计数与后续参数](evaluation/quality/pen_tail.md) 倒查计数实参，检验固定前缀之后的显式位置是否够用。

[0.199 同一位置的多个问题](evaluation/quality/overlap.md) 在 PR 检视中共享兼容的源码路径，独立保留每个问题的证据与队列。

[0.197–0.198 JSON 文本与读取差异](evaluation/quality/ink_json.md) 按完整的分支实参检查语法、重复键、类型与接收端解释。

[0.196 条件相关的跨函数写入](evaluation/quality/ink_route.md) 在同一组布尔输入下追踪别名、辅助函数、提前退出和调用实参。

[0.195 集合、别名和构造调用](evaluation/quality/ink_layout.md) 增加 Java、Go、SQL、C、C++、Rust 的显式输入布局。

[0.194 值相等与数值约束](evaluation/quality/shape_equality.md) 检查常量、枚举、数组去重和数值区间，保留分组对照与失败候选。

[0.193 调用实参结构](evaluation/quality/ink_shape.md) 按显式约束区分缺键、空值、类型和嵌套集合，支持五种语法。

[0.192 宽区间循环次数](evaluation/quality/strip_interval.md) 用至多九段公式表达大范围入口，不逐个枚举。

[0.191 入口值与循环进度](evaluation/quality/strip_loop.md) 按指定的整数输入域计算实际轮数、提前返回、状态重复和循环体中的写回。

[0.190 损坏文件的局部上下文](evaluation/quality/fragment_context.md) 可核对语法完好声明中的命中。所有文件错误与复核项原样保留。

[0.189 返回位置和对象存储期](evaluation/quality/paper_region.md) 在 C 和 C++ 中联合跟踪别名、偏移及辅助调用的实参，分别判断对象来源和尾后位置。

[0.188 C++ 局部名字与类型绑定](evaluation/quality/named_class.md) 可从前向声明链接到同域定义，并按明确实例解析单类型模板基类。

[0.187 类继承图](evaluation/quality/class_chart.md) 支持七种语法的深度和直接子类数，C++ 另可检视[抽象基类和有效虚析构](evaluation/quality/virtual_class.md)。

[0.186 多处编辑的配对提示](evaluation/quality/sketch_anchor.md) 可选地将前后互为唯一的调用并排显示，保留所有复核要求。

[0.185 多规则 PR 检视](evaluation/quality/mixed_review.md) 在一对快照上按规则选择事实和队列。34 文件的混合问题练习较逐规则调用节省约 27% 检视时间。

[0.184 同一次调用的去向和正文](evaluation/quality/routed_text.md) 将有条件的字段复制与无条件的参数依赖分开，支持 C、C++、Rust 的连续只读调用。

[0.183 递归是否有界](evaluation/quality/boolean_descent.md) 在十种语法上按输入区分调用状态重复和正常退出。160 个标注点中，60 个全返回、60 个存在循环，40 个未知保留。

[0.182 Java 活动调用状态](evaluation/quality/recursive_heap.md) 识别同构可达堆上的再次下降。PointerBench 多解释了 2 对无法正常到达的原因，别名评分保留原口径。

[0.181 原文影响](evaluation/quality/exact_words.md) 可直接判断只改一个指定输入能否改变最终文本。附[完整 PR 示例](docs/pr-guide.zh.md#直接问指定参数能否改变最终文本)。

[0.180 指定入口参数的影响](evaluation/quality/word_slots.md) 固定其他输入并保持调用组合。1,050 个候选中保留 930 个。

[0.179 文本状态投影](evaluation/quality/word_cost.md) 在 616 个指定位置上，常规未知从 126 个降至 0，原有 336 题判定不变。

[0.178 文本的局部分支](evaluation/quality/guard_words.md) 把目标调用处的相等、前后缀和包含条件带入求解。739 个候选中保留 627 个。

[0.177 本地容器与文本判定](evaluation/quality/stored_words.md) 支持七种语法的追加、别名和物化时点。336 个既定位置中有 224 个留审。

[0.176 开放文本参数](evaluation/quality/open_words.md) 保留调用方和同源读取之间的关联。画带题 1,260 个候选中 1,100 个留审，包含全部 780 个未标注调用。

[0.175 乘积区间](evaluation/quality/product_ranges.md) 在联合约束中支持不同输入相乘，保留同源读取相关性。画板题的 570 个候选中有 410 个留审。

[0.174 跨函数动作](evaluation/quality/event_helpers.md) 允许布尔实参、辅助函数内分支和提前返回。两种等价改写共 2,160 个检查点，Linux 与 Windows 逐题一致。

[0.173 视图调用分类](evaluation/quality/view_roles.md) 可在完整调用批次中单独核对辅助动作，4,850 个历史调用的队列从 4,530 降到 1,060，960 个观察点完整回答不变。

[0.172 同主多视图](evaluation/quality/view_obligations.md) 支持单独撤回、整组更新和比较指定时刻之前的对象。240 个课堂检查点覆盖 20 个条件事实格。

[0.171 PostgreSQL 列绑定](evaluation/quality/postgres_bindings.md) 支持共同连接列、双引号列名和单层查询括号。SQLLineage 公开断言一致 88 → 93，未知 11 → 6，分歧仍为 6。

[0.170 辅助动作与目标关联](evaluation/quality/event_roles.md) 复用 4,150 个调用位置，将 1,990 个动作并入对应的已核实证据。送审 3,790 → 1,800，标注点决定不变。

[0.169 观察点的前置条件](evaluation/quality/event_requirement.md) 逆向求出不满足动作协议的输入，队列按行正向重放。九种教学约定增加 90 个条件事实。

[0.168 局部布尔值与分支写回](evaluation/quality/local_flags.md) 在十种语法中按输入行跟踪变量。两个等价改写各从 280 道留审降到 163 道，24 道缺少包子句的 Go 题仍未知。

[0.167 Java 隐式接收对象和递归](evaluation/quality/completion_heap.md) 区分未到达、调用超限和缺少证据。公开题新增 3 对确认未正常到达，别名评分未变。

[0.166 Java 容器遍历](evaluation/quality/encounter.md) 按具体类型保留顺序、重复项和提前退出。PointerBench 合并后 63/74 对一致，1 对与无序集合标签有分歧，10 对未知。

[0.165 在辅助函数中派生视图](evaluation/quality/view_helpers.md) 按调用重新分配身份，同时保留版本与事件顺序。两种改写各 560 个位置，分别保留 370 个。

[0.164 派生视图与版本](evaluation/quality/view_frames.md) 将原画、别名和嵌套视图区分开。十种语法 720 题，增加六个编号的十格条件练习。

[0.163 按观察点分流对象操作](evaluation/quality/inventory_roles.md) 复用 7,780 条完整调用，按声明核实 4,250 个辅助步骤，原队列 7,100 → 2,850。

[0.162 分支中的对象身份、归还和成本](evaluation/quality/branch_inventory.md) 为七种问题增加 `branches="zero-tests"`。十种语法 560 个常规位置全部答对，280 个保护位置继续留审。

[0.161 Go 名称操作与多值赋值](evaluation/quality/go_path.md) 在 `transforms="literal"` 下保留同一输入的多个返回值，支持局部交换。两平台公开数据表答对 0 → 89，89 个同名非标准包均保留。

[0.160 分层名称的条件比较](evaluation/quality/album_names.md) 15 个主题、11 种语法。2,280 个候选中保留 1,620 个，包含全部 300 个未标注位置和 330 个保护位置。

[0.159 批量实参追踪](evaluation/quality/origin_batch.md) 在 96 个位置上复用已验证的作用域。双版 PR 在 Linux 上从 96.7 降至 76.0 毫秒，Windows 从 235.5 降至 182.1 毫秒。

[0.158 C、C++ 和 Rust 的文字实参来源](evaluation/quality/native_caption.md) 增加只读声明与跨函数直接转交。72 个标注位置送审数从 72 降至 48，24 个保护位置保留。

[0.157 Go 局部文字构造器](evaluation/quality/go_caption.md) 支持标准包别名、零值和独立保存的文字。24 个标注位置中送审数从 24 降至 16。

[0.156 保存的文字与后续写入](evaluation/quality/snapshot_text.md) 六种语法的 84 个常规位置中，来源与表达式一致性均符合标注的从 42 增至 84，36 个守护位置全部留审。

[0.155 实参查询的首次加载](evaluation/quality/origin_startup.md) 拆出通用名称和签名检查，三类查询首次少加载 6～10 个模块。预热后实测未提速。

[0.154 跨语句文字与别名](evaluation/quality/accumulators.md) 在六种语法的 120 个标注位置上，送审数 120 → 72，36 个保护位置全部留审。

[0.153 有序文字处理](evaluation/quality/rewrites.md) 覆盖 11 种语法的条件练习，另用 [Unicode 15.0 第一列](evaluation/quality/normal_forms.md)做 76,296 项双平台对照。

[0.152 跨调用固定文字对比](evaluation/quality/constant_pairs.md) 在 84 组手标 PR 中，队列暂缓 28 组同值编辑，保留 28 组变化和 28 组未决。

[0.151 跨调用文字组成](evaluation/quality/text_origin.md) 七种语法的 98 题中，来源及表达式均符合标注的从 70 增至 98，另有 42 个保护题继续待审。

[0.150 批内复用](evaluation/quality/acceptance_batch.md) 在 96 个位置的模拟 PR 上，两平台输出一致，Linux 和 Windows 中位用时分别减少约 54% 和 47%。条件全部互异时 Linux 增加 6.9%。

[0.149 次数与边界](evaluation/quality/fowler_counts.md) 在同一份 Fowler 对照上，采用扩展整串语法后 155 → 234 条一致，保留 9 条未知。

[0.148 文字接受条件](evaluation/quality/word_policies.md) 逐行比较两套名单或正则条件，涵盖 11 种语法。独立 Fowler 对照中 243 条可比项，155 条一致、88 条未知。

[0.147 SQL 输出段](evaluation/quality/projection_segments.md) 区分具名列、表达式和未知宽度的物理星号。SQLLineage 105 条断言完全一致 71 → 88、未知 30 → 11、不一致 4 → 6。保留原列查询。

[0.146 按标记职责分流](evaluation/quality/marker_roles.md) 复用 5,190 个整调用命中，3,160 个有同文件绑定证据的辅助步骤单列，保留 1,630 项。原来 1,200 个标注位置的答案均未变。

[0.145 条件分支中的对象身份](evaluation/quality/split_handles.md) 在多次判断中保留同一形参的关联，逐条重放对象状态。十种过程语法的 480 道教学题新增 320 个有证据的答案，含未标注位置的队列 2,100 → 1,940。

[0.144 实参书写来源比较](evaluation/quality/origin_agreement.md) 可选按字面量及有序运算归并多处定义和调用。十种语法 160 个标注位置的待复核项 150 → 100，单次检视时间 118 → 184 ms，40 个未知全保留。

[0.143 Java 异常和循环中的对象身份](evaluation/quality/completion_heap.md) 区分正常到达、未到达与预算耗尽。PointerBench 74 对新增一致 2 对，1 对冲突退回未知，合并后 62 对一致、12 对未判。

[0.142 比较 PR 前后的有限观察](evaluation/quality/ribbon_pairs.md) 按相同输入比较文字、长度或格式及到达变化。11 种语法的 1,100 对模拟 PR 保留 680 对，另有 400 个未标位置保留。

[0.141 SQL CASE 与可空输入](evaluation/quality/case_ribbons.md) 三值条件共享同一列的取值，分别比较文字、长度和格式。120 个指定位置保留 80 个，包含全部 40 个未知。

[0.140 C、C++、Rust 有限文本](evaluation/quality/native_ribbons_fixed.md) 支持局部绑定、条件选择和格式影响。同一题卡展开的 480 个候选保留 360 个，另列 C 旧定位器漏报。

[0.139 格式条件与输入影响](evaluation/quality/ribbons.md) 七种语法复用同一组有限文本，用显式字符自动机判断格式。1,120 个候选保留 840 个，包含全部未知和未标项。

[0.138 快照内复用成员和签名](evaluation/quality/scoped_signatures.md) 用一个 Java 词法索引回答接收者声明问题，按原预算复用只读声明。Linux 395 份检视的完整报告与 0.137 一致。

[0.137 词法作用域与公共语法复用](evaluation/quality/scoped_signatures.md) 可给 `review` 传 `prepared_head`。395 对检视中，计入准备的总耗时 Linux 降 29.3%、Windows 降 32.0%，单次冷分析有额外成本。

[0.136 跨文件返回声明](evaluation/quality/signatures.md) 可选 `--queue discarded-result`。加入同一批教学支持文件后，1,897 个方法里 1,192 个的独立调用均可确认为 void，但目标 47 个有标签方法仍需全审。

[0.135 联合顺序](evaluation/quality/windows.md) 验证三个事件能否按指定先后顺序共同到达。十语法 858 个问题中独立比较产生的 18 个误判可消除。另增 [Java 调用结果](evaluation/quality/result_shapes.md)，在原公开课例上单文件声明模型全部未知。

[0.134 Java 方法结构](evaluation/quality/method_lessons.md) 选中整个方法询问控制臂、异常处理、分支和调用形状。828 个教学方法在已给出问题类别时漏报 272 → 56、误报 0 → 30，不加类别约束则误报 516。

[0.133 等值分支与互斥观察](evaluation/quality/twins.md) 显式选择 `conditions=outcomes` 后同时保留结构掩码和结果掩码。IFSpec 的 10 道字段练习待审 6 → 4，改善均在校准题。

[0.132 SQL 行集来源](evaluation/quality/row_lineage.md) 对 `COUNT(*)` 额外记录星号和基础表位置。原有列端点保持不变，另列两种口径的完整结果。

[0.131 SQL 窗口与聚合](evaluation/quality/lineage_windows.md) SQLLineage 的 105 条公开断言中，完全一致 61 → 71，未知 43 → 30，不一致 1 → 4。旧版已解的 62 条端点保持不变。

[0.130 多实参联合约束](evaluation/quality/inequalities.md) 允许对一次调用的多个实参同时检查多条线性不等式。80 道绘图题各渲染十种语言，联合求解比独立区间少保留 240 条已知负例，保留全部正例。

[0.129 Java 写入点与同步范围](evaluation/quality/monitor_scope.md) 按指定职责检查类锁、共同监视器与判空顺序。在 60 个教学片段中，全部 75 个赋值候选保留 55 个，含 15 个未标注位置。

[0.128 Java 成员类与静态存储](evaluation/quality/member_heap.md) 增加 `object_paths` 的 `scope:members` 选项，按分配区分外层实例。PointerBench 合并结果由 58/74 对增至 61/74，新增 2 对别名、1 对分离。

[0.127 Java 局部引用与实例读写](evaluation/quality/if_records.md) 追踪经构造器、嵌套字段、局部别名和单语句读写方法传递的标量。IFSpec 字段题 10 题的待审量 8 → 6，未知 4 → 0，另 22 道返回值题不变。

[0.126 对象共享](docs/object-sharing.zh.md) 从调用实参或返回语句判断局部可变数组是否直接或间接共享。七种语法的[教学对照](evaluation/quality/shared_paints.md)覆盖重绑定、嵌套共享与覆盖写入，189 处候选保留 133 处。

[0.125 按需加载检视队列](evaluation/quality/queue_startup.md) 减少首次处理字段报告时引入的模块，Linux / Windows 首次额外耗时分别从 45.88 / 107.75 ms 降到 7.46 / 16.92 ms。

[0.124 Java](evaluation/quality/member_policy.md) 和 [C++](evaluation/quality/canvas_policy.md) 增加 `member_policy`，可对选中字段核对可见性、可写声明和从公开方法到私有字段的最短路径。两组教学样本共 130 处命中，保留 90 处，包含 40 个未知和 10 个无角色位置。

[0.123 观察控制依赖](evaluation/quality/if_presence.md)把影响调用是否发生的条件和影响参数值的路径分别列出，支持早退和嵌套判断。

[0.122 类级输入与成员观察](evaluation/quality/if_field_inputs.md)支持限定的 Java 构造写入、入口静态字段及普通点号接收者，并给出只看实参会漏送的公开教学对照。

[0.121 Java 字段初值](evaluation/quality/if_defaults.md)区分新对象的默认值与另一对象上发生的写入。

[0.120 辅助函数写入](evaluation/quality/stamp_effects.md)把同文件过程对字段和数组的改动带回调用方，支持别名、转调和参数重排。

[0.119 连续条件写入](evaluation/quality/repaint.md)沿局部数组或字段的写入顺序判断最终观察值，保留同一输入在多个条件中的关联。

[0.118 全候选回放](evaluation/quality/typestate_all.md)将未标注命中纳入实际队列，减少无关调用上的重复回溯。

[0.117 逐对象状态机](evaluation/quality/typestate.md)支持声明有限状态转换，沿对象副本和辅助调用检查使用点，并保留可重放的状态路径。

[0.116 C++ 定长数组](evaluation/quality/native_stage_delta.md)补齐多实参的声明绑定，按语言和存储方式只重跑受影响的 24 条。原先 8 个常规未知解出。

[0.115 原生分支取值](evaluation/quality/native_stage.md)让到达性与字段写入使用同一指令视图。144 个目标待审 144 → 122 → 100，8 项常规未知。

[0.114 原生结构体复制](evaluation/quality/native_cards.md)补齐 C、C++、Rust 按值复制和跨过程字段读取。144 个有标注目标中 96 个继续待审。

[0.113 SQL 逐列许可](evaluation/quality/channel_columns.md)补充第十一种语法。另用旧题原位置复核，4 个常规未知解出，待审 26 → 24。

[0.112 多出口许可](evaluation/quality/channel_map.md)在十种过程语法按位置核对允许输入，360 条教学调用待审 360 → 240，120 条保护项均保留。

[0.111 SQL 通配列与作用域](evaluation/quality/lineage_delta.md)复用相同定位，105 条中完全一致 47 → 61，新增 1 条标签差异，仍有 43 条未知。

[0.110 SQL 列来源](evaluation/quality/public_lineage.md)对照 SQLLineage 的 105 处独立断言，47 处端点集合完全一致，58 处未知。

[0.109 SQL 输出列倒查](evaluation/quality/column_pass.md)支持显式输入列、非递归 CTE 与派生表。36 条教学语句中待审 36 → 26，留出组仍有 4 个常规未知。

[0.108 区分分支依赖与输出变化](evaluation/quality/stage_slots.md)支持短分支内的字段、元素写入。限定每个输入为整数 0 或 1 的教学对照中，语法命中、结构依赖与有限求值的待审数依次为 168、140 和 112。

[0.107 跨函数追踪字段与下标](evaluation/quality/field_pass.md)把形参的具体读取位置带回直接调用处，按传入对象的当时状态找写入，多个调用者分别求解。

[0.106 追踪字段和字典项](evaluation/quality/field_reads.md)可从调用或返回值追到最近一次写入，处理局部别名和旧值快照。七种语法的两项教学练习中，待审 168 → 112。

[0.105 批内复用入口依赖图](evaluation/quality/mask_batch.md)让同一位置的多条规则共用一次求解。保留两种提问分布的双平台数据，Windows 分散批量仍有波动和可能的退步。

[0.104 数组复制和共享](evaluation/quality/value_cells.md)补充 Go、Rust、C 和 C++。可以区分 Go 数组复制与切片共用底层数组，原生语言中的指针或未知修改继续复核。[IFSpec 22 题回放](evaluation/quality/if_indexed.md)中，合并后未知 14 → 12，待审 18 → 17，留出组没有变化。

[0.103 按读取时刻追踪数组](evaluation/quality/cell_flow.md)支持局部固定下标、别名写入和覆盖前快照。六种语法的受控画板练习中，待看 72 → 48，24 个不确定项均保留。

[0.102 返回值影响](evaluation/quality/return_trial.md)在布尔输入域比较整个过程或单个出口，区分结果变化和仅到达性变化。原 IFSpec 校准组少误留一项，原留出组没有变化。

[0.101 返回值与 IFSpec](evaluation/quality/if_classroom.md)支持直接从返回语句倒查。22 个外部基准中，加条件后 8 个有确定结构答案，其中 2 个与语义标签不一致，14 个仍未知。

[0.100 赋值条件](evaluation/quality/choice_slots.md)可分开查看传入值和选择赋值分支的条件，处理多个常量赋值由输入控制的情况。120 个教学文件的成对 PR 还保留了耗时与页面大小。

[0.99 入口参数映射](evaluation/quality/entry_slots.md)支持在整个调用上选择多个位置，返回每个位置依赖的入口参数。联合范围和入口映射查询都会区分超预算和不支持。

[0.98 文本范围](evaluation/quality/position.md)按各语言的字符或字节单位跟踪截取和去除边缘空白。无法确定下标、越界或切断字符的结果保留复核。

[0.97 字面替换](evaluation/quality/replace.md)可按语言区分替换第一处、指定次数或全部替换，计算变换后的实际标记和输入影响。七种语法的 180 个画签样例保留 120 条待审。

[0.96 Java 容器中的对象分派](evaluation/quality/mixed_heap.md)在单次 `object_paths` 查询中同时处理数组、列表、映射和具体类。可以跟到从容器取出的对象及其方法对字段的更新。

[0.95 Java 实例分派](evaluation/quality/hierarchy.md)从局部对象的确切分配出发，追踪父类构造、字段与接口实现。PointerBench 的 74 对可比关系中，评测合并结果从 52 对增至 58 对。

[0.94 联合实参范围](evaluation/quality/joint.md)保留实参的共同来源与调用组合，在同一张来源图上核对下标、区间和容量。默认检视报告也会隐藏峰值用量的具体数字。

[0.93 辅助函数局部变量](evaluation/quality/paint_helper.md)在七种语法下可选跟踪文本辅助函数的单次赋值、拼接和嵌套返回。112 份源码中，新增 70 个确定判断，待审降到 84 条，额外分析的耗时也单独记录。

[0.92 资源归还与用量](evaluation/quality/disposition.md)沿副本和辅助调用核对五种显式资源约定。600 个标注位置中，200 个否定结果可暂缓，200 个未知全部保留。

[0.91 接收端文本格式](evaluation/quality/structure.md)识别拼接后可见的分隔符、引导标记、引用、转义及平衡分组，支持按显式输入组核对影响。

[0.90 输入组影响](docs/input-influence.zh.md)对比两组保持其他输入相同的取值，区分结果变化、仅到达条件变化与稳定。可按这个问题给 PR 分流。

[0.89 Java 对象与容器](evaluation/quality/indexed.md)可选跟踪一维数组、列表和映射的引用身份与跨函数更新。已见 PointerBench 回归合并后明确关系从 47 对增至 52 对，另 22 对未知。

[0.88 批内复用](evaluation/quality/observation_batch.md)在 `decide_many` 内复用同一选区的文本分支和同一函数的句柄事件，附双平台的重复、分散负载对照。

[0.87 文本形状](evaluation/quality/sigil.md)把形参对文本内容、符号出现和到达条件的影响分开。`--queue text-shape` 和 `--queue handle-state` 只对选定问题分流。

[0.86 句柄状态](evaluation/quality/handle.md)沿局部副本与同文件调用追踪身份，核对所选使用点的状态和此前覆盖掉最后一个引用的情况。需显式指定标记函数。

[0.85 调用关系分流](evaluation/quality/context_queue.md)用 `--queue call-contexts` 输出仍需检视的关系，并给出有限调用位置。开发时可通过[按改动选测](evaluation/affected.md)运行相关模块。

[0.84 调用上下文](evaluation/quality/context.md)从指定调用点反查入口，按声明身份给出共享目标或嵌套调用的证据路径。新增 28 个语言格的条件事实，线程调度与路径可行性仍需检视。

[0.83 位置实参](evaluation/quality/role.md)可按声明位置核对实参调序、重复或替换。新增 C++、JS、TS、TSX、ArkTS、Python 的局部复制来源，以及 C 和 C++ 固定形参个数比较。

[0.82 实参值域](evaluation/quality/linear.md)在声明的输入区间内，保留形参的重复读取和同一次调用的实参组合。用 `--queue argument-bounds` 暂缓完全落在允许范围内的项。十种过程语法的 200 道绘图题减少了 80 个待审位置，未决的 40 个全部保留。

[0.81 辅助函数内的局部定义](evaluation/quality/helper.md)支持 `returns: "locals"`。从实参追入同文件直接调用，按调用位置区分每次实参，最多追踪 16 条顺序初始化。保留旧模式，建议按 PR 批量交付检视记录。

[0.80 实参来源分流](evaluation/quality/input_queue.md)支持 `--queue argument-inputs`。只暂缓来源无选择且全部是字面量的位置。160 道新题比只看顶层摘要多保留 20 个应检视位置。单条报告的页头开销可能抵消字节节约。

[0.79 条件事实](evaluation/quality/field.md)新增 [C++ 当前实例身份](docs/receiver-identity.zh.md)和[显式均匀分布下的 SQL 索引范围](docs/sql-range-work.zh.md)。两者都只读取源码，合计验证了 48 道常规题和 16 道保护题。

[0.78 C++ 调用来源](evaluation/quality/passage.md)在 32 道常规新题上从 12 道精确提高到 32 道。旧边界组仍有 13 道未决。逐题冷查耗时约为原来的 1.8 至 1.9 倍，按需启用。

[按问题分流](docs/review-queue.zh.md)可用 `--queue boolean-change` 或 `--queue text-change` 只输出当前问题尚需检视的记录。保留原始 `needsReview`，另列暂缓数。

[源码复杂度](docs/source-complexity.zh.md)支持按位置查询书写分支或表达式 Halstead 体积。两种度量都要求显式指定上限。[0.77 集中验证](evaluation/quality/measure.md)含 352 道新题和 474 份旧 PR 报告。对齐分流后保留 282 条，保留全部 192 处已知变化和 90 处保护用例。

[按改动范围运行测试](docs/testing.zh.md)支持一批模块只输出一行摘要。原始全量回归仍由 CI 执行。[0.76 集中验证](evaluation/quality/canopy.md)比较了连续三次审查，以及大量异名调用下的首查、复查和预算上限。

[0.75 集中验证](evaluation/quality/operands.md)记录了 666 道新题和 60 道回放题。实参算术组新增 240 道精确回答，首查开销升至原来的 3.38 至 3.56 倍。旧 C++ 边界组仍有 14 道未决。按输入对齐识别出摘要比较漏掉的 13 对布尔变化，实际待审仍为 330 对。

[0.74 集中验证](evaluation/quality/fresco.md)中，11 种语法的 396 道布尔普通题都与独立求值器一致，另有 66 道保护题保留未决。C++ 标量组只解出 8 / 24 道，12 道留出题仍全部未决。保留首次 SQLite 答卷中的两处退步和修复结果。模拟排队与实际待审分开统计。

[0.73 合并测量](evaluation/quality/easel.md)中，明确名称绑定前提后，180 个来源问题的模拟待审从 180 个降到 126 个。18 个 C++ 问题仍未决。上一轮 176 对 PR 的实际待审从 192 条合为 176 条。另一组新题暴露了 SQL 别名下定位范围过宽，初次漏掉 8 个正例，保留原始结果和[单独复查](evaluation/quality/easel_diagnostic.md)。

[0.72 合并测量](evaluation/quality/trellis.md)中，十种过程语言的 420 道普通来源题按“有开放形参或未决就复核”计，待审从 420 降到 240。16 对 SQL 变更未能配对，保留双侧记录。另测单文件 100 个函数改 1 个的 `state` 比较，Linux A 上 192 对中位耗时 19.209 毫秒，不含 Git、扫描器和进程启动。

[0.71 合并测量](evaluation/quality/paired.md)中，180 个普通文本问题有 90 个可变、90 个固定。按“可变或未决就复核”的约定，组合求值将这一组的待审数从 180 降至 90。另有 120 对普通 PR，单看分组会漏掉 36 对变化，按输入逐行比较后都识别出来。这项比较只提供事实，实际队列不变。多组件可达性组的 72 个普通问题有 4 个与预存行号不符。

</details>

### 复现与基准

函数复用、按需数据流和新旧版本对照见 [0.12.0 基准](evaluation/dataflow.md#性能复现)。跨过程与别名的历史对照见 [0.8.0 基准](evaluation/interproc.md#性能复现)。函数级检视见 [0.7.0 基准](evaluation/analysis.md#性能复现)。原字符串双版本检视见 [0.6.0 增量检视实测](evaluation/review.md#性能复现)。单版本求值的历史耗时和峰值内存见 [0.5.0 性能对照](evaluation/performance.md)。

```sh
uv run --no-sync python -B -m unittest discover -s tests -v
uv run --no-sync python evaluate.py
uv run --no-sync python evaluate.py --manifest evaluation/paired/manifest.json
uv run --no-sync python bench.py
uv run --no-sync python bench.py --linked
uv run --no-sync python bench.py --updated
uv run --no-sync python bench.py --linked --updated
uv run --no-sync python bench.py --review
uv run --no-sync python bench.py --review --linked
uv run --no-sync python bench.py --units
uv run --no-sync python bench.py --interproc
uv run --no-sync python evaluation/bench_dataflow.py
uv run --no-sync python evaluation/bench_incremental.py
```

[自动测试](.github/workflows/tests.yml) 在推送到 `main` 或向其提交拉取请求时运行，覆盖 Linux 和 Windows 上的 Python 3.12。macOS 仅用于开发，不在自动测试或打包范围内。[评测脚本](evaluate.py) 将三组界面文案与 [37 条独立标注](evaluation/manifest.json) 对照，预期为 23 个单一值、5 组有限候选和 9 个未知。报告单独统计错误单一值、遗漏和额外记录。通过这些样例无法推算真实项目的误报率。见 [评测说明及自定义样例](evaluation/README.md)。

[bench.py](bench.py) 默认生成 200 个 Java 小类和 1 个公共类，检查 2,000 个表达式。`--linked` 将多文件示例复制到 50 个独立的内存目录，测量 900 份小文件、800 个表达式。叠加 `--updated` 时每轮仅更改一个文件末尾的换行，重新计算全部查询。预热 1 次后取 7 次的中位数，计时范围覆盖内存中的解析、建索引和求值，不含文件读取、进程启动、ast-grep 或 JSON 处理。实际项目需要用自身的文件大小和命中分布单独测量。
