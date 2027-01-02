# 从 PR 的一个实参倒查它由什么组成

已经有 ast-grep 规则时，用 `$X` 捕获完整的位置实参，保留匹配记录里的文件名、文本和 UTF-8 字节区间。对下面的 `mark(add(n))`，选中 `add(n)`。这里问的是这个参数由哪些代码位置组成。

```python
def mark(a): return a
def add(x): return x + 2
def picture(n): return mark(add(n))
def board(): return picture(7)
```

## 从带接收者的调用开始

安装 ast-grep 或把 `AST_GREP` 设为其可执行文件后，在已完成 `uv sync` 的仓库执行以下演示。示例复用同一个 `Canvas.emit($TITLE)` 命中，每次只更换随附的源码。

```sh
uv run --no-sync python -m examples.open_caption
```

[规则](../examples/open_caption.yml)捕获整个 `Labels.badge(title)`。[查询计划](../examples/open_caption.json)指定 `argument_language`、`inputs: "open"`、`receiver: "qualified"` 和 `linkage: "snapshot"`。工具沿这个实参回看辅助函数返回值、局部赋值和跨文件调用，无需预先列出入口。

| 随附源码 | 结果 | 交给下一步检视 |
| --- | --- | --- |
| 局部常量和前缀拼接后传入 | `absent` | 否 |
| 转发 `Board.draw` 第二个形参 | `present`，`Board.java` 第 2 行，形参下标 1 | 是 |
| 缺少 `Labels.java` | `unknown` | 是 |

`variableMasks` 按发现的输入顺序编号，上表仅发现一个输入，因此掩码为 1。开放输入表示在本次提供的源码和契约假设下仍可变化的参数。它可能由未提供的内部代码控制。结果不判断外部信任边界，也不判断多处独立的固定调用之间是否存在控制依赖。

`receiver: "qualified"` 也适用于 `argument_sources` 的快照文字返回模型。支持单段名称和成员，假设取成员没有副作用，未推断动态派发。保留实参次序和接收者、成员的身份摘要。改接收者、成员、实参数量或选中的位置都需复核。重用同一接收者名称导致解析不唯一、链式取值、可选调用和计算属性等情况会保留为未知。原生语言仍须满足各自的文本与调用约束。

## 只有一部分输入能到达调用时

同一条规则还可以在 `argument_language` 的快照契约中指定 `"conditions":"linked"`。演示后半段会比较下面两种调用方。

```java
if (right.equals("rose")) {
    Palette.paint(right);
}
```

调用方的第二个形参依然会出现在 `origins`。只允许一个取值到达时，`variableMasks` 为 `[0]`。把条件改为 `right.equals("rose") || right.equals("blue")` 后，同一形参可以改变标题，掩码变为 `[1]`。不启用条件分析时，两者都按开放输入处理。

每次实参传递把本层条件和上层调用绑定在一起。若输出只读取 `x` 而条件还读取 `y`，`dataMasks` 和 `guardMasks` 可分别查看两者。`guardSites` 列出相关文件和行号。不同调用点约束各自的输入，固定值之间的差异应另用 `text-change` 比较。所有候选路径都不可达时会保留为未知。

### 条件检查的是副本时

```java
static void draw(String title, String other) {
    String key = "v-" + title;
    if (key.equals("v-sun")) {
        View.paint(title);
    }
}
```

仍用 `"conditions":"linked"`。工具沿条件处的读操作回看对应写入，并把拼接表达式和传给 `paint` 的值放在同一次调用里计算。这里能到达的位置只允许 `title` 取一个值。若在调用前执行 `title = other`，条件约束旧值，传入的是另一个仍可变化的参数。

检视上下文中的 `guardWrites` 标出条件直接读取的局部变量写入位置。还可在判断里直接使用拼接或可解析的文本辅助函数。无法确定单一写入时保留检视。

