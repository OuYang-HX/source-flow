# 这次读取在 PR 里变了吗

拿到两边的 ast-grep 记录后，可以按位置对齐两个函数的布尔参数，逐项比较**同一次读取**。先确认两边第一个参数确实表达同一件事，其余参数依此类推。即使两个版本分别都能证明文本是固定的，固定的内容也可能已经改变。

## 跨文件调用在相同输入下有没有变化

当两版都有可变实参，单独看 `variableMasks` 无法区分等价重写和结果变化。用 `argument_language` 的 `joins: "paths"` 与 `inputs: "open"`，从带接收者的观察点反查调用方，再选 `text-change`。已有的单版 `argument-language` 队列仍回答输入能否改变结果。

```sh
uv run --no-sync python -m examples.paired_caption
```

[演示](../examples/paired_caption.py)使用同一个 [Java 绘图规则](../examples/open_caption.yml)对两个版本各自取匹配，再用[配对计划](../examples/paired_caption.json)比较。调用方根据 `day` 选择不同的前缀，后面都拼接同一个 `title`。

| 修改 | 相同 | 内容改变 | 不再到达 | 保留检视 |
| --- | ---: | ---: | ---: | --- |
| 将相同后缀提到条件表达式外 | 2 | 0 | 0 | 否 |
| 对调两条分支的前缀 | 0 | 2 | 0 | 是 |
| 仅在开关为真时才调用 | 1 | 0 | 1 | 是 |

使用已有 PR 匹配文件时，可运行以下命令。提供的源码要覆盖需要对齐的调用路径。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson \
  --plan examples/paired_caption.json --format context-pages \
  -- Board.java Labels.java Palette.java
```

直接调用 `review` 时传 `align_text_origins=True`，CLI 对应 `--align-text-origins`，并显式指定相同契约与 `--queue text-change`。要求两版独立匹配、同一观察目标、`receiver: "qualified"` 和联动路径。按文件、过程名称、形参数量对齐唯一调用链，再按形参位置对齐输入。使用者需确认保留位置的形参含义一致。多实参一并选择时，各位置分别比较，跨位置的拼接不能抵消差异。

完整结果的 `textDelta` 将同一条路径的输入分类。只有两边都到达才比较内容。`same`、`changed`、`arrived`、`departed`、`excluded` 分别表示相同、有不同结果、仅新版到达、仅旧版到达、两边都不到达的输入类别数。它们是有限抽象中的类别，不能解读为输入个数、命中率或实际调用次数。新增和移除的具名调用链分别计入 `addedPaths` 与 `removedPaths`。上下文只显示计数和首个差异的调用行。

不同版本的局部字符编号互相独立。配对期间临时对齐字符，按两版联合的条件状态划分输入。每类中的重复读取共用一个符号，固定字面量按内容比较。只有当所有配对输入都能证明相等并通过证据回放，才会从这一问题的队列移出。找不到唯一调用链、无法对齐输入、不能证明相等也找不到具体差异、超过 256 个联合状态或 4096 组输入时，继续复核。完整报告保留匿名对齐表供回放，精简上下文省略该表。

## 从匹配记录开始

假设 `before.ndjson` 和 `after.ndjson` 已经分别从两个 Git 快照取得，规则用 `$X` 选中完整的局部读取或直接实参。沿用[准备记录的方式](pr-guide.zh.md)，在仓库根目录指定源码文件和两个版本。

```sh
source-flow review --base HEAD~1 --head HEAD \
  --before before.ndjson --after after.ndjson --capture X \
  --facts argument_sources \
  --contract '{"boundary":"function","choices":"composed-text"}' \
  --align-text-parameters --format context-pages -- draw.py
```

参数 `--align-text-parameters` 表示调用方确认按形参位置比较。它要求两边都提供记录。只做单版本分析时，用相同的契约调用 `decide --ast-grep --capture X`，不传对齐参数。对输入含非布尔参数、位置含义不同或存在不明副作用的问题，保留原始记录另行检查。

## 读一份结果

以下是一个最小的内存示例。为了展示输入结构，示例直接生成 `tone` 的字节区间。实际检视直接传入 ast-grep 的记录即可。

```python
from jstring.review import review

