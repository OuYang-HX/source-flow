# 0.12.0 按需数据流与 PR 检视

把已有规则匹配到的表达式交给 `state`。能证明有限值时，它给出值和依据。保留的候选可能多于运行时实际取值。无法证明时，`constraints` 可能仍能给出范围或空值信息，`reaching` 可以列出相应的赋值和使用位置。

只需要[安装预编译依赖](../README.md#一分钟试用)。分析过程只读取调用方指定的 UTF-8 源码和可选的本地 Git 快照，不编译、导入或运行待检项目，不访问数据库，不自动扩展仓库文件列表。

## 从四条匹配开始

[Java 源文件](../examples/dataflow/Panel.java)和[辅助类](../examples/dataflow/Layout.java)包含四处界面宽度设置。仓库已附上由 ast-grep 0.51.4 和[布局规则](../examples/dataflow/width.yml)生成的[原始记录](../examples/dataflow/matches.ndjson)。在工具根目录执行以下命令。

```sh
uv run --no-sync python -m examples.dataflow_review
uv run --no-sync python -m jstring annotate --capture WIDTH \
  --facts state,constraints \
  examples/dataflow/Panel.java examples/dataflow/Layout.java \
  < examples/dataflow/matches.ndjson
```

[演示程序](../examples/dataflow_review.py)在内存中把无关的 `margin` 从 2 改为 6，同时让 `Layout.resize` 写入的值增加 2。四处捕获的字节范围都保持不变。

| 捕获所在方法 | 原版本能确认什么 | 两版对比 |
|---|---|---|
| [fixed](../examples/dataflow/Panel.java#L8) | `columns` 改写为 3，单参数重载返回 4 | `unchanged`，无关的边距调整不影响这次求值 |
| [mirrored](../examples/dataflow/Panel.java#L15) | 通过 `mirror` 调用辅助方法，`row.width` 为 7 | `impacted`，另一个文件中的写入改为 9 |
| [saved](../examples/dataflow/Panel.java#L27) | 两条分支都赋 3，副本在原变量改成 4 后仍是 3 | `unchanged` |
| [bounded](../examples/dataflow/Panel.java#L32) | 提前返回排除两端，`size + 2` 的闭区间是 3 到 10 | `unresolved`，区间不足以证明一个值或一组离散值 |

需要重新生成时运行 `ast-grep scan --rule examples/dataflow/width.yml --json=stream examples/dataflow/Panel.java`。更换源码后须按对应快照重新生成记录。捕获的 `text` 与 UTF-8 半开字节区间必须吻合。已安装命令行入口的环境可用 `source-flow` 替代 `uv run --no-sync python -m jstring`。

## 选择查询

| 想了解的内容 | 建议的 `--facts` | 重要字段 |
|---|---|---|
| 当前位置或普通返回路径上的值 | `state` | `kind`、`value`、`evidence`、`complete`、`reasons` |
| 局部定义到使用、使用到定义 | `reaching` | `selectedUses`、`reachingDefinitions`、`selectedDefinitions`、`reachedUses` |
| 条件收窄后的范围 | `constraints` | `interval.lower`、`interval.upper`、`nullness` |
| 条件收窄后哪些语句块仍有可能执行 | `reachability` | `mayReach`、`reachedBlocks`、`excludedBlocks`、`expressionObserved` |
| 声明、分支与控制依赖 | `types,dominance` | `basis`、`selectedBlocks`、`controlDependencies` |
| 排查一次写入怎样进入求解器 | `ir,reaching,aliases` | `instructions`、`slots`、`definitions`、`uses`、`pairs`、`mutations` |

```sh
uv run --no-sync python -m jstring inspect examples/dataflow/Panel.java \
  --line 27 --column 20 --facts state,reaching --with-source examples/dataflow/Layout.java

uv run --no-sync python -m jstring inspect examples/dataflow/Panel.java \
  --line 32 --column 20 --facts constraints,dominance --with-source examples/dataflow/Layout.java
```

命令中的行列从 1 开始。第二个命令选择 `size` 自身，因此区间是 1 到 8。需要整段 `size + 2` 时可用上面的规则捕获，或直接传 UTF-8 字节范围。

```python
from pathlib import Path
from jstring import Inspector

folder = Path("examples/dataflow")
files = {name: (folder / name).read_bytes() for name in ("Panel.java", "Layout.java")}
tool = Inspector(files)
expr = b"row.width"
start = files["Panel.java"].index(expr)
facts = tool.at("Panel.java", start, start + len(expr), facts="state,constraints")["facts"]
assert facts["state"]["value"] == 7
writes = [(s["file"], s["line"]) for s in facts["state"]["evidence"] if s["role"] == "field-write"]
assert writes == [("Layout.java", 17)]
```

`at_many` 复用同一快照。`updated(files)` 接收下一版完整文件映射，返回隔离的新检视器。若希望比较两个快照并利用函数复用，使用 `jstring.review.review`。`inspect` 默认六项和 `review --units` 默认五项保持不变。单独的 `value` 仍走轻量表达式与字符串路径。一起请求 `value,state` 时，已证明的表达式 `state` 可以补上缺失的 `value`，会标注 `basis = state`。`interproc` 继续表示受限调用解释，`parameters` 描述形参角色，`aliases` 描述对象关系和读写效果。`all` 会比较全部请求，任一不完整都会保留检视。

## 条件收窄后的可达性

在 [Spacing.java](../examples/dataflow/Spacing.java) 中，外层条件要求整数宽度大于同类常量 4。走到内层分支时，宽度至少为 5，无法同时小于 3。查询第 9 行的 `9` 和第 11 行的 `width` 可以分别看到被排除的分支和仍然有效的区间。

```sh
python -m jstring inspect examples/dataflow/Spacing.java --line 9 --column 24 --facts control,reachability,state
python -m jstring inspect examples/dataflow/Spacing.java --line 11 --column 20 --facts constraints,reachability
```

- `control.reachable` 只看控制流图中是否存在边。第一条查询中它为真，`reachability.mayReach` 为假。证据给出被排除的分支方向、条件位置和推导用到的声明。不会制造该处的值。
- 只在前驱闭包求解完成后报告块级结果。若同一语句在 `finally` 中有多个副本，任意一个收到输入就保留可能性。未知条件、潜在异常和未能排除的分支也保留。结果只适用于当前源码模型和调用上下文。
- `mayReach=true` 仍允许短路。在 `False and paint()` 中，语句块可能执行，右侧调用的 `expressionObserved` 为假。该字段只表示求解器是否记录过所选节点，单独使用不能证明不可达。
- 整函数查询返回所有真实块的 `reachedBlocks` 和 `excludedBlocks`，不包含虚拟入口和出口。块号与 `ir` 对齐。用 `--facts reachability,state` 可与值事实共用已求解的前驱。查不到可执行块、语法不支持或预算不足时返回不完整结果，继续送审。此事实不参与默认过滤。

## 怎样读证据

- `state` 的标量种类包括 `integer`、`boolean`、`float`、`string` 和 `null`。`finite` 给出同一种类的有界候选。`value: null` 是确实求到空值，缺少 `value` 表示没有有限标量证明。查询整个函数时合并正常返回值，空返回和未覆盖的退出会限制结论。
- `constraints` 的区间包含两个端点，缺失的一端使用 JSON `null`。`nullness` 为 `null`、`non-null` 或 `maybe`。排除空值不能证明对象的运行时类型，也不能证明 JavaScript 的值已定义。`complete` 只针对当前事实，不能将一个成功的区间查询当成成功的精确值查询。
- `evidence` 是位置集合，不承诺执行顺序。`definition`、`guard`、`allocation`、`field`、`field-write`、`container`、`parameter`、`call`、`callee` 分别标注相应的语法位置。证据中不保存字段键名。`signature` 用于匹配表达式所属的声明头。
- `reaching.definitions` 与 `uses` 用数组下标互引。`uses[i].definitions` 是该次读取的可能定义，`definitions[j].uses` 是该次写入能到达的读取。`mayBeUnassigned` 提醒存在未赋值的进入路径。此分析只描述词法槽位，保留结构上可行的边。对象成员请结合 `state` 与 `aliases`，条件不可能成立的分支可能已经被 `state` 排除。
- `ir` 不复制整棵语法树。块保留有序的赋值、更新、读、测试、返回或成员写操作，槽位对应声明身份。`block` 和 `id` 是图内索引，不代表执行或源码顺序。同名局部变量可对应不同槽位。
- `dominance` 的 `immediateDominators` 和 `immediatePostDominators` 按块号索引。控制依赖给出控制块、受控块和对应的边。支配只覆盖入口可达块，后支配只考虑能到出口的路径。`finally` 可能按不同退出方式产生多个块，查询 `selectedBlocks` 可见全部副本。

## 增量复用

有 ast-grep 记录时，先用原文件对应的 `--after` 捕获。以下命令把同一提交当成两版，可在本仓验证三条确切结果退出清单、一条未定记录保留。实际 PR 替换 `--base` 和 `--head`，有两边的规则输出时再加 `--before`。

```sh
uv run --no-sync python -m jstring review --base HEAD --head HEAD \
  --capture WIDTH --facts state --after examples/dataflow/matches.ndjson \
  --format context-pages --stats -- examples/dataflow/Panel.java examples/dataflow/Layout.java
```

只有单独请求 `state` 且捕获位置严格映射时，才可能缩小作用域变化的影响。两边必须得到相同种类的单个精确值，所属语言、声明头、作用域名称、选中位置和依赖证据都要对应。限没有分支和循环的简单函数，遇到未解释的前置调用、成员写入、证据变化和源码错误时保留检视。`expressionOnly` 只说明该侧符合候选条件，最终仍看 `status`。整函数、混合事实、重新配对或仅能确定区间的查询沿用保守规则。

不使用规则记录时，可直接比较函数。`--stats` 在标准错误输出一行计数，标准输出仍是报告或上下文。以下示例用显式的本机缓存目录。仓库不会自行创建后台服务。

```sh
uv run --no-sync python -m jstring review --units --facts parameters \
  --base HEAD --head HEAD --cache-dir "$HOME/.cache/source-flow/demo" --stats \
  -- examples/interproc/Layout.java examples/interproc/Panel.java
```

- `beforeEvaluated` 和 `afterEvaluated` 统计两边交给分析器的顶层选择数，`reused` 统计从基线直接复用的新版项。`cacheHits`、`cacheMisses`、`cacheWrites` 分别统计持久化命中、未命中和写入条数。统计的是查询次数，不是文件读取次数或保证节省的时间。
- 内存复用检查文件成员、语言、解析状态、函数顺序、声明头、函数间内容和语法形状，重新定位行号与字节区间，必要时重新建立 `calls` 候选。少量单层直接调用还会核对当前解析到的目标及其内容。`state` 和 `constraints` 仅复用没有调用、外部依赖或对象创建的简单局部标量单元，Go 在这两项上重新求解。无法确认就重算。
- 持久化默认关闭，仅支持 `--units`。Python 接口为 `review(..., cache_dir=Path(...), stats={})`。以整个显式快照、解析器、模式和选项的摘要区分条目。只写入允许的、完整且无求值内容的函数事实。`value`、`state`、`constraints`、`reachability`、`types` 或含跨文件证据的结果不写入。名称从声明坐标重建，缓存不写入原始文件路径、源码或字面量。
- 仅使用自己控制的本地目录。缓存采用带校验和的 JSON 和原子替换，保留最近一次写入的快照对，文件上限 2 MiB，单条 32 KiB，最多 2,048 条。损坏、超限、版本不符或目录不可写时回退。校验和只用于检测损坏。首次写入、输入频繁变化或计算成本极低时，启用缓存可能更慢。
- `review` 默认不输出求值结果或区间端点。完整报告可以显式加 `--include-values`。`context` 和 `context-pages` 只保留简要计数、原因与有限的文件行号证据。`inspect` 和 `annotate` 是本地详细视图，后者还保留原始匹配内容。

## 支持范围

| 源码 | 当前能做什么 | 常见回退情形 |
|---|---|---|
| Java | 局部标量、提前返回、固定数组、普通实例字段、已知接收者、简单工厂与写回、有限的 `ArrayList` 和 `HashMap` 操作 | 不确定重载、继承隐藏、静态或易变字段、隐式窄化、未确认的导入 |
| JavaScript、TypeScript、TSX、ArkTS | 简单词法绑定、算术、布尔与条件表达式、对象数据属性、数组固定下标、`push`、`pop`、`length` | 动态属性、访问器、原型改写、复杂解构、可选调用、JSX 或方舟组件专有语义 |
| Python | 赋值、常量键字典、列表、`append`、`pop`、`get`、`clear`、可确认的 `len` 和简单模块调用 | 注解不足以证明运行时类型，动态执行、复杂推导、未知就地修改和逃逸会失去精度 |
| Go | 单目标赋值、`int`、切片、映射、`&T{...}`、可确认的 `len` | 普通取地址、动态索引、复制语义不清、预声明名称被遮蔽 |
| C、C++、Rust | 简单标量赋值、局部单层指针、引用或借用，有限的同文件直接辅助函数写回 | 指针算术、复杂借用期、类型转换、潜在悬空、重叠实参、宏和未建模的别名路径 |
| SQL | 独立字面量表达式、封闭的单行 CTE 或子查询、明确列别名、小整数加减乘、最外层 `WHERE` 的布尔列输入 | 外表、星号、重名、过滤后的结果集、集合运算、递归或方言转换。没有过程式控制流图 |

这些是支持的子集。源码应符合所在语言的语法和类型规则。分析假设标准库和常规运算保持通常语义，不模拟自定义运算符、并发修改、反射、动态加载、运行时替换方法或构建系统选择的其他源文件。结果描述给定源码模型中的事实，`unchanged` 只意味着本次选定事实及其所需证据相符。

Java 调用先复用直接目标索引。新增重载路径会检查候选签名，按实参数量和可确认类型筛选唯一目标。部分封闭实例方法可参与求解。不推测动态接收者，不靠方法名相同或隐式转换选出一个目标。标准集合限可核验的完整类名或显式导入和无参构造，支持小范围的 `add/get/set/size/clear` 和 `put/get/size/clear`。

字段写回使用分配位置和调用上下文表示身份。例子里的 `mirror = row` 共享同一个对象，`saved = columns` 复制当时的标量。相同工厂在两个不同调用点分配的对象独立跟踪。可能指向同一对象的两个形参不能据此区分，写入一方时会丢弃另一方可能过时的内容。循环中重复分配、未知调用、动态写、精度不足的转换都会触发保守处理。

### 标量与名字解析的边界

- Java 支持在顶层类的方法里直接读取本类唯一的 `static final boolean` 或 `static final int` 字面量字段，整数限受支持的十进制写法。比较两侧均可使用该值收窄局部整数区间。局部同名变量、模式变量、重复类型、其他接收者或动态初始化不会借用该字段值。单独的 CR 与 LF、CRLF 均按行终止符处理，保留原始字节区间。
- C 按快照惰性检查 `bool`、`_Bool`、`true` 和 `false`。含不确定预处理指令、宏重定义、遮蔽或超过 32,768 个语法节点时放弃相关推断。不会展开头文件。局部枚举项有独立绑定，不继承同名外层变量的值。
- SQL 仅对过滤前的单个明确布尔列传播值。多义列名、同名投影别名、字符串和数字的真假转换都保留未知。不会执行语句或连接数据库。

[可达性测试](../tests/test_reachability.py) · [Java 常量](../tests/test_java_constant_state.py) · [C 布尔](../tests/test_c_bool_state.py) · [SQL 投影](../tests/test_sql_state.py)

## 算法与限制

1. [语句层](../jstring/ir.py)把不同语法的声明、赋值、更新、分支和返回归一化，表达式仍使用原始 Tree-sitter 节点。普通控制流复用旧图，需要多路分支或结构化异常时才构建[扩展图](../jstring/control_plus.py)。`switch` 保留匹配、未匹配、贯穿和跳出边，`finally` 区分正常、返回和异常退出。异常边只在支持的结构化异常区域内建模，不推断异常类型。
2. [到达定义](../jstring/reaching.py)用位集合表示每个槽位的可能定义。顺序赋值覆盖旧定义，控制流合并取并集。遇到可能中断的语句，异常边同时考虑语句前、部分执行和正常结束时的定义。先求稳定集合，再生成双向引用。对可能未初始化的变量单独保留标记。
3. [按需求解](../jstring/dataflow.py)从选择点逆向收集所有可能到达它的前驱，再沿这些边正向传播。首次选中一条分支不会展开另一条与之无关的分支。后续选择可复用已稳定的前驱和出口状态。循环考虑回边，反复增长的整数区间会扩大为单侧或未知范围。
4. [值域](../jstring/domain.py)区分不可达、未知、离散值、区间、空值与对象身份。条件沿真假边收窄，短路逻辑只保留相应路径上必然成立的约束。分支上的不同变量可能失去相关性，所以候选集可能偏大。无精确值时不会用某个区间端点代替答案。
5. [直接调用](../jstring/typed_calls.py)复用小型标量调用摘要。需要写回、可变局部或别名时，用调用点的实参和可见对象状态求解被调函数，并把可确认的返回值及对象变化带回。未知调用使相关的对象内容失效。一个查询的预算也约束嵌套调用，避免递归或大型调用图无界展开。

实现借鉴了 [Clang 的工作队列与固定点迭代](https://clang.llvm.org/docs/DataFlowAnalysisIntro.html)、[MLIR 的抽象值合并](https://mlir.llvm.org/docs/Tutorials/DataFlowAnalysis/)、[LLVM 对支配关系的独立分析](https://llvm.org/docs/Passes.html#domtree-dominator-tree-construction)和 [rustc 增量查询的依赖再验证](https://rustc-dev-guide.rust-lang.org/queries/incremental-compilation-in-detail.html)。本项目在 Tree-sitter 节点上实现了受限版本，运行和安装都不依赖这些编译器。

| 限制 | 当前上限 |
|---|---|
| 单元 | 256 个控制流块、128 个槽位、1,024 次局部读写、2,048 项操作及读取展开、4,096 条定义使用连边 |
| 值求解 | 8 个同类候选、单次二元运算最多 32 个组合、64 个证据位置、48 个对象、每个对象 64 个已知键 |
| 调用与工作量 | 每次按需求解 32,768 个计费单位、64 次调用展开，调用栈最多 8 个单元。专用适配器可采用更小的上限 |
| 内存复用 | 每个快照最多 128 个活跃值分析，按语法树节点数另限容量。最多 1,024 个精简结果，并按证据数量与字符串长度限制总量 |
| SQL | 最多 8 个查询块，每块 16 列，语句不超过 1,024 个节点和 16 KiB |

超出能力或预算时优先失去精度、返回 `complete: false` 与原因。独立事实仍可用。相关测试覆盖[求解顺序和内存释放](../tests/test_dataflow_demand.py)、[控制流](../tests/test_control_plus.py)、[值与路径](../tests/test_dataflow.py)、[字段与跨文件调用](../tests/test_state_objects.py)、[原生借用](../tests/test_native_state.py)、[SQL 投影](../tests/test_sql_state.py)、[增量复用](../tests/test_review_reuse.py)、[持久化](../tests/test_review_cache.py)和[检视与信息裁剪](../tests/test_state_review.py)。

## 性能复现

### 常量字段和块级可达性

在同一台 Linux x86-64、CPython 3.13 环境交替运行[此前版本](https://github.com/OuYang-HX/source-flow/tree/4cdd3ccf56cb7e9aac8f9c3d69a555ae8d02166b)和本次引擎。沿用[表达式负载](bench_dataflow.py)的 150 个小文件、300 个表达式。两组各交替 8 轮，每个新进程先预热，再计时 3 次。合计每版 48 次，取中位数。首次查询含创建快照，重复查询用同一快照，所有结果按预期值校验。

| 查询 | 先前首次 / 重复，毫秒 | 当前首次 / 重复，毫秒 |
|---|---:|---:|
| `state,constraints` | 145.63 / 10.43 | 146.69 / 10.73 |

本次首次耗时增加约 0.73%，重复耗时增加约 0.30 毫秒。另在同机独立运行 `python -m evaluation.bench_dataflow`，预热后 7 次中位数为 `reachability` 135.96 / 4.04 毫秒，`state,reachability` 144.16 / 7.49 毫秒。这是特定合成负载的耗时，不能推算大项目的扫描速度。单独查询 `control` 不会启动数据流求解。

### 0.12.0 历史对照

同一台 Apple Silicon Mac，CPython 3.12，预热 1 次后取 7 次的中位数。旧负载对照 [0.8.0](https://github.com/OuYang-HX/source-flow/tree/c6f6a8b3b5a614d028caac0f1e14cf715f96d0e9) 使用相同的 `bench.py`，交替启动新旧进程 4 轮，再对每组耗时取中位数。单位为毫秒。

| 原有负载 | 0.8.0 | 0.12.0 |
|---|---:|---:|
| 默认函数检视，150 文件，300 个函数，改动 3 个 | 62.75 | 45.10 |
| 300 次 `interproc`，含快照 | 30.75 | 30.65 |
| 150 次 `aliases`，含快照 | 39.25 | 39.25 |
| 150 次 `parameters`，含快照 | 20.75 | 20.75 |
| 150 处别名检视，改动 3 个依赖 | 73.55 | 73.60 |
| 900 文件，多语言字符串 PR 检视，含精简上下文 | 128.15 | 125.95 |
| 202 文件，Java 字符串 PR 检视，含精简上下文 | 437.75 | 436.55 |
| 201 文件，单文件更新再查 2,000 处 | 55.65 | 55.35 |

[表达式基准](bench_dataflow.py)创建 150 个 Java、TypeScript、Python 小文件，每个查一个辅助调用和一个字段加法表达式，共 300 次选择。首次耗时包含快照，复查使用同一检视器，计时包含返回对象复制。整组进程峰值 RSS 约 47.3 MiB。

| 新分析 | 首次，毫秒 | 同快照重复，毫秒 |
|---|---:|---:|
| `state` | 70.96 | 3.38 |
| `state,constraints` | 75.40 | 4.61 |
| `reaching` | 38.58 | 6.27 |
| `dominance` | 19.07 | 6.20 |

[函数复用基准](bench_incremental.py)在一个 Python 文件中只改一个独立函数。每轮轮换运行顺序，校验输出与完全重算一致，计时含解析和缓存读写。复用时基线算 N 个，新版只算 1 个。热读对支持持久化的样例命中 N+1 个，另 N−1 个由内存复用。

| 负载 | 完整重算 | 仅内存复用 | 首次写入 | 热读 |
|---|---:|---:|---:|---:|
| `parameters` 100 个函数 | 6.31 | 4.59 | 5.41 | 3.21 |
| `parameters` 500 个函数 | 31.89 | 25.12 | 26.28 | 15.54 |
| `aliases` 500 个函数 | 62.98 | 41.33 | 44.43 | 23.01 |
| `interproc` 500 个无调用函数 | 16.50 | 15.65 | 17.65 | 14.96 |
| `state` 500 个函数 | 97.57 | 64.34 | 不落盘 | 不落盘 |

```sh
uv run --no-sync python -B evaluation/bench_dataflow.py
uv run --no-sync python -B evaluation/bench_incremental.py
uv run --no-sync python -B bench.py --units
uv run --no-sync python -B bench.py --interproc
uv run --no-sync python -B bench.py --review
uv run --no-sync python -B bench.py --review --linked
uv run --no-sync python -B bench.py --updated
```

这些是合成的本地工作负载。进程启动、从 Git 读取文件、运行匹配规则和模型检视均未计入。不同项目的文件规模、语言分布、可解析性、重载密度和改动位置都会影响结果，不能由此推算实际 PR 的过滤率。
