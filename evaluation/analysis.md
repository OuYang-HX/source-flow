# Source Flow 基础程序分析

0.12.0 的按需数据流、类型、扩展控制流和函数复用见[数据流与增量检视指南](dataflow.md)。

本文介绍默认路径的六项事实。0.8.0 新增的 `interproc`、`parameters`、`aliases` 见[跨过程与对象分析](interproc.md)。

`Inspector` 和 `review` 共用 Tree-sitter 快照。需要哪些结果，可以通过 `--facts` 指定。以下命令从工具根目录运行。安装命令行入口后，可把 `uv run --no-sync python -m jstring` 简写为 `source-flow`。

## 三种接入方式

### 1. 直接查位置

```sh
uv run --no-sync python -m jstring inspect examples/analysis/Layout.java \
  --line 8 --column 16 --facts symbols,control,flow,value
uv run --no-sync python -m jstring inspect examples/analysis/Screen.java \
  --line 3 --column 16 --unit --facts syntax,calls \
  --with-source examples/analysis/Layout.java
uv run --no-sync python -m jstring inspect examples/linked/sql/panel.sql \
  --line 1 --column 1 --facts syntax
```

行列从 1 开始，列按 Unicode 字符计。默认查看当前位置的最小具名节点，字符串片段提升到字符串。选中运算符可查看包含它的表达式。使用 `--unit` 查看所在函数，函数外回退到文件。已知精确位置也可传 `--start N --end M`，使用 UTF-8 字节区间 [N, M)。完整输出包含路径、行号、字节区间、语言、作用域和 `facts`。

在 [Layout.java](../examples/analysis/Layout.java) 中，`wide` 的声明在第 4 行，读取在第 8 行。用 `control.selectedBlock` 找到对应的 `flow.blocks` 项。该块的 `liveIn` 包含 `wide` 对应的变量 ID，通过 `flow.variables` 可以回到声明。

### 2. 直接比较 PR

```sh
repo=/path/to/ui
head=$(git -C "$repo" rev-parse HEAD)
base=$(git -C "$repo" merge-base origin/main "$head")
source-flow review --repo "$repo" --base "$base" --head "$head" \
  --units --format context-pages -- src/Layout.java src/Screen.java
```

`--units` 不读标准输入。只读取清单中两个提交的原始 Git 对象。它枚举函数或方法，没有函数的非空文件按文件处理。函数之外的代码发生变化时也保留文件项。空文件只计入文件变更。省略 `--base` 会以空版本为基线。没有提交记录的场合可以直接比较两个内存快照，见[可运行示例](../examples/program_facts.py)。

优先用未改动的字节区间匹配，必要时用两端唯一的有名作用域辅助比较。同名重载、匿名函数和重命名可能无法配对。解析失败的文件保留复核，不能据此确认函数增删。调用方原文未变而同名候选定义的内容变化时，调用关系会报告 `calls-changed`。该结果提醒检查候选定义，不能证明运行时一定调用它。

`--units` 默认分析 `syntax,symbols,control,flow,calls`。用 `--facts syntax,symbols,control,flow,calls,value` 可额外分析显式返回表达式。`--facts all` 启用包括跨过程和别名在内的 16 项常用分析。`--facts full` 还包括[专项查询](quality/README.md)。如只需比较控制流，可传 `--facts control`。整段函数有修改时会保留复核，即使选定指标恰好相同。工具不会遍历清单外的文件或扩展项目依赖。

### 3. 复用 ast-grep 规则

```sh
uv run --no-sync python -m jstring annotate --capture TITLE \
  --facts syntax,value examples/polyglot/src/* < examples/polyglot/matches.ndjson
uv run --no-sync python -m jstring review --base HEAD --head HEAD \
  --capture TITLE --facts syntax,calls,value --after examples/linked/matches.ndjson \
  --format context-pages examples/linked/*/*
```

`annotate --facts` 为原记录追加 `analysis`，保留原文和求出的值，适合本地消费。也可用 `--bindings` 对不同规则分别指定捕获名。原有 `at`、不带 `--facts` 的 `annotate` 和记录式 `review` 保持原字符串接口。记录配对、输入校验和资源选项见[PR 接入说明](review.md)。

## 六类事实如何读

