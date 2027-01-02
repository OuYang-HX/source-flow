# 调用实参和返回值是否共享同一块存储

## 只改辅助函数的 PR

在仓库根目录运行一次完整的 Java 示例。需要 Source Flow 运行环境和可执行的 ast-grep。可以用 `AST_GREP` 指定它的位置。示例只解析源码。

```sh
uv run --no-sync python -m examples.palette_change
```

[示例快照](../examples/palette_change.py)只改动 `Brush.java` 中的一行。

```diff
- copy[0] = page[0].clone();
+ copy[0] = page[0];
  copy[0][1] = 9;
```

`Palette.java` 完全不变。[两条 ast-grep 规则](../examples/palette_change.yml)只匹配交出画布的调用和比较表达式，两次提交可以复用相同的命中范围。[四份问题契约](../examples/palette_change.json)按各自的快照独立求解。

| 问题 | 变更前 | 变更后 | 是否留队 |
| --- | --- | --- | --- |
| 第一块画布与副本有共享吗 | 分离 | 共享第一行 | 是 |
| 第一块画布与备用画布有共享吗 | 分离 | 分离 | 否 |
| `update` 写过已标记的画布吗 | 只写独立副本 | 写到原图的第二列 | 是 |
| `page == copy` 和按内容比较的结果一致吗 | 两者均为假 | 引用不同但内容相同 | 是 |

这四个问题只需要两个原始命中。实际接入 PR 时要把受影响的既有调用点及两侧依赖放入输入。如果只提供被改的文件和变更行，未变的观察点不会自动出现。`seal` 是显式声明的无副作用标记，比较意图由契约给出。

## 直接核对两个实参

用 ast-grep 匹配整次调用 `emit($BRUSH, $BACKUP, $CANVAS)`，计划里填 `"match": true`，问题选 `object_sharing`。给出下面的契约即可比较第一个与第三个实参，局部变量名由程序决定。

```json
{"selection":"argument","originArgument":0,"argument":2}
```

序号从 0 起，两个位置必须不同。`originArgument` 和 `origin` 只能使用一个。调用中最多 8 个位置，任何实参中有无法解释的副作用时都保留复核。两个实参都来自同一对象时返回 `same`。外层不同但存在共享子对象时返回 `nested`。`separate` 需要两侧可达对象完全分离。C 和 C++ 比较底层数组，允许不同的有效元素偏移。

安装 ast-grep 后运行 [Java 绘图示例](../examples/brush_roles.py)，会读取[一条规则](../examples/brush_roles.yml)并按[两份契约](../examples/brush_roles.json)分别检视 PR。只执行定位工具和分析器，无需构建 Java 项目。

```sh
uv run --no-sync python -m examples.brush_roles
```

```text
0 1 needs review 0
0 2 needs review 1
```

示例里备用色带一直是独立数组，画布在新版本改成和画笔共享。序号组合 `0,2` 单独进入复核队列。完整报告保留两个表达式的范围，精简上下文记录序号、来源行和共享对象行号。

遇到条件改绑、提前返回或分支中的调用时，可用[分支分析](../evaluation/quality/storage_branches.md)逐一核对可达输入。

## 经过辅助函数的对象

比较两份画布的行是否共享时，可以在原有契约里打开辅助函数分析。`locals` 只解释同文件的普通直接调用，`snapshot` 允许在本次提供的源码中解析明确的文件依赖。

```json
{"selection":"argument","originArgument":0,"argument":1,"helpers":"snapshot"}
```

```python
# brush.py
def transfer(src, dst):
    dst[0] = src[0]

# page.py
from brush import transfer

def draw():
    a = [[1]]
    b = [[2]]
    transfer(a, b)
    emit(a, b)
```

用 ast-grep 定位 `emit(a, b)`，把两个文件同时交给分析器。示例结果为 `nested`，因为外层列表不同，第一行是同一个对象。若仅将 `transfer` 的函数体改为 `dst = src`，形参在返回时消失，调用方仍然持有两份独立列表，结果为 `separate`。PR 两版中只要有一版存在共享或无法判定，该候选就留队。

