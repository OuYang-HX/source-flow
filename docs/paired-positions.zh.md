# 选区改过、调用方又不完整时怎样复核

## 先配对，再说明差异

把两边的匹配记录分别交给 `review`。例如 `SELECT 2+3;` 与 `SELECT 4+1;`，用 `$X` 分别选中两个加法表达式。选中的内容变了，外围的 `SELECT ` 和 `;` 一样。下面的命令为原本没有配上的记录补做一次检查。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts sql_logic --pair-by-context --explain-differences \
  --format context-pages -- picture.sql
```

每对补配都保留 `changed` 状态和 `edited-selection` 理由。`contextPairing.paired` 是补配数，`limited` 表示部分候选因为总预算没有查完。删掉 `--pair-by-context` 可恢复原先的分开处理。`--explain-differences` 独立可选，提示含义见[差异定位](caller-components.zh.md)。

- 优先保留原来的行映射和唯一作用域配对。只处理剩余记录，匹配键包括文件、规则、捕获名、选区与整条匹配在文件两端的偏移。已配对记录也参与唯一性核对。
- 选区两边都须落在完整语法节点上。两边所属名称、语法、最近可辨认的父节点类型、子节点序号和字段须相同。跳过同范围的包装节点。文件中选区之外的每个字节都须相同。空白、注释或别处有变化也可能使补配失效。
- 整次补配最多比较 256 个文件的 8 MiB 双侧字节，最多 2,048 次语法查询。每侧最多向上找 24 层，父节点最多 256 个直接子节点。重复、缺失、解析失败或位置不明时保留原结果。一次合并可以把两条待审记录变成一条，仍需核对两个版本。

## 只看保留声明名的直接调用

[快照回查](caller-components.zh.md)遇到同语言组中解析不了的调用，默认保留未决。例如下面的静态文本只提供了绘图逻辑，没有提供 `stamp` 的定义。命中位置是传给它的整个 `mix(t)`。

```python
def mix(x): return x + 1
def draw(t): return stamp(mix(t))
def start(): return draw(42)
```

如果调用关系可以限定为按声明名书写的直接调用，且没有别名、间接修改或动态分派，可明确设置 `resolution`。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts argument_sources --format context-pages \
  --contract '{"boundary":"snapshot","selection":"argument","returns":"expressions","resolution":"direct-names"}' \
  -- drawing.py
```

在这个例子里，`stamp` 和 `draw` 不同名。回查 `draw` 的形参仍能追到 `42`，`unresolvedSites` 仍报告未解析调用数。沿途同名候选无法绑定、名称缺失或带转义、索引耗尽都会阻断相关查询。未定义函数的**返回值**若参与所选表达式，仍然需要查清它。

C++ 额外限制引用写回。只在函数直接语句列表中的单一实参读点、没有跳转重新进入且读点就在调用之前时，允许外层接收者的绑定尚未确定。其他调用仍核对按值传递。这个选项要求能确认其假设，结果附带条件。不会把开放形参当成外部可控，也不会因为只看到字面量而断定安全。

## 从输入行沿证据回到具体调用

对封闭的 Java 静态方法或 Python 顶层函数，可以向 `Architecture` 提交 `component-routes`。给出入口和指定终端的完整声明位置。输出保留 `component-paths` 的每目标输入行，并给每个可到达目标附一条具体调用路径。

```python
from jstring import Inspector
from jstring.architecture import Architecture

entry = "def paint(a):\n    shade(a)\n    shade(not a)"
helper = "def shade(b):\n    if b: dot()"
target = "def dot(): return"
source = "\n\n".join((entry, helper, target)) + "\n"
scope = Architecture(Inspector({"board.py": source}))

def ref(part):
    start = source.encode().index(part.encode())
    return ["board.py", start, start + len(part.encode())]

result = scope.describe(dict(version=1, kind="component-routes", snapshot=scope.snapshot,
                             caller=ref(entry), targets=[ref(target)]))
if result["complete"]:
    first = result["members"][0]["witness"]
    if first:
        print(first["inputRows"])
        print([result["routeSites"][i]["line"] for i in first["sites"]])
```

第一个布尔参数占最低位。示例中最小入口行 0 表示 `a` 为假，只有第二次调用 `shade` 才进入 `dot`。输入行序列是 `[0, 1, 0]`，最后一个 0 表示无参数。每条路径按最小入口行、再按求值顺序取第一次到达。`members` 里不可到达的目标其 `witness` 为 `null`。`routeSites` 只列实际用到的调用位置。

限定普通布尔参数、已知静态调用、空返回和可解释的分支。把给定终端视为无副作用、正常返回。循环或同一调用状态递归未能展开时返回不完整。总路径证据上限 256 步，复用原分析的 32,768 工作量预算。指定组件的身份、是否需要某个运行时及平台差异等前提由使用者提供。