- **syntax** 返回节点种类、父节点、子节点数和所属函数。SQL 的 `query.statements` 还描述投影、关系、连接、分组、排序、CTE、嵌套查询和集合操作。不连接数据库，不展开星号和表结构。
- **symbols** 记录形参、局部变量、声明位置、词法范围、读写点和可识别的初始化表达式。点选标识符时聚焦有关声明，选函数时列出整个单元。带初值的声明算第一次写入，参数在入口前已有定义。复合赋值可能同时读写。
- **control** 返回语句级控制流图。入口块为 0，出口块为 1。按边而非 ID 顺序遍历。分支、常见循环、提前返回与部分跳转有独立边。`reachable` 只指图中存在入口路径，不求解条件是否一定成立。复杂度按 1 加显式双向语句分支数计算。遇到未建模的异常、复杂跳转或预算上限，可达性为 `null`。
- **flow** 在完整的控制流图和局部符号表上计算活跃变量。对每个块，出口活跃集是各后继入口集的并集。入口活跃集是本块读取集与出口集中未被本块写入的变量的并集。重复迭代到结果稳定。按声明 ID 区分遮蔽的同名变量。同块读写保守视作入口需要旧值。活跃性不等同于运行时值或某一条实际执行路径。
- **calls** 记录当前函数直接调用的名称、语法实参数量、同名定义候选和同名引用。仅在显式文件和同一解析语言组内按名称匹配，保留多个候选。没有候选可能只是依赖不在清单中。方法重载、接收者类型、动态派发和导入别名均不能仅按名字确定。
- **value** 支持布尔、空值、整数、部分精确浮点数、条件表达式、数组和对象字面量及部分固定键读取。可对简单的局部单赋值初值继续求值。字符串可回退到原求值器，保留有限候选和跨文件位置。查询函数时，`return-sites` 按源码顺序列出带值的显式返回表达式，也支持部分箭头函数、Java lambda 表达式体和 Rust 块尾表达式。空列表只说明没有采集到这样的表达式。未建模运行时隐式返回、所有路径合并或任意过程间传值。只要有未解出的返回表达式，就不输出看似完整的返回值列表。

Java、Python、JS、TS、TSX、ArkTS、Go、C、C++ 与 Rust 覆盖常见的函数结构。各语言只处理能识别的语法子集。SQL 建议选择 `syntax,value`，过程式局部绑定、控制流和活跃集不适用。数组和对象求值集中在 JS 系列与 Python，部分其他语言支持数组。宏、复杂解构、闭包、副作用、潜在别名和隐式转换等可能超出模型。没有编译器级类型系统、通用约束求解器或完整跨过程数据流。

## 结果和资源预算

每项事实都有 `complete` 与 `reasons`，只表示该项在自身模型内的完整程度。例如完整的同名列表不代表已解析动态调用。检视结果 `schemaVersion: 2` 使用 `analyses` 标识选择的事实，`before.facts` 和 `after.facts` 分别给出两版结果。任何选定事实不完整都会保留复核。只有 `unchanged` 从精简清单中排除。

完整报告默认省略求出的值，显式加 `--include-values` 可查看。`--format context-pages` 每行给出一页待复核摘要，保留位置、原因、主要计数及部分控制流指标，省略候选值、原文和完整图。用最后一页的 `omitted = 0` 核对完整性。路径和名称依然可能包含项目标识。程序不会发送源码或调用模型。

双版本共用默认 2,048 条记录预算，函数和文件项都计入。v2 完整 CLI 报告默认最多 32 MiB，可通过 `--max-report-bytes` 调整。超过上限时整份命令报错，不输出半份 JSON。图默认限 256 块，局部绑定输出限 96 个符号、512 处读写，单个标量表达式限制为 16 KiB、256 步、32 层，函数返回表达式最多 32 处。调用索引按语言组限制 200,000 个语法节点，单个函数最多列出 64 个调用点、每处最多 8 个候选。分析预算耗尽会标明原因。

## Python 接口

```python
from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_pages

base = {"panel.py": b"def width():\n    gap = 4\n    return gap * 2\n"}
head = {"panel.py": base["panel.py"].replace(b"= 4", b"= 6")}
inspector = Inspector(head)
result = inspector.at_position("panel.py", 3, 12, facts="symbols,value")
assert result["facts"]["value"]["value"] == 6
report = review(base, head, facts="all", include_values=True)
assert report["items"][0]["after"]["facts"]["value"]["value"] == [12]
pages = list(context_pages(report))
```

同一快照的 `at_many(file, [(start, end), ...], facts=...)` 批量查询指定节点。用 `updated` 传入下一版完整源码映射，复用未变化的语法树，重建受快照约束的索引。调用方负责限制内存输入和结果大小。

## 性能复现

```sh
uv run --no-sync python bench.py --units
```

Apple Silicon、CPython 3.12.14 上，150 个 Java、JS 和 Python 合成文件包含 300 个函数。只改三个函数的局部常量，检视保留 3 个变化函数，297 个未变函数被过滤。双版本分析中位数约 64 ms。独立建立新版快照并求 300 个局部整数约 15 ms。预热一次再取七次中位数。两段计时均不含 Git、进程启动、输入生成与读取、断言和报告序列化。合成样例不能推算实际 PR 的误报率。