支持 Java、JavaScript、TypeScript、TSX、ArkTS、Python 和 Go 的独立调用语句、形参和局部文本、文字相等、部分前后缀和包含判断以及语言对应的长度单位。最多组合八个测试和 64 个调用向量。条件仅覆盖从实参和条件形参实际追到的函数。辅助函数内部的自由分支、循环和隐含异常等仍需复核。

### 两个分支都改写同一变量

把 [现成计划](../examples/joined_caption.json) 和 [绘图规则](../examples/open_caption.yml) 一起使用。已有规则可把计划中的规则 ID 和 `capture` 换成自己的名称。此查询对快照中的开放文本输入使用 `"conditions":"linked","joins":"paths"`，同时启用联合文本比较。

```java
String first = "w";
String second = "ave";
if (right.equals("sea")) {
    first = "wa";
    second = "ve";
}
Palette.paint(first + second);
```

同一个分支里的两次写入必须一起取用。两条路径分别给出 `"w" + "ave"` 和 `"wa" + "ve"`，观察到的标题相同。把 `"ave"` 改成 `"ide"` 后，输入只参与条件判断，仍能改变标题。可直接运行 `uv run --no-sync python -m examples.open_caption` 查看 `sameAfterJoin` 和 `changesAtJoin`。

工具按声明和控制流确定每次读取来自哪一次赋值，保留提前返回的影响。上游分支决定的文本还可以在本层或下游重新检查。`joinedReads` 记录读取位置和候选写入所在行。单条路线中的 `dataMasks` 描述参与计算的开放输入，`guardMasks` 描述参与条件的输入，`variableMasks` 描述哪些输入可以独立改变结果。相同固定结果可推迟此项检视，受条件影响的结果仍会留队。

适用于上述七种过程语法的无环前缀和可确定的赋值。最多组合八个谓词。循环、隐式转换、未确认的写入及无法比较的开放文本组合保留为未知。推迟仅表示在约定的输入模型和已提供调用路径内证明文本不变。

### 条件写在表达式里

Java、JavaScript、TypeScript、TSX、ArkTS 和 Python 还可以直接选择包含条件的实参。沿用同一份 `joins` 计划。

```java
Canvas.emit(title.equals("ink") ? title : "ink");
```

取第一项时 `title` 已经等于 `"ink"`，取第二项也只会得到 `"ink"`。把默认值改成 `"blue"` 才会有两个可能的标题。支持局部变量初始化、直接实参、传给纯文本辅助函数的实参，以及同一条件控制的多段拼接。调用点和条件的位置分别记录，模型上下文中的 `inlineTests` 指向条件所在行。Go 没有三元运算符，分支赋值可用上一节的方式。

### 辅助函数根据实参选择返回值

```python
# captions.py
def label(t):
    return "r" if t == "r" else "s"

# board.py
from captions import label

def draw(x, y):
    paint(label(x) + label(y))
```

两个调用共用一处声明，各自的条件只能读取这次传入的实参。两个输入都只参与条件选择，因此 `dataMasks` 为 `[0]`，`guardMasks` 和 `variableMasks` 均为 `[3]`。若把返回式改为 `t if t == "r" else "r"`，两次返回都会固定为 `"r"`。

同一份跨文件快照可以包含直接辅助函数、它们的局部文本初始化和嵌套返回。若调用方再检查 `label(x)`，求解器会先分析辅助函数的决定，再分析调用处的条件。递归、分派不明或不受支持的返回分支会留队。

### 条件块内提前返回

```go
func badge(word string) string {
    if word == "ink" {
        return word
    }
    return "ink"
}
```

在七种过程语法中，可以用相同的计划判断上述文本结果。求解器按照源码中的顺序检查各次返回。前面已返回的路径不会再次执行后面的判断。显式 `else`、嵌套分支和连续的提前返回可组合使用。可在第一个分支之前定义不可变文本局部量。每条分支都需要有可识别的文本返回值。条件块包含其他操作、无法确认的调用或缺少返回时留队。

## 布尔控制与文本来源

在 `joins: "paths"` 上加 `flags: "booleans"`，可同时跟踪布尔开关和文字。以下调用最终到达另一个文件的 `canvas.emit(title)`。