- 支持 Java 静态方法、Go 同包切片、Python 普通列表以及 JavaScript、TypeScript、TSX、ArkTS 数组。只解析快照内可唯一定位的声明，不加载模块。外部调用、动态分派、名称遮蔽、递归和有歧义的求值顺序保留复核。
- 每次调用使用独立的变量绑定，所有栈帧共用对象存储。允许参数转发、别名写入和尾部返回值。两次调用即使在同一行创建了内容相同的数组，也会分配不同的标识。`branches` 可同时分析调用方的条件路径。
- 证据含 `helperTrace`、`calls` 和对象图。`objects[].frame` 为 0 时对象由调用方创建，为正数时指向 `calls[frame-1]`。队列会重新执行读写步骤并核对两侧对象图。分离只描述观察时的关系，不能保证交出后没有人修改对象。
- 每条路径最多 32 次辅助调用，调用栈至多 8 层，累计 768 个语句动作与表达式节点，其他对象和元素限制同下。超过预算返回 `exhausted`。

## 把开关传给辅助函数

可以同时给 `object_sharing` 和 `object_writes` 指定 `branches` 和 `helpers`。调用方的简单布尔或整数形参可作为位置实参直接传入辅助函数。分析器保持每组输入的一致性，分别求解实际到达的分支、写入和辅助函数返回值。

```python
def tint(a, b, on):
    if on:
        b[0] = a[0]

def clear(b, on):
    if on:
        b[0] = [4]

def paint(day, warm):
    a = [[1]]
    b = [[2]]
    tint(a, b, day)
    clear(b, warm)
    emit(a, b)
```

```json
{"selection":"argument","originArgument":0,"argument":1,"branches":"booleans","helpers":"locals"}
```

第一参数占最低位。结果 `matchingRows = [1]` 表示只有 `day=true, warm=false` 时内部仍共享一行。如果把第二次调用改为 `clear(b, day)`，两次开关一致，所有到达观察点的行均已分离。辅助函数的提前返回只结束该次调用。调用方提前退出则从 `reachedRows` 中排除相应输入。

`booleans` 使用布尔值，`zero-tests` 仅区分零与非零，无法据此断言某个非零值等于 2。最多 4 个调用方参数，每组输入最多执行 64 个辅助分支。保留已有的直线语句、普通块状 `if`、布尔组合和提前返回。未支持的条件、传参或任一到达路径不确定时保留复核。队列核对每行输入和各调用栈帧的选择，精简结果给出第一组触发输入及相应证据。

## 字典和对象字段

Python 字典和 JavaScript、TypeScript、TSX、ArkTS 的普通对象可以与数组任意嵌套。`helpers` 模式在同文件和跨文件转调中统一识别键名，报告只使用本次问题内部的字段编号。

```javascript
function attach(source, target) {
    target.tile = { line: source["row"] };
}
function paint() {
    let a = { row: [1, 2] };
    let b = {};
    attach(a, b);
    emit(a, b);
}
```

`a.row` 和 `b.tile.line` 是同一行。支持写入普通数据字段、添加字段、对象展开和 Python 字典 `copy()`。展开时重复字段按求值顺序覆盖。Python 只接受简单字符串键，JS 系列也接受固定点号属性。动态键、缺失字段读取、访问器、原型和可能触发自定义行为的表达式保留未知。每个对象最多 64 个字段，单问题最多 128 个字段名。

`object_writes` 能标出写入的字段编号。`object_comparison` 按键比较普通记录，忽略声明顺序。差异路径中的整数表示数组下标，`{"field":0}` 表示当前问题内编号为 0 的字段。

## Go 切片区间

`helpers` 模式下，`base[lo:hi]` 保留对原存储的引用。观察范围只包括当前长度内可见的元素以及由它们可达的有界子切片，不推断容量之外的行为。

```go
func paint() {
    base := []int{1, 2, 3, 4}
    a := base[1:3]
    b := base[2:]
    emit(a, b)
}
```

`a` 和 `b` 的交集是原数组的 `[2,3)`。结果为 `overlap`，证据中的 `overlaps` 记录底层存储编号、两个视图及交集的首尾位置。相同可见区间为 `same`。两个外层区间不相交时还需检查所有可见行，内层共享为 `nested`，所有层都不重叠才是 `separate`。

- 下标和切片边界可从实参或返回值推导。`copy(dst, src)` 写入的元素个数取两个长度中的较小值。即使区间重叠，也会先取得那些位置的原值，并跟踪复制数量和行引用。
- 对 `object_writes` 而言，`seal(a)` 固定原存储中当时可见的位置，通过另一个视图写入同一位置仍算命中。报告中的 `protectedCells` 给出底层存储编号和绝对下标。
- 空区间、依赖额外容量的重新切片、三下标形式和可能重新分配底层存储的操作保持未知。最多 64 个对象及视图，投影后最多 128 个元素位置和 128 个区间交集。

