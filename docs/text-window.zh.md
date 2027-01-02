# 切片后还保留了多少内容

对标题、报表或日志字段要求保留完整内容时，可在已有观察点上提问。一个例子是 `emit(title)` 的实参经过多次切片，最后又拼接了后缀。仅比较最后一次切片前后的长度会漏掉早先丢失的部分。

```python
def draw():
    value = "blue"
    value = value[1:4]
    title = value[:2] + "!"
    emit(title)
```

在 `review --plan` 中写入一条完整调用规则，或按需要同时检查两个要求。

```json
{
  "title": [
    {"match": true, "fact":"text_window", "queue":"text-window",
     "contract":{"expect":"complete", "argument":0}},
    {"match": true, "fact":"text_window", "queue":"text-window",
     "contract":{"expect":"whole-characters", "argument":0}}
  ]
}
```

第一个问题保留样例。所有文字输入合计 5 个码点，实际输出 3 个，共省去 2 个码点。第二个问题检查切点是否位于单个 Unicode 标量内部。这里每次都切在边界上，专用队列可以暂缓这一项。组合字符、字形宽度和显示效果不在模型内。

## 支持的切片

| 语法与操作 | 单位 | 边界处理 |
| --- | --- | --- |
| [Java `substring`](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html#substring(int,int)) | UTF-16 单元 | 逆序、越界未知 |
| [JavaScript、TS、TSX、ArkTS](https://tc39.es/ecma262/multipage/text-processing.html#sec-string.prototype.substring) | UTF-16 单元 | 超长端点收至末尾。逆序时 `substring` 交换端点，`slice` 返回空串 |
| [Python `a[i:j]`](https://docs.python.org/3/library/stdtypes.html#common-sequence-operations) | Unicode 标量 | 超长收至末尾，逆序得空串 |
| [Go `a[i:j]`](https://go.dev/ref/spec#Slice_expressions) | UTF-8 字节 | 逆序、越界未知，允许识别切断字符 |
| [Rust `&a[i..j]`](https://doc.rust-lang.org/std/primitive.str.html#method.get) | UTF-8 字节 | 越界、逆序或无效 UTF-8 切点均保留未知 |
| [C++ `std::string::substr`](https://eel.is/c++draft/string.substr) | 约定窄字符串使用 UTF-8 | 第二项是数量，截到末尾，起点越界未知 |
| C 教学前缀函数 | 约定窄字符串使用 UTF-8 | 加入 `"prefix":"clip"` 表明 `clip(a,n)` 最多保留开头 n 个字节 |
| [SQLite `substr`](https://www.sqlite.org/lang_corefunc.html#substr) | Unicode 标量 | 在文本上使用从 1 开始的正起点和非负数量，选择完整的函数调用 |

例如 SQL 可选中 `SELECT substr('🖌蓝',1,1);` 中的 `substr('🖌蓝',1,1)`。契约为 `{"expect":"complete","dialect":"sqlite"}`。原长度 2，保留长度 1。只解析表达式，不连接数据库。

支持普通未转义字面量、顺序绑定、变量复制、小整数加减乘、长度及部分语言的文本拼接。观察过程无参，使用标准字符串操作。下标要求非负，C 的显式函数约定不推断任何实际库函数。无模型的调用、动态索引、步长及无法确认的绑定都留为未知。

## 输出与证据

`unit`、`originalLength`、`resultLength` 和 `omittedUnits` 分别给出单位、原始长度、保留长度及差额。`splitBoundary` 表明贡献到当前结果的某次切片是否切入标量内部。`present` 表示违反所选要求。`--explain-origins` 可返回切片、复制和文字位置，不会返回文字内容。完整证据含单位宽度及下标，适合本地复算。

[冻结的 110 个标题观测](../evaluation/quality/caption_window.md)只验证完整保留要求。需要对截取后的具体文本继续求值时，另见[文本变换](../evaluation/quality/position.md)。

## 在辅助函数里截取标题

把 `helpers` 加到过程语言的契约中可以展开简单的同步返回。`local` 在同一文件里解析，`snapshot` 在显式提供的文件里查找声明，不导入模块，不搜索本地目录。默认不展开。

```python
# page.py
from caption import crop

def draw():
    title = crop("rose", 4)
    emit(title)
```

```python
# caption.py
def crop(s, n):
    return s[:n]
```

选择 `emit(title)` 并使用 `{"expect":"complete","argument":0,"helpers":"snapshot"}`。原版本中原长和保留长度都是 4。若只把 `caption.py` 的返回改成 `s[:n - 1]`，PR 的 `--after-changes` 可以复用 `page.py` 的命中，但会重新解析辅助函数。保留长度变成 3，队列保留这条记录。`calls` 给出调用、目标函数和返回位置，`cuts` 记录实际影响所选结果的切片。上下文最多展示六次调用及六处切片。

同一函数被多次调用时各有自己的形参和局部变量。文本与整数参数可以混合传递，嵌套返回仍沿用原语言的计数单位。支持 Java 静态方法、Python 同目录显式导入、JS 与 TypeScript 系列命名导入、Go 同包、Rust 显式模块以及 C、C++ 同目录直接声明与简单引号头文件。C 的字节前缀函数仍需 `prefix`。只展开直接调用、普通赋值和单个返回表达式，每条路径至多六层、一次查询至多 24 个调用和 128 个节点。动态派发、递归、歧义、缺少定义、无法确认的副作用都留给复核。

这里的原长按构成返回值的文字片段累计。丢弃入参后返回一个新常量，不能据此证明新常量与输入等价。把两个互补切片重新拼成原文时也不会尝试抵消它们各自的裁剪。判断同一参数的内容是否原样保留还需另做值比较。