```python
def draw(day: bool, x: str):
    paint(x if day else "ink")
```

按本例的 `origins` 顺序，第一位是 `x`，第二位是 `day`。`booleanMask` 为 2，标识布尔输入。`dataMasks` 为 `[1]`，`guardMasks` 为 `[2]`，`variableMasks` 为 `[3]`。固定其中一个输入，改变另一个，都可能改变送达的文字。若只在 `day` 为真时调用 `paint(x)`，开关只影响能否到达，`variableMasks` 变成 `[1]`。若改成 `paint(x if day and x == "ink" else "ink")`，所有可达结果都相同。

这一契约适用于 Java、Go、Python、JavaScript、TypeScript、TSX 和 ArkTS 的普通布尔值。支持直接判断、取反、逻辑组合、复制、分支赋值和跨文件传参。未标注类型且只用作布尔控制的输入按布尔值建模。类型冲突、把同一输入同时当作布尔和文本、无法解析的调用仍交给复核。所有位掩码都按实际报告的 `origins` 解读。

### 把判断存进局部变量或交给辅助函数

上面的演示命令也会运行[布尔控制查询](../examples/flag_caption.json)。它复用同一个 Java 标题命中，考察调用方的以下代码。

```java
boolean ok = day && Colors.matches(title);
String choice = "ink";
if (ok) { choice = title; }
Palette.paint(choice);
```

当另一个文件里的 `matches` 返回 `s.equals("ink")` 时，两个分支送达的都是 `"ink"`，返回 `fixedByFlag`。只改成 `s.equals("blue")`，两个输入都可能改变标题，返回 `changedByFlag`，保留检视。求解按表达式原来所在的语句和调用位置取值。之后重写 `title` 不会改写先前算出的 `ok`。

布尔表达式可以用作局部值、实参或辅助函数的返回值。支持文字判等、前后缀、包含、长度等已有条件以及布尔常量比较。所有辅助函数与局部判断共用 8 个基本测试的上限。递归、无法解析的谓词或耗尽预算都保留为未知。

### 比较值来自局部赋值

启用 `joins: "paths"` 后，比较的一侧可以是由局部赋值、复制和 `+` 拼接得到的固定文本。比如 `a = "in"` 和 `key = a + "k"` 之后，`paint(x if x == key else "ink")` 始终选择相同的标题。等式可交换两侧。前缀、后缀和包含判断也可使用固定局部值。

求解从实际比较处回看各次写入。多条路径到达同一读取时，仅当这些写入能证明同一个值才合并为常量。每个模式最多展开 32 个节点，深度上限 12，比较文本最长 16 个字符。检视上下文的 `patternWrites` 列出定义行，证明仅保留结构、长度和源码位置。无法解析的写入或超过上限的查询继续复核。

### 同一分支选择比较值与结果

如果多次写入给出不同的已知文本，`joins: "paths"` 也能追踪实际选中的一项。例如下方 `key` 可能是两个值，但只有 `day` 为假才会转发 `x`。这时 `key` 一定是 `"ink"`。

```python
key = "sky" if day else "ink"
paint(x if x == key and not day else "ink")
```

开启 `flags: "booleans"` 后，这个例子的标题固定。将 `not day` 改成 `day`，两个输入都能影响标题。支持比较值来自分支赋值、条件表达式以及它们与常量的拼接。检视上下文用 `patternChoices` 标出比较行和候选数。每个候选消耗两项基本测试，最多四个候选，并与其余判断共用八项上限。每条可达路径都必须命中唯一的比较值。缺失、歧义或超过预算都会留队。

### 固定值上游的可达条件

在 `joins: "paths"` 下，即使某层没有使用形参，仍会从这个函数沿快照内的直接调用继续检查上游条件，包括无参中转。假设 `route()` 的函数体只有 `paint("ink")`，调用方写着 `if day and not day: route()`，就没有可到达的观测。此时返回未知并保留检视。若改为 `if day: route()`，可达时标题固定。这里 `day` 出现在控制来源中，文本来源为空。