## 浅复制与末尾更新

在 `helpers` 模式下，`b = a.copy()` 创建新的外层数组。如果 `a = [[1]]`，两者仍会共享第一行。替换 `b[0]` 只改动副本，写入 `b[0][0]` 会同时改变原来那一行的内容。

| 语言 | 新外层容器 | 原地更新 |
| --- | --- | --- |
| Java | 数组 `clone()` | 下标写入 |
| Python | `copy()`、非负边界单位步长切片、列表加法和 `[*a]` | `append(x)`、`extend(rows)`、`pop()` |
| JavaScript、TypeScript、TSX、ArkTS | `slice()`、`concat(rows)`、`[...a]` | `push(x, y)`、`pop()` |

使用普通内置容器语义。对多个参数的 `concat`，先求值各实参，再读取各数组。展开操作会先读取当前操作数，再计算后续表达式。弹出元素会移除对应的引用边，原始行如果还被其他变量引用则继续存在。`object_writes` 会记录对原容器的追加和移除，同一次操作可能影响多个位置。

遇到自定义协议、不明操作、空数组弹出、非单位步长、负边界或无法解释的求值顺序时保留复核。Go 切片表达式不能按创建独立外层数组处理。

## 间接下标

启用 `helpers` 时，`object_sharing` 和 [`object_writes`](../evaluation/quality/palette_writes.md) 共用下标求值。下面的 `row` 来源于长度减一。写入的目标是 `b[1]`，后面替换 `b[0]` 不会取消共享。

```python
def transfer(src, dst, row):
    dst[row] = src[row]

def draw():
    a = [[1], [2]]
    b = [[3], [4]]
    transfer(a, b, len(a) - 1)
    b[0] = [9]
    emit(a, b)
```

允许非负十进制小整数通过赋值、数值数组、直接函数参数和返回值传递。Python 和 Go 用未被声明遮蔽的 `len`，Java 与 JS 系列用数组的 `length`。参与加减的值以及中间结果须在 0 到 127 内，最终位置还要在数组范围内。无法确定的输入、负下标和越界位置都保留复核。证据只记录计算下标真正需要的整数和相应源码位置，其他纯标量只标记类别。

## 指定局部对象

给一条完整调用指定从零开始的实参序号，或直接选择完整 return 声明。下例中两份外层列表不同，手工复制的一行仍可从两侧访问。

```python
from jstring import Inspector, Request

src = b"def draw():\n    base = [[1], [2]]\n    other = [base[0], [2]]\n    return other\n"
start = src.index(b"return")
item = Request("scene.py", start, start + len(b"return other"),
               "object_sharing", dict(origin="base", selection="return"))
answer = Inspector({"scene.py": src}).decide(item).to_dict()
print(answer["answer"]["facts"]["object_sharing"]["relation"])  # nested
```

现有 ast-grep 记录用于整条直接调用时，在 review 命令增加 `--match --facts object_sharing --contract '{"origin":"base","selection":"argument","argument":0}' --queue object-sharing --format context`。每个契约针对同一局部名和同一位置角色。无角色的位置保留。选择的是传出当时的绑定，变量重绑后可能与其第一次分配的对象不同。

[Rust 与 Go 固定数组](../evaluation/quality/fixed_handoff.md)支持按局部或实参角色比较复制与借用关系。Go 的固定数组模式要求首条语句是固定数组短声明。

[C 和 C++ 整数数组](../evaluation/quality/native_sharing.md)支持局部指针改绑、数组内偏移以及静态存储返回。

支持 Java 显式数组、Go 非空切片字面量、Python 列表、JS / TS / TSX / ArkTS 的普通数组。要求过程体的直线前缀、普通内置赋值和下标语义，观察前无外部别名或隐藏写入。默认只把调用作为观察点。保护的局部和交出的值都须能追溯到显式局部分配。动态下标、切片操作、展开、含未知调用的前缀、分支、无法定位的同名绑定等保留待审。

最多 128 条前缀语句，64 个对象、128 个元素位置、24 层表达式，超过预算报告 exhausted。复用别名状态，对单个已知对象上的已知元素做强更新。先验证每个元素，再算两个根的可达集合。返回同一根 same、内部共享 nested、完全分离 separate。完整报告包含位置、序号和引用边，不含数组内容。标量槽记为 null。队列重放两边的图并校验可达性，只推迟具有完整分离证据的结果。调用方可信性和是否实际修改对象需要另行判断。

[手标题卡与计分](../evaluation/quality/shared_paints.md)
