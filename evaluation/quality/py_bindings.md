# Python 普通名称读取与绑定

[PythonBindings](../../jstring/py_bindings.py) 只读取显式提供的 Tree-sitter Python 语法树。它独立于 `initialization`、通用绑定和数据流结果，供原有证据缺失时单独查询。模块本身没有修改任何已有分析入口，也没有合并或覆盖其他事实。

## 查询与返回值

```python
from jstring.py_bindings import PythonBindings

bindings = PythonBindings("Page.py", tree.root_node)
answer = bindings.describe(identifier)
```

每个对象只属于一份未修改的解析快照。传入同树的准确 `identifier` 节点，源码改变后重新创建对象。返回 `status`、`complete`、`reasons`、`scope`、`byteOffset` 和 `evidence`。证据含文件、角色、从 1 开始的行号和 UTF-8 半开字节区间。词法绑定位置可以在读点之后，不代表那里已经执行过。未知结果给出原因并清空证据。不会返回变量内容。

| 状态 | 对抵达读点的结构路径能说什么 |
|---|---|
| `assigned` | 所有保留路径均已有绑定 |
| `missing` | 所有保留路径均缺少绑定 |
| `mixed` | 保留路径的绑定状态不同，仍需核查 |
| `unknown` | 非直接读取、未确认的作用域、控制流或预算等限制了判定 |

前三类的 `complete` 为真，只表示模型内的绑定分类完成。模型不证明每条结构路径实际可达，不推测值、实参或异常概率。尤其不能把 `mixed` 或 `unknown` 当作已赋值来移出复核。若原有证据与该结果冲突，需另行核查。

## 语义依据与保护范围

依据 [Python 名称绑定和解析规则](https://docs.python.org/3/reference/executionmodel.html#naming-and-binding)，先查看整个代码块中的绑定操作，再按语句顺序分析到选中读取。函数形参入场时已有绑定。后置赋值、注解、导入、循环目标、上下文和异常别名、定义名及删除目标均可建立局部身份。普通局部遮蔽外层名称，内层函数的独立局部写入不传播给外层。名称按 [Python 标识符规则](https://docs.python.org/3/reference/lexical_analysis.html#non-ascii-characters-in-names) 做 NFKC 比较，坐标始终指向原始字节。

- 采用[赋值语义](https://docs.python.org/3/reference/simple_stmts.html#assignment-statements)区分右侧读取、普通左值和增量赋值对旧值的读取。单独注解不产生值。[删除](https://docs.python.org/3/reference/simple_stmts.html#the-del-statement)清除已有绑定。属性名、关键字参数名及纯写入标记不能当作读取。
- [循环](https://docs.python.org/3/reference/compound_stmts.html#the-for-statement)按先求迭代源再绑定目标的顺序处理。未知长度保留零次执行路径。进入简单 [with](https://docs.python.org/3/reference/compound_stmts.html#the-with-statement) 正文后别名已绑定。需要判断异常抑制或循环携带写入时保守回退。
- 单个普通 [except](https://docs.python.org/3/reference/compound_stmts.html#except-clause) 的别名在进入处理体时绑定，正常离开时清除。多处理器、异常组、复杂部分写入、`finally` 和其他未建模路径保留未知。
- 对自由变量、相关 `global` 或 `nonlocal`、闭包改写、类命名空间、可能的私有名改写、推导式、动态命名空间、星号导入和不支持的跳转等回退。只适用于有效的普通 Python 源码，不尝试完整编译期诊断，不模拟框架反射改写、任意对象隐式副作用或自定义加载环境。

模块读取默认保留预置全局和内建回退可能，未绑定路径返回未知。只有显式传入 `standard_module=True` 才按首次普通模块初始化、运行工具的 Python 版本和启动时可见的内建名称集判断模块缺失。已知内建、双下划线名称、无显式词法绑定和可能的动态改写仍保留未知。模块响应的 `assumptions` 指出环境假设，不能无条件推广到其他 Python 版本。

每作用域最多 4,096 个语法节点及 128 KiB，语法深度 48，单名称最多 128 个引用位置，每次至多 2,048 个语句步骤和 32 条证据。构造参数 `max_nodes` 可降低节点预算。超限时不返回部分证明。每个对象最多缓存 32 个作用域和 256 个位置，返回结果相互隔离。

## 独立冻结与回放

[手写课堂清单](py_bindings.py)在实现前固定源码、位置、预期状态及模块环境选项。清单 SHA-256 为 `d52aadb0b5cc67d9d81f4117cfdbf09e574f0c7c3cb75abab43bb644b39987c4`。[测试](../../tests/test_py_bindings.py)覆盖改名、遮蔽、前置失败、异常清理、环境开关、预算和快照隔离。只解析源码，不编译、导入或执行样例。

| 手写预期 | 位置 | 结果 |
|---|---:|---:|
| 已绑定 | 85 | 85 一致 |
| 未绑定 | 58 | 58 一致 |
| 两种路径 | 15 | 15 一致 |
| 应回退 | 92 | 92 保留未知 |

Linux x86-64、Python 3.13.5 单次回放，250 次首查共 19.11 毫秒，原快照复查共 5.06 毫秒。首查计入对象构造，不含语法解析、计分和明细序列化。保护项单列，不算成功解出。改名与环境对照共享模板。该结果不代表独立语料上的覆盖率。

```sh
python -B -m unittest tests.test_py_bindings
python -B -m evaluation.quality.py_bindings > py-bindings.json
```