`controlCalls` 单列只传递可达条件的调用数，检视上下文的 `controlCallSites` 标记相应位置。多个调用点分别求解。同一声明在不同调用点不能同时充当布尔和文本输入。结果仅涉及快照内支持的调用与普通完成路径，不能推断未提供代码中的调用或运行时信任边界。

### 模板插值和拼接调用

`inputs: "open"` 支持 Python 的普通 f-string、JavaScript、TypeScript、TSX 和 ArkTS 的无标签模板，以及 Java 的 `String.concat`。下列三种表达式按相同的文字拼接顺序求解。

| 源码 | 表达式 |
| --- | --- |
| Python | `f"in{x}"` |
| JavaScript 系 | <code>&#96;in${x}&#96;</code> |
| Java | `"in".concat(x)` |

例如 `paint(f"in{x}" if x == "k" else "ink")` 在启用分支路径后可判定为固定。模板可嵌在局部赋值、实参、受支持的比较条件和辅助函数返回值中。条件模型也能跟踪同一个参数被重复插入的情况。报告的 `compositions` 列出实际使用的写法。片段仅保留位置及比较所需的匿名信息。

契约要求各插值项都是普通文本。带格式说明符、显式转换、标签、转义、多行文本等情况暂不求解。模板最多含 32 个片段，嵌套仍受整个表达式预算约束。

## 先把查询范围选小

| 希望看到什么 | `argument_sources` 契约 |
|---|---|
| 本函数内的简单局部定义、括号、加法与形参 | `{"boundary":"function","selection":"argument"}` |
| 再展开同文件的简单辅助函数返回式 | `{"boundary":"function","selection":"argument","returns":"expressions"}` |
| 继续沿本次提供的文件找直接调用方 | `{"boundary":"snapshot","selection":"argument","returns":"expressions"}` |

本例第一种查询遇到 `add` 会报告未支持。第二种能指出 `2` 和 `picture` 的形参 `n`。第三种再把 `n` 关联到 `board` 中的 `7`，得到 `literal-only`。去掉 `board` 时，`n` 仍然开放。加入另一条 `def copy(t): return picture(t)` 时，两种调用都存在，结果为 `mixed`。

对于 `draw(x, y)` 中的 `x + y`，若来处分别是 `draw(p, 1)` 和 `draw(2, q)`，两种调用各有一个开放参数。调用编号 `invocation` 让同一次调用的实参保持在一起，不会拼出从未出现的 `draw(2, 1)`。返回式中的形参也只展开到当前调用的实参。查看完整报告的 `nodes` 可沿 `edges[].to` 回到每一处源码。

## 倒查同文件的文字辅助函数

```java
class Labels {
    static String badge(String name) {
        final String tag = "plot-" + name;
        return tag;
    }
    static void paint(String title) { draw(badge(title)); }
    static void first() { paint("red"); }
    static void second() { paint("blue"); }
}
```

捕获 `badge(title)`，使用下面的 `argument_sources` 契约。

```json
{"boundary":"snapshot","selection":"argument","returns":"text","resolution":"direct-names","callerIndex":"by-name","agreement":"expressions"}
```

两位调用方的值都能追到字面量，来源分类为 `literal-only`。两棵有序表达式树的字面量拼写不同，`agreement.comparison` 为 `divergent`，`--queue argument-agreement` 仍保留。把两处都改成同一拼写才会合并。要止于当前函数形参，可改用 `{"boundary":"function","selection":"argument","returns":"text"}`，本例会留下开放形参。

适用于 Java 静态方法、JavaScript、TypeScript、TSX、ArkTS、Python、Go 的普通直接函数。假定普通文字拼接，没有隐式转换和重载。只接受同文件可唯一绑定的同步辅助函数、最多八条单次初始化和一处返回，也核对被丢弃的实参及未使用的初始化。存在无法解释的调用、递归、动态写入或预算不足时保留未决。此选项不与整数运算、范围和 C++ 写效果模型混用。详见[七种语法的手标对照](../evaluation/quality/text_origin.md)。