before = b"""def draw(day, skip):
    if skip: return ''
    tone = 'sea'
    return tone
"""
after = before.replace(b"'sea'", b"'sky' if day else 'sea'")

def rows(source):
    start = source.rindex(b"tone")
    point = dict(text="tone", range=dict(byteOffset=dict(start=start, end=start+4)))
    return [dict(point, file="draw.py", ruleId="label", metaVariables=dict(single={"X": point}))]

report = review({"draw.py": before}, {"draw.py": after}, rows(after),
                before_records=rows(before), captures="X", facts="argument_sources",
                contract={"boundary": "function", "choices": "composed-text"},
                align_text_parameters=True)
print(report["items"][0]["textDelta"])
```

| 行号 | day | skip | 读取前后的关系 |
|---:|---|---|---|
| 0 | 假 | 假 | 相同，`same` |
| 1 | 真 | 假 | 已改变，`changed` |
| 2 | 假 | 真 | 两版都提前退出，`excluded` |
| 3 | 真 | 真 | 两版都提前退出，`excluded` |

如果有一版改变了早退条件，`added` 表示只有新版到达，`removed` 表示只有旧版到达。第一个参数占最低位，行号从 0 开始。`comparison` 等于 `changed` 表示有至少一行属于 `changed`、`added` 或 `removed`。`equal` 覆盖逐行相同，也包括两版都不到达。如果关心文本是否真实出现，还要核对 `same` 是否非空。

`textDelta` 只回答被选读取在给定输入域下的变化。`status`、`needsReview` 和待审总数仍由原来的 PR 规则决定。未配对、参数个数不同、任一侧未决、有源码错误、超过预算时，比较结果为 `unknown`，不输出部分行号。`context-pages` 只附上分类和各组计数。完整报告会列出行号，不输出文本内容、其哈希或内部编号。

## 哪些表达式可以组成这次读取

- Java、Python、JavaScript、TypeScript、TSX、ArkTS 可以使用字面量、局部复制、拼接、布尔条件、分支和提前返回。只跟进签名与绑定明确、只有单个表达式返回的同文件直接调用。使用本次调用的实参逐一绑定，嵌套调用共享同一个工作上限。带有未解析实参的调用即使忽略该形参也会拒答。
- Python 的普通局部字典和四种 JavaScript 系语法的简单对象可以通过别名读写已初始化的自有文本字段。字段名必须静态确定，不处理计算键、访问器、原型、逃逸或任意对象转换。支持条件别名，写入只替换当前所指对象对应的输入行。此前读取保存的文本不随字段变化。
- Java 另支持单个普通顶层类内、没有自定义行为的静态嵌套持有类。文件不能带包或导入。只接受无参直接分配、可写 `String` 字段以及可确认身份的局部引用。初始化前的 `null` 无法作为文本参与运算。任何到达的行缺少文本值都拒答。
- Go 支持普通顶层函数的布尔参数、局部字符串和同文件简单 `bool` 或 `string` 辅助函数。限制为最后的返回或终端调用中的读取，不展开结构体、指针或跨文件调用。
- 选中独立调用中的第几个实参时，此前实参必须可以用模型解释，后续实参不决定当前读取。依赖假设包括有效源码、直接调用正常解析、原始布尔与文本操作、无动态改写或间接效果。不分析外围调用之后发生的行为。

每个问题至多 8 个布尔参数、256 行，最多 32,768 个工作单位和 96 条位置证据。拼接结果单项不超过 1,024 个字符，累计展开不超过 65,536 个字符。PR 对齐额外限制为 4,096 次成功读取、4,096 个不同文本、合计 1,048,576 字符及 65,536 个分组。单侧求解与配对预算分开。选项关闭时不创建私有对齐表。
