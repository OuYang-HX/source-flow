# Source Flow 0.8.0 跨过程与对象分析

0.12.0 的按需数据流、类型、扩展控制流和函数复用见[数据流与增量检视指南](dataflow.md)。

当一段 PR 改动了辅助函数，调用方即使原文未改，也可能得到不同的数值，或者改到另一个对象。可以只给出这些文件，用 `--facts` 选择一项分析。Source Flow 直接读源码，不需要构建、导入或执行目标项目。

| 你已经知道什么 | 建议选择 | 结果 |
|---|---|---|
| 有具体表达式和实参 | `interproc` | 可确定的数值或布尔值、参与计算的调用点和目标定义 |
| 手里只有函数定义 | `parameters` | 参与返回值计算、分支选择和语法上未读取的形参序号 |
| 关心调用会改到哪个对象 | `aliases` | 变量和对象的对应关系、可能或必然共享、修改位置、参数效果及调用映射 |

三项互相独立。例如，写入对象的方法可以得到完整的别名结果，却没有可求的标量返回值。增量检视会保留任一选定项不完整的记录。只选择本次需要的分析可以减少计算量和待检视条目。

## 一个会影响未改代码的 PR

在仓库根目录按 [README](../README.md#一分钟试用) 安装依赖，再运行下列命令。

```sh
uv run --no-sync python -m examples.interproc_review
```

[示例程序](../examples/interproc_review.py) 把 [Layout.choose](../examples/interproc/Layout.java#L11) 的 `return primary` 改为 `return new Row()`，改动仅在内存中生效。调用方 [Panel.preview](../examples/interproc/Panel.java#L12) 始终传入 `true`，再调用 `Layout.resize(shown)`。

| 观察点 | 变更前 | 变更后 |
|---|---|---|
| `shown` 的对象 | 和 `original` 共享 | 这次调用新建的对象 |
| 通过 `resize` 观察到写入的变量 | `original`、`shown` | `shown` |
| `Panel.preview` | 原文相同 | `impacted`，原因含 `aliases-changed` |
| `Panel.columns` | 没有依赖 `choose` | `unchanged` |

下面三条命令分别查看该例的三种结果。行、列从 1 开始，形参序号和内部 ID 从 0 开始。

```sh
uv run --no-sync python -m jstring inspect examples/interproc/Panel.java \
  --line 9 --column 16 --unit --facts interproc --with-source examples/interproc/Layout.java
uv run --no-sync python -m jstring inspect examples/interproc/Layout.java \
  --line 4 --column 16 --unit --facts parameters
uv run --no-sync python -m jstring inspect examples/interproc/Panel.java \
  --line 16 --column 11 --unit --facts aliases --with-source examples/interproc/Layout.java
```

第一条查询选中了整个 `columns`。其中有一个外层调用，结果是 `[7]`。第二条查询的 `valueParameters` 是 `[0, 1]`，即列数和间距。`conditionParameters` 是 `[2]`，即紧凑模式。`unusedParameters` 是 `[3]`，即未读取的保留形参。第三条查询的 `mutations[0].affected` 是 `[0, 2]`，可以在 `variables` 中按 ID 找到 `original` 和 `shown`。

## 接入增量检视

`review --units` 默认使用 `syntax,symbols,control,flow,calls`。`inspect` 默认还会计算 `value`。`--facts all` 在 0.8 中显式请求九项，从 0.12 起请求 16 项常用事实。0.13 起可按名请求[专项查询](quality/README.md)，或传入 `--facts full`。原有的字符串接口不受影响。

两个提交都包含示例文件时，可以直接在本地 Git 对象上检视。用实际 PR 的基线和目标提交替换环境变量。若检视对象在两个版本中没有变化，精简输出的 `items` 为空。

```sh
uv run --no-sync python -m jstring review --base "$BASE" --head "$HEAD" \
  --units --facts aliases --format context-pages -- \
  examples/interproc/Panel.java examples/interproc/Layout.java
```

已有 ast-grep 批次时可以复用同一套规则和文件清单。示例仓库提供了一条 [Java 表达式捕获](../examples/interproc/width.ndjson)。文件路径和字节区间均与示例源码对应。

```sh
uv run --no-sync python -m jstring annotate --capture WIDTH --facts interproc \
  examples/interproc/Panel.java examples/interproc/Layout.java < examples/interproc/width.ndjson
```

- 拿到整个调用表达式时，`interproc` 返回单个值。拿到整个函数时，`sites` 按源码顺序列出直接选中的外层调用，嵌套调用的依据在 `calls` 里。只有所有选中位置都求解成功时，才有完整的 `value`。空列表表示没有此类调用。单独选中函数名时，不会自动扩大为整条调用。
- `parameters` 以所在函数为单位，汇总支持的各语法分支。某个形参可以既影响控制条件又参与计算。已经作为实参传递的形参算作语法读取，即使下一层没用到它。角色表示代码中的使用方式，不推断参数在数学上是否会抵消。
- `aliases` 选择具体节点时报告所在语句执行后的状态，选择整个函数时报告可达出口的合并状态。若只想看提前返回之后仍能走到某条语句的路径，应选择该语句。位置落在条件上时对应条件块。结构分析 `control` 不会随对象分析的条件求值改写原始图。
- `review` 对照被引用的声明区间。定义只挪了行号、对应字节连续且分析结论相同，调用方可以保持 `unchanged`。定义内容改变，即使样例求出的数值相同，也会保留影响项。解析失败、调用目标有歧义或超出预算时，`complete` 为 `false`，请同时读取 `reasons`。
- 完整检视报告默认省略求出的值，加 `--include-values` 才会返回。`context-pages` 只给出待复核项、关键计数、形参序号和最多四条声明位置等摘要，不附完整图和求出的值。文件路径和作用域名称仍可能含项目标识。`inspect` 和 `annotate` 供本地查询，可能包含值及输入记录。工具不会自动发给模型。

## 如何读对象结果

**身份与写入。** `variables` 以声明区分同名变量。`objects` 用 ID 表示入口引用、成员、分配位置或调用产生的对象。`pairs` 的 `left` 和 `right` 是变量 ID。`must` 表示在模型覆盖的可达路径上共享同一引用，`may` 表示只知道可能共享。两个集合相同不一定构成 `must`。`b = a` 会保留同一次复制的关系，即使不同分支产生的 `a` 指向不同对象。结果不完整时，缺少一对记录也不能用来证明两者独立。

**修改发生的时间。** `mutations` 按语法位置记录可能的写入。`via` 是可确认的直接变量，`affected` 是写入当时可能观察到变化的变量 ID，`objects` 是涉及的对象 ID。`b = new Row()` 改变变量绑定，不会修改旧对象。循环同一位置只报告一次并合并影响范围。`affected` 是可能集合，不表示写入在每条路径上都会发生。

**跨调用映射。** `calls` 对直接和间接依赖的目标声明去重。`callSites[].target` 索引 `calls`，`inputs` 连接引用实参与形参位置，`resultObjects`、`writtenObjects` 连接调用结果和被写对象。重用同一个工厂函数的两个不同调用点会得到不同的分配位置。字段键只用于内部匹配。公开的别名结果不输出键的原文或实参字面量。

**形参效果。** `effects.reads`、`writes`、`escapes` 分别统计通过哪些形参读取成员、写入对象或让引用可能被其他对象、未知代码持有。`returns` 表示直接返回的形参，`returnsMembers` 表示从哪些形参的成员取回引用。`returnsFresh`、`returnsOther`、`returnsUnknown` 分别表示存在新建对象、其他结果或没有引用返回、未能确定的返回身份。这些项可以同时成立。只改动私有临时对象不会在调用者产生一次额外写入。

## 分析范围与代价

| 语言 | 直接调用和形参角色 | 对象分析 |
|---|---|---|
| Java | 唯一静态方法、明确导入、同类中不可覆写的 `private` 或 `final` 方法及 `final` 类的实例方法 | 显式分配、数组、成员、局部别名和简单直接调用。没有完整的构造器或实例状态模型 |
| Python | 同文件定义和清单内可唯一解析的同目录、相对导入 | 字典、列表、固定键、属性和简单直接调用。动态绑定和复杂对象协议可能不完整 |
| JavaScript、TypeScript、TSX、ArkTS | 简单函数和箭头函数，显式相对模块导入 | 对象与数组字面量、固定属性和下标。普通 `new` 的返回身份不作假设 |
| Go | 显式提供的同目录同包函数 | map、切片、显式取地址的结构体字面量。按值复制和引用无法区分时保留未知 |
| C、C++、Rust | 支持简单标量函数，直接调用限同文件可确认的定义 | 直线代码中的局部存储、单级指针、C++ 左值引用、Rust 显式借用，以及对基本类型引用的简单无返回值辅助调用。分支、间接调用、指针运算、复杂生命周期均不推断 |
| SQL | 沿用 `syntax,value` | 不套用过程式语言的引用及参数模型 |

分析器只在收到对应查询时建立索引。在显式文件范围内，调用目标必须唯一且实参能与形参按位置配对。数字与布尔调用只解释有限的标量语法，不执行目标代码。未知的重载、动态派发、递归、未覆盖的类型转换或隐藏副作用会降低完整性。动态语言按普通内建值、常见标量注解和显式对象操作建模，不模拟反射、运算符重载、描述符、代理、并发、隐式异常或外部运行时状态。结论不能直接用作安全判定。

对象分析借鉴 [LLVM 的别名与读写效果分离](https://llvm.org/docs/AliasAnalysis.html) 和 [Clang 数据流分析的工作队列](https://clang.llvm.org/docs/DataFlowAnalysisIntro.html)。本项目在自己的 Tree-sitter 语句图上迭代，引用候选取并集，确定的复制关系取交集。固定字段按对象分别跟踪，未知调用会使传入对象及可达成员的旧信息失效。已知的布尔常量和未改写的布尔形参可排除分支。调用摘要按布尔实参和已确认的共享关系区分。同一对象传给两个形参时按实际写入顺序更新。两个独立创建的对象仍可能引用同一个成员。反复执行的分配位置不能单独证明对象相同。语言差异参考 [Java 的对象与引用](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.3.1)、[Python 的赋值语句](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements) 和 [Go 的值表示](https://go.dev/ref/spec#Representation_of_values)。

默认每个语言组的直接调用索引上限为 4,096 个文件、200,000 个语法节点。单次查询最多展开 8 层、64 次调用。一般对象分析最多 4,096 次语句块处理、96 个局部绑定、64 个对象、128 个字段槽、4 层形参成员路径、256 对别名、64 个写入位置。原生语言使用更小的直线语句预算。快照内复用调用目标、绑定和摘要，缓存命中仍受调用预算约束。每个快照最多保存 32 份一般对象分析的逐块状态、512 份调用摘要，以及 256 份小型函数出口报告，后者另有总容量限制。`Inspector.updated` 不沿用旧快照的求解缓存。

## 性能复现

在同一台 Apple Silicon Mac、CPython 3.12 下，用同一解释器对照 [0.7.0](https://github.com/OuYang-HX/source-flow/tree/b1bd76e3780efb0e0f67d4cd4ca1e329dce2e854) 和本版本。每个进程预热 1 次、执行 7 次取中位数，再交替新旧版本顺序跑 6 轮取中位数。时间单位为毫秒，基准不含进程启动、读文件、Git、ast-grep 和网络。

| 既有合成负载 | 0.7.0 | 0.8.0 | 峰值 RSS，MiB，旧版 → 新版 |
|---|---:|---:|---:|
| 300 个函数双版本默认检视 | 63.30 | 63.00 | 41.02 → 41.39 |
| 300 次局部值查询，含快照 | 15.35 | 13.90 | 与上一行同一进程 |
| 多语言 900 文件、800 个捕获的检视与摘要 | 128.50 | 128.65 | 56.62 → 57.05 |
| Java 202 文件、2,000 个捕获的检视与摘要 | 441.25 | 438.80 | 86.30 → 86.65 |
| 单文件更新后重查 2,000 个位置 | 54.80 | 54.00 | 41.48 → 41.98 |

新增分析使用 150 个合成的 Java、TypeScript 和 Python 文件，每种 50 个。下表的首次查询包括新建快照，同快照复查使用同一批位置。每次都校验具体答案和冷热结果一致。另一个双版本测试只改 3 个辅助函数，150 个调用方捕获中保留 3 个受影响位置，147 个未变，含两版快照耗时 72.95 毫秒。整个 `--interproc` 进程峰值 RSS 中位数为 42.70 MiB。

| 分析 | 首次查询，毫秒 | 同快照复查，毫秒 |
|---|---:|---:|
| `interproc`，300 次表达式查询 | 30.45 | 5.70 |
| `parameters`，150 个函数 | 20.65 | 1.50 |
| `aliases`，150 个函数 | 39.10 | 1.90 |

```sh
uv run --no-sync python bench.py --units
uv run --no-sync python bench.py --review --linked
uv run --no-sync python bench.py --review
uv run --no-sync python bench.py --updated
uv run --no-sync python bench.py --interproc
```

这些结果仅反映小型合成样例。调用歧义、循环和字段数量、编辑分布、缓存命中率都会改变开销。峰值使用 macOS `/usr/bin/time -l` 计量。跨过程分析按需运行，实际接入时建议先复测自己的 PR 选点分布。