C、C++ 和 Rust 的同一选项支持[只读文字声明与转交](../evaluation/quality/native_caption.md)。接收函数和辅助函数需在同文件内明确绑定。C 和 C++ 使用 `const char *`，Rust 使用 `&str`，遇到可写存储、分支或预处理保留复核。

## 辅助函数和调用者分布在不同文件

```json
{"boundary":"snapshot","selection":"argument","returns":"text","linkage":"snapshot","agreement":"expressions"}
```

把下面三份源码一起交给检视器，命中 `emit(Labels.badge(title))` 时只选中 `Labels.badge(title)`。

```java
// View.java
class View { static void paint(String title) { emit(Labels.badge(title)); } }
// Labels.java
class Labels { static String badge(String shade) { return "ink" + shade; } }
// Board.java
class Board { static void draw() { View.paint("blue"); } }
```

`View.java` 的实参进入 `Labels.java` 的返回式后，从 `shade` 回到本次的 `title`，再追到 `Board.java` 里的字面量。完整报告保留每个位置的文件和 UTF-8 字节区间。多个调用方的参数分别代入，即使某辅助函数在同一表达式里出现两次，也不会串用实参。

只有明确传入的文件参与解析。去掉 `Board.java` 时形参开放，去掉 `Labels.java` 时助手未解析。即使图上全为字面量，也只表示给定快照中能追到的值来源，不保证不同调用得到相同文字。`agreement` 可选，用于判断表达式是否一致。若要检查只改辅助文件的 PR，可对两侧提供同一个未变化命中的记录，启用 `align_text_origins=True`，通过 `text-change` 比较最终文字。

Java 支持普通类的静态方法，Python 支持同目录的显式导入，JS、TS、TSX 和 ArkTS 支持同目录具名导入与导出，Go 支持同包普通函数。自动识别显式导入别名。此模式提供自己的调用索引，无需指定 `resolution` 或 `callerIndex`。假定普通文字拼接和无额外初始化效果。动态加载、歧义、递归、未解析助手及超预算会保留复核。

### 只有命中位置，入口未知

请求 `argument_language` 时可把开放参数作为输入。这个模式从所选实参开始倒查给定快照，遇到没有已解析调用方的形参就把它记为开放，不要求点名入口函数。

```json
{"model":"text","question":"changes","selection":"argument","inputs":"open","linkage":"snapshot"}
```

`origins` 按发现顺序列出形参位置，`index` 指向声明时的位置，零代表第一个形参。每个调用组合都有独立的 `variableMasks` 数字，最低位对应 `origins[0]`。某位为 1 表示固定其他输入、仅改变这一项时，可以找到都到达命中点而最终文字不同的两个输入。重复读取的同一形参共享取值。不同调用者传入两个不同的固定文字，不会由此产生开放输入。

如要计入命中函数内的简单条件，可加 `"conditions":"local"`，只出现在条件里的形参可用 `"guardInputs":"parameters"` 补入同一张图。多个输入受关联条件约束时可加 `"identity":"joint"`。例如只有 `("a","b")` 和 `("b","a")` 两种允许的输入，拼接后可以得到两个不同的结果，但单独改变任一项都无法维持条件。此时 `jointOnly` 为真，`variableMasks` 为零，仍需检视。

每张图至多 32 个不同的开放形参。`present` 表示至少一种调用组合下可变，`absent` 只表明在所给数据与条件模型中没有找到可变的到达结果。缺少声明、路径无法解释或达到预算时保留复核。开放不等于来自外部，也不代表实际能被特定人员控制。

### 两个入口参数中哪个能改变结果

延续前面的 `View` 和 `Labels`，把上游改成下面的函数。

```java
class Board {
    static void draw(String left, String right) { View.paint(right); }
}
```

对 `Labels.badge(title)` 请求 `argument_language`，使用以下条件。

