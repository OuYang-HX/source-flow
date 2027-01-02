# 这个实参还有可能为空吗

先用已有规则定位完整调用，例如 `emit($BRUSH)`。当项目约定 `pick()` 每次独立返回一支画笔或空值时，可以给这条规则单独配置 `review --plan`。

```json
{
  "paint-line": [
    {
      "match": true, "fact": "optional_value", "queue": "optional-value",
      "contract": {"provider": "pick", "argument": 0}
    }
  ]
}
```

`argument` 从 0 开始。下例的 `old` 和 `brush` 起初指向同一次返回。第二次赋值仅改变 `brush`。检查 `old` 能排除第一次取空，第二次仍然可能取空。

```python
def draw():
    brush = pick()
    old = brush
    brush = pick()
    if old is None:
        return
    emit(brush)
```

按源码中的供应调用从低位到高位编号。位为 1 表示该次取到了画笔，未经过的调用允许任一位值。上例 `reachedRows` 为 `[1, 3]`，`missingRows` 为 `[1]`，`selectedOrigins` 为 `[1, 1]`，两行都读取第 2 次结果。显式空值用来源 `-1` 表示。行数是输入组合数，不能用来推算真实概率。

| 结论 | 解释 | 专用队列 |
| --- | --- | --- |
| `present` | 至少一个可达组合让实参为空 | 保留并提供首个见证 |
| `absent` | 至少一个组合可达，所有可达组合均有值 | 复算通过后可暂缓 |
| `unknown` | 无可达组合、表达式未建模、绑定不明或超限 | 保留 |

配对 PR 要求两侧问题和假设一致，且都能复算 `absent`。默认检视仍保留这些依赖契约的结论。精简上下文只含来源行、下标、数量及首个见证等信息。完整结果另存匿名槽位和语句位置，便于回放。

## 语言和边界

| 语法 | 典型写法 |
| --- | --- |
| Java | 同类静态方法，`Object a = pick();`，`a != null` |
| JavaScript、TypeScript、TSX、ArkTS | `let` 或 `const`，`a !== null`。契约的空值为 `null`，不包含 `undefined` |
| Python | `a = pick()`，`a is not None`，不假设自定义相等运算符的行为 |
| C、C++ | 普通 `int *` 局部指针，与 `0` 或 C++ 的 `nullptr` 比较 |
| Go | `a := pick()`，`a != nil`，按指针值建模 |
| Rust | 可复制的 `Option<i32>`，`a.is_some()` 或 `a.is_none()` |

选取无参过程中的独立调用。支持赋值、分支、逻辑组合、提前返回和显式空值。最多 8 个独立来源、32 个外层局部槽位和 12 层分支。动态调用、无模型的转换、循环、非局部写入和有歧义的绑定留给复核。分析仅解析提供的源码。

## 追到辅助函数

在契约里加 `"helpers": "local"` 可解析同一文件的普通函数。加 `"helpers": "snapshot"` 可沿显式导入、类限定名、同包声明或可见的函数原型，追到提供的其他源码文件。没有这个选项时，不认识的调用会保留给复核。每次调用建立独立的形参和局部变量绑定。辅助函数返回原有变量时保留来源编号，在函数内重新调用 `pick()` 时分配新编号。

```python
def prefer(a, b):
    if a is None:
        return b
    return a

def draw():
    first = pick()
    spare = pick()
    result = prefer(first, spare)
    if spare is None:
        return
    emit(result)
```

这里两种可达组合都有画笔。把 `prefer` 改为直接返回 `a`，第一次调用为空且第二次有值的组合就会到达 `emit`。即使 `prefer` 在另一个文件里，`--after-changes` 复用的观察点也会重新求解。[改动辅助函数的测试](../tests/test_optional_helpers.py)核对前后两版来源、队列和精简上下文。

最多展开 6 层、24 次直接调用。仅接收普通按值参数和显式返回。递归、签名不符、导入不明和已到达但未返回值的调用都保持未知。`calls` 记录调用位置和声明位置。精简上下文最多列出 8 次，其余显示省略数。

[第二组 100 个观测](../evaluation/quality/brush_projection.md)单独验证同文件的一到两层传递。80 个有标签的观测都符合预期，20 个未知全部保留。加上 383 个未标注候选后，队列从 483 条降至 443 条。这些样例不重复计算 CWE 语言覆盖。

## 从形参倒查多处调用

当观察点在一个被调用的过程内，给契约加 `"callers": "local"` 或 `"callers": "snapshot"`，分别在当前文件和提供的文件集内倒查直接调用。`helpers` 与 `callers` 可同时指定，二者需要采用相同范围。调用检索只沿给定快照内可以明确解析的路径展开。

```python
def paint(p, q):
    if q is None:
        return
    emit(p)

def draw():
    a = pick()
    b = pick()
    paint(b, b)
    paint(a, b)
```

使用 `{"provider":"pick","argument":0,"callers":"local"}` 观察 `emit(p)`。两次 `paint` 各有四种输入，两次都只在 `b` 有值时到达。第一次两个实参同源，所以 `p` 必有值。第二次的 `p` 来自 `a`，因此在 `a` 为空、`b` 有值时必须复核。

每条路径有独立的 `callerPaths` 记录，包含输入数量、组合偏移量、来源偏移量和实际调用位置。例子中第二条路径的偏移量为 4，局部组合为 2，对应 `missingRows` 里的全局编号 6。加 `--explain-origins` 可以回看[该组实参与形参的位置](origin-paths.zh.md)。

如果入口本身有未绑定形参，显式加 `"inputs": "optional"` 才会把它们当成互相独立的可空输入。形参按声明顺序先占用低位，再分配供应调用的位。只关心当前函数的形参时，不设置 `callers` 即可。未开启形参域又遇到未绑定形参、要求倒查但找不到入口、重名、递归或间接传递时，结论保持未知。

上限为 8 条路径、每条 6 层直接调用、8 个独立可空输入。对前面重复调用同一过程的情形，只允许简单的按值局部读取，假定先前调用正常返回且不改变调用方绑定。只选择提供的源码范围，未包含的外部调用方不在结论内。[100 个补充观测](../evaluation/quality/brush_callers.md)中 40 个可空和 20 个未知全部保留，40 个每次到达均有值的调用可暂缓。

## 证据范围

[冻结的画笔练习](../evaluation/quality/optional_paints_plan.md)在上述十种语法各设校准与留出组。每组 40 个可空、40 个必有值、20 个未知，两个分组共 200 个指定位置。Linux 和 Windows 结果一致，160 个有标签的观测全部符合预期，40 个未知全部保留。专用队列从 200 个指定位置减至 120 个。连同 402 个无标签的其他命中，实际总数从 602 降到 522。

该练习只检验 CWE-690 相关的可空返回值前提。调用可能接收空值并不证明它会解引用，也不代表实际项目的漏洞或误报率。
