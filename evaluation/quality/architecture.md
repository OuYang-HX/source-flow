# 显式架构约定与静态调用位置

## 预登记协议

只使用手写的界面排版和数表教学模块。源码、规范、标签和位置标记见[固定输入与评分程序](architecture.py)。业务职责和操作语义完全由调用者提供，文件名、函数名和路径均不用于猜测。例子中的数表操作和显示适配函数都只做普通整数运算。实验只解析提供的源码，不编译、不执行这些模块，也不接入真实资源。

### 范围与依据

以下主题取自 MITRE CWE 5.1 的设计或可维护性说明。只核对显式约定与给定快照内的声明和直接调用。编号用于说明问题来源，不进入引擎、结果或计分。除 [1100](https://cwe.mitre.org/data/definitions/1100.html) 外，所查七项均明确禁止映射到真实漏洞。全部检查均不提供安全结论。

| 依据 | 本实验可独立验证的约定 | `observed` 含义 |
| --- | --- | --- |
| [1044](https://cwe.mitre.org/data/definitions/1044.html) | `layer-count` 为每个文件显式指定横向层，给出闭区间 | 实际出现的不同横向层数，忽略声明为 `utility` 的文件 |
| [1068](https://cwe.mitre.org/data/definitions/1068.html) | `dependencies` 设计文档列出某文件允许直接调用的其他文件 | 许可清单外被直接调用的不同文件数 |
| [1083](https://cwe.mitre.org/data/definitions/1083.html) | `manager` 只有指定管理模块可以直接调用列出的数表底层操作 | 其他模块对这些确切定义的直接调用站点数 |
| [1084](https://cwe.mitre.org/data/definitions/1084.html) | `resource-sites` 指定单个调用者、同一数据管理模块的一组操作及上限 | 此调用者对这些操作的不同静态调用站点数 |
| [1092](https://cwe.mitre.org/data/definitions/1092.html) | `single-layer` 指定某个定义最多由一个横向层直接使用 | 对同一声明发起直接调用的不同横向层数 |
| [1100](https://cwe.mitre.org/data/definitions/1100.html) | `adapter-placement` 显式划分适配和普通定义，指定独立适配模块 | 适配定义放在普通模块或普通定义放在适配模块的数量 |

[1057](https://cwe.mitre.org/data/definitions/1057.html) 还要求设计中的专用中央管理器确实被使用。与 1083 重叠的调用位置只检查一次。[1105](https://cwe.mitre.org/data/definitions/1105.html) 关注机器相关功能及封装程度，模拟函数的位置不足以验证它。1044 和 1084 的阈值必须由本次文档提供。层数只核对所给文件分层清单的基数，无法独立证实清单是否反映实际职责。适配检查只验证显式标注的定义归属。

### 判定与证据

单次只接收一份带版本和完整快照摘要的约定。快照须为单一语言的显式文件集合，支持 Python 顶层函数或 Java 单类模块静态方法。函数用文件及完整声明的半开 UTF-8 字节范围引用。只考察已唯一解析的直接调用，含同文件直接调用。许可清单专门限制跨文件边。同名异定义、同一文件内其他函数、调用别名、同一目标的多个站点和同一站点的循环执行须分别处理。没有运行时次数、调用可达性、隐式调用或传递依赖结论。

- `deviation` 表示存在确定的违反约定的证据。若同一范围还含未解析调用，保留已见证的偏差，标记 `complete=false`，数量只给下界。
- `conforms` 表示该约定在限定的静态范围内得到完整核对。调用范围外的不确定性不应影响单函数计数。
- `unknown` 表示条件不足。缺失或冲突的约定、陈旧摘要、不支持的模块、无法定位的声明或预算耗尽不得输出部分判断。范围内仍有未解析调用且无偏差见证时，保留站点和未知原因，数量为空。

### 固定分母和复现

每种约定五个不同的快照，分别为两个确定偏差、两个符合和一个未知。另有八个独立边界快照，覆盖缺失约定、陈旧摘要、未知版本、混合语言、实例方法、引用名称而非整项声明、确定偏差与未解析调用并存，以及无关作用域内的动态调用。合计 38 项，预期 13 个偏差、13 个符合和 12 个未知。脚本拒绝重复源码快照。

实现前固定 JSON 行的 SHA-256、评分脚本和以上协议的摘要。输入包括源码、文档、人工标签、数量与调用位置。评分逐项比对状态、完整性、未知原因是否存在、数量、文件范围、定义位置、调用者与目标位置、站点和角色。每项复查两次。任何不匹配、例外或不稳定输出均保留在分母并使评测失败。计时在创建 Inspector 后开始，首次包含架构索引初始化，重复查询复用同一快照。七轮独立进程取每轮 38 项总耗时的中位数，另计首次紧凑 JSON 总字节数。

```sh
python -B -m evaluation.quality.architecture --freeze
python -B -m evaluation.quality.architecture
python -B -m unittest -q tests.test_architecture
```

## 冻结摘要与结果

协议摘要从文件开头算至上面代码块的末行换行，不包含其后的空行。评分脚本、输入和协议前缀均在实现后与冻结原件逐项比对。

| 冻结对象 | SHA-256 |
| --- | --- |
| 输入、标签和位置 | `341ffe803d49e33290a0aa8b9c8752f1a33154145caf3bfee1fabe81b826df0d` |
| 评分程序 | `81114d3bde7bac7769c72f8187d74f8ad458e81a98a9b897e079e809c5ace4ef` |
| 协议前缀 | `094436e5ad0010d7c5f22561462a5df21a00ba7f16156e0626f888054ecbddfe` |

七轮结果一致。23 个 Python 快照、14 个 Java 快照和 1 个混合语言拒绝例均匹配预期。13 个偏差中有 1 个同时包含未解析调用，保留了确定偏差及数量下界。另有 13 个符合和 12 个未知。Python 3.13.18 下每轮 38 项首次查询总计中位数 8.793 ms，重复查询 0.380 ms，首次结果共 20987 字节。15 个补充单测另列，不增加冻结分母。

## 独立 Python 接口

以下示例声明 `panel.py` 的设计不允许跨文件直接调用。只检查传入的两个普通教学模块。

```python
from jstring import Inspector
from jstring.architecture import Architecture

sources = {
    "shape.py": "def margin(x): return x+2\n",
    "panel.py": "from shape import margin\ndef width(n): return margin(n)\n",
}
scope = Architecture(Inspector(sources))
document = {
    "version": 1,
    "snapshot": scope.snapshot,
    "kind": "dependencies",
    "source": "panel.py",
    "allowed": [],
}
answer = scope.describe(document)
assert answer["status"] == "deviation"
assert answer["sites"][0]["target"]["file"] == "shape.py"
```

同一 `scope` 可以核对多份设计文档。首次记录设计时保存审核过的 `snapshot`，复查时传入原值。源码改动后，即使所有偏移保持原样，旧文档也会得到未知。快照标识按文件键排序，逐文件把文件键、语言、原始源码的 UTF-8 字节依次送入 SHA-256，每段前置八字节大端长度。无法建立支持的快照时 `snapshot` 为 `None`。

除 `version`、`snapshot`、`kind` 三项外，每种文档必须显式给出下表中的全部字段。模块标识为输入中的完整文件键。函数引用写成 `[file, start, end]` 或等价元组，覆盖整个函数声明，含 Java 方法修饰符，不含声明后的换行。所有清单要求元素互异。

| `kind` | 其他字段 |
| --- | --- |
| `layer-count` | `layers` 完整文件映射，横向层为非负整数，工具模块用 `"utility"`。另给 `minimum` 和 `maximum`。编号不要求连续。 |
| `dependencies` | `source` 为调用文件，`allowed` 是允许直接调用的其他文件清单，可以为空。 |
| `manager` | `manager` 为允许直接使用底层操作的模块，`operations` 为位于该模块以外的非空操作定义清单。 |
| `resource-sites` | `caller` 为单个函数引用，`resource` 为指定的数据管理模块，`operations` 为该模块内代表同一资源的非空操作定义清单，`maximum` 为站点上限。 |
| `single-layer` | `target` 为单个定义，`layers` 为完整文件映射。工具模块作为调用者时不计入横向层。 |
| `adapter-placement` | `modules` 为非空适配模块清单，`adapters` 和 `ordinary` 为两份非空定义清单，须互斥且覆盖全部函数。 |

结果中的 `modules` 记录完整文件范围，`definitions` 记录契约引用的定义及角色，`sites` 记录相关调用位置、调用者和目标声明。行号从一开始，偏移从零开始，结束偏移不包含在范围内。未解析调用的目标为 `None`。适配声明的 `outside` 标明职责归属不符。证据仅返回文件键、位置和角色。

分析要求同一显式快照中的普通顶层函数或单类静态方法，拒绝嵌套类型、嵌套函数、通配导入等不支持的结构。调用类检查复用已有的 `Callers.index` 声明解析结果，按文件、声明和站点精确关联。静态图上两个互斥分支中的两个站点分别计数。一个站点在循环中重复执行仍只计一次。层数与定义归属检查无需解析调用。

默认上限为 32 个文件、合计 1 MiB 原始源码、32768 个语法节点、64 个定义和 64 个调用站点。构造时可用 `max_files`、`max_nodes`、`max_calls` 调低相应上限。构建目录需要遍历原始输入和语法树。调用索引只按需获取一次，复核开销与约定长度、文件及站点数量相关，另有证据排序成本。