```json
{"model":"text","question":"changes","selection":"argument","linkage":"snapshot","entry":"draw","entryFile":"Board.java","inputMask":1}
```

`inputMask` 的第一个低位表示 `left`。此时 `comparison` 为 `absent`，因为固定 `right` 时改变 `left` 并不能改变最终文字。改用 `inputMask: 2`，则为 `present`。两次的 `usedMask` 都是 2。掩码按上游声明位置解释，开放参数建模为任意有限文字，包括空串。重复读取同一参数时始终使用同一个值。

若辅助函数直接返回固定文字，即使数据依赖消失也要能确认指定入口调用路径。入口不存在或无从确认时留队。`argument-language` 队列还会复算图、实参对应关系和文字证据。结论只针对声明的输入组和到达观察点的情况，不能说明外部人员实际控制哪些参数。支持前文七种语法及下文三种原生语法的受限文字子集，亦可将链接选项用于 `dfa` 属性判定。

### 对齐同名调用路径

使用 [Java 示例](../examples/linked_caption.py) 和 [ast-grep 规则](../examples/linked_caption.yml) 验证一次只改上游的 PR。需要提供 ast-grep 可执行文件，可用 `AST_GREP` 设置路径。

```sh
uv run --no-sync python -m examples.linked_caption
```

`Palette.java` 中只匹配一次 `emit(Labels.badge(title))`。`Board.java` 中的 `north` 与 `south` 分别传入不同的常量。PR 只改后者的值。结果会显示 `same = 1`、`different = 1`，首个变化指向 `Board.java` 第 3 行，输出不含文字内容。

配置[规则计划](../examples/linked_caption.json)中的 `text-change` 队列时，提供两侧的匹配记录。链接模式按每一层的源文件、声明名和形参数对齐调用链。两位调用者交换了文字，即使整组值没变也会计作两次变化。只调整函数的书写顺序不会改变结论。新增和消失的路径分别计入 `added`、`removed`。`first` 的两组位置从命中往上游排列。

只比较有限且全部封闭的文字来源图，每侧最多 64 种调用组合。多次调用沿相同的具名路径、同一路径上的分支仍有多种值、存在开放形参、带有未解释的转义或缺少必要声明时保留复核。未启用 `linkage` 的文字比较仍要求每一侧的最终值唯一。

### C、C++ 和 Rust 的跨文件只读文字

同样的 `linkage` 选项也支持受限的原生文字转交。C/C++ 支持 `const char *`，要求同目录内可见且吻合的函数原型，或已提供的直接引用、只含声明的头文件。观察点可止于可见的 `void` 原型，返回文字的助手则需要可核对的定义。Rust 支持一个 crate 根的文件模块、`pub fn`、直接 `use` 别名和 `&str`。借用文字返回只接受单一输入生命周期的省略形式。

三种语法在这个模式下都要求局部变量只初始化一次。允许只读文字、转交和简单的单返回函数。可写指针、宏、隐式转换、歧义模块和找不到的辅助函数定义会保留复核。只检查给定快照，不读取系统头文件、不运行构建脚本。

## 追踪局部容器的别名与追加顺序

```java
class Labels {
    static void paint(String tone) {
        StringBuilder label = new StringBuilder("plot-");
        StringBuilder other = label;
        other.append(tone);
        other = new StringBuilder("unused");
        draw(label.toString());
    }
    static void example() { paint("red"); }
}
```

捕获 `label.toString()`，使用以下 `argument_sources` 契约。

```json
{"boundary":"snapshot","selection":"argument","returns":"text","storage":"accumulators","resolution":"direct-names","callerIndex":"by-name","agreement":"expressions"}
```

从末行倒查，第二个名称第一次追加写入原对象，再次赋值时改指新对象。第一个对象的结果由开头的字面量和调用方传入的实参组成。没有调用方时，`tone` 保持开放。使用 `--align-text-origins --queue text-change` 还可以[比较两次提交](review-queue.zh.md)。

| 语法 | 新建与追加 | 取值 |
|---|---|---|
| Java | `new StringBuilder()` 或一个文字种子，`append(text)` | `b.toString()` |
| Python | 列表字面量、`append(text)` | `"".join(b)` |
| JavaScript、TypeScript、TSX、ArkTS | 数组字面量、`push(text)` | `b.join("")` |
| Go | [标准库零值构造器](../evaluation/quality/go_caption.md) `var b strings.Builder`、`WriteString(text)`，不复制构造器 | `b.String()` |

局部变量保存的文字按读取时刻取值。例如 `label = "".join(parts)` 之后再 `parts.append(label)`，早先的 `label` 只包含追加前的元素。`storageEvents` 中的 `snapshot` 标出先前保存的位置。参见[多次读取及追加](../evaluation/quality/snapshot_text.md)。

只看顺序执行的局部语句，最多 48 条前缀、8 个新建对象、每个 32 个文字片段，仍受原有分析预算限制。普通文字、复制、加法和分组可作为片段。假定标准容器行为。分支修改、通过未知函数暴露对象、其他方法或非空连接符会留给复核。详见[六种语法的对照](../evaluation/quality/accumulators.md)。

## 让辅助函数写入同一对象

在上述 `storage` 选项基础上添加 `"writes":"local"`，可以沿同一文件里的直接调用，区分接收对象和要追加的文字。适用于 Java、Python、JavaScript、TypeScript、TSX、ArkTS。Java 辅助函数使用普通静态 void 方法。

```python
def put(parts, label):
    alias = parts
    alias.append(label)

def caption(name):
    current = []
    saved = current
    put(saved, "top")
    current = []
    put(current, name)
    draw("".join(saved))
```

对 `draw` 的完整实参使用以下契约。上述 `saved` 的文字全部来自字面量。改为读取 `current` 后，`name` 仍然开放。若两个追加实参指向同一对象，按辅助函数实际执行的先后顺序记录。未知调用、递归和无法确定的别名保留复核。详见[辅助写入对照](../evaluation/quality/caption_write.md)。

```json
{"boundary":"snapshot","selection":"argument","returns":"text","storage":"accumulators","writes":"local","resolution":"direct-names","callerIndex":"by-name","agreement":"expressions"}
```

## 复用现有的匹配结果

[准备两个提交各自的记录](pr-guide.zh.md)。文件列表须包含需要分析的源码。只给出改动文件时，未提供的调用方不在结论范围内。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts argument_sources \
  --contract '{"boundary":"snapshot","selection":"argument","returns":"expressions"}' \
  --explain-differences --format context-pages -- draw.py
```

`selection` 省略时沿用局部变量读取入口。指定 `argument` 时，要求普通、直接、位置传参的完整实参，包括属于该实参的分组括号。命名传参、展开、列表内写入和部分子表达式留给复核。上述入口用于 Java、JavaScript、TypeScript、TSX、ArkTS、Python、Go、Rust、C、C++ 的受支持子集。SQL 使用单独的查询事实。

两边都能配对且需复核时，`--explain-differences` 最多给一处可观察差异。`result` 是结果字段有变，`evidence` 说明证据不同，`unmapped` 表示未能可靠映射位置，`limit` 表示比较预算用尽。它不改变排队结果，也不保证找到了根因。部分记录没有可用提示。新来源契约在模型上下文里另给最多三个叶子位置和省略数。查看完整图时用 `--format report`，默认不输出具体值。

## 怎样解释范围

- `literal-only` 只说明在给定源码和假设内，结构数据叶子全是字面量。控制条件、间接写入、动态分派、未提供的文件以及同名重载都需要另外核实。这个分类不能证明值在两版相同或行为安全。
- `parameter-component` 说明每一种可展开的组合都带有开放形参。`mixed` 表示也有仅含字面量的组合。参数可能来自固定上游，计算也可能抵消其影响。这两类均无法直接证明外部可控。
- 回查到形参时才建调用索引。`indexUsed` 记录是否触发，`openParameters` 记录没有已知调用方的形参节点数。若索引中该语言组有无法绑定的调用，哪怕与所查位置无关，也会放弃跨调用结论。未触发索引时 `unresolvedSites` 为 `null`。
- 递归、超限、缺失或无法确认的绑定保留未决，不能用已找到的部分叶子关闭问题。单次快照回查最多 96 个节点、128 条边、256 处证据、32 个函数、6 层调用、64 组来源组合和 8192 单位工作量。外层索引也有独立限制。超过预算后缩小输入范围要重新确认假设。

## 跨文件传递拼好的文本

当 PR 只改了上游容器的构造过程，仍可以选下游的完整实参。比如 `panel.py` 的 `paint(title)` 将 `title` 交给绘图接口，`board.py` 从同级文件导入 `paint`。

```python
from panel import paint

def draw(tone):
    pieces = ["ink"]
    brush = pieces
    brush.append(tone)
    saved = "".join(pieces)
    brush.append("later")
    paint(saved)
```

对下游绘图调用的 `title` 提交 `argument_sources`，追踪所有结构上的来源。

```json
{"boundary":"snapshot","selection":"argument","returns":"text","linkage":"snapshot","storage":"accumulators","writes":"local"}
```

需要判断入口值是否能改变到达的文本时，使用 `argument_language`。

```json
{"model":"text","selection":"argument","question":"changes","inputs":"open","linkage":"snapshot","conditions":"linked","joins":"paths","storage":"accumulators","writes":"local"}
```

`brush` 与 `pieces` 指向同一对象，`tone` 是上游开放输入。`saved` 只读到当时已经追加的内容。换成直接传 `"ink" + tone` 不改变观察结果，换成 `tone + "ink"` 则可能改变。给有明确接收者的调用配合 `"receiver":"qualified"` 和 `--align-text-origins`，可以用 [text-change 队列](paired-text.zh.md)比较两版。

- `linkage` 描述传递文本的函数调用范围。使用局部容器时还需显式声明 `writes`。`local` 允许当前过程追加或使用同文件的已解析追加函数。创建、别名、重绑、追加以及保存文本的顺序会随证据回读。新调用帧不继承上一帧的容器编号。
- 支持 Java 的 `StringBuilder`、Python 列表以及 JS、TS、TSX、ArkTS 的数组。Go 支持同包文件中零值 `strings.Builder` 的直接 `WriteString` 和 `String`，允许显式标准库别名，拒绝复制。
- 一次构造过程要求可按顺序还原。对象逃逸、未知修改、未解析导入或条件写入不能证明固定时保留未知。不同调用者的选择和同一路径中输入的变化分别判断。

### 追加函数在另一个文件

在上述两种契约中将 `writes` 改为 `snapshot`，保留 `storage` 和 `linkage`。下面是两个同级 Python 文件。`put` 可以先在本地给形参起别名，也可以把追加工作转交给另一个能解析的函数。

```python
# brush.py
def put(left, right, word):
    left.append("ink")
    right.append(word)
```

```python
# board.py
from brush import put
from panel import paint

def draw(tone):
    items = []
    alias = items
    put(items, alias, tone)
    paint("".join(items))
```

函数摘要按形参位置记录追加操作。在调用处先绑定实际对象，再逐条写入。上例把 `"ink"` 和 `tone` 按顺序追加到同一对象。把 `alias = items` 改成 `alias = []` 后，第二笔写入属于另一个对象，下游只会接到 `"ink"`。调用处是否传入同一对象不会改变函数摘要本身。

支持 Java 静态方法、Python 顶层函数，以及 JS、TS、TSX、ArkTS 同级模块的直接调用。最多六层追加助手。`writerSites` 给出调用和目标位置，`storageEvents` 的 `termOwners` 用 0 表示本次调用实参，正整数是提供常量的辅助函数在这条路径中的序号，从 1 开始。报告可以保留源文件和位置，不必附上文本内容。Go 的构造器仍只支持本地直接写入。递归、异步、条件追加、未知引用、未解析的导入和非追加修改不会形成闭合证明。
