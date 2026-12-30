# 0.47 同一次下标读取的值、存储和证据

[事前登记](palette_plan.md) · [独立数组题](palette_cases.md) · [投影题](palette_rows.py) · [逐项结果](results/palette/observations.json) · [计时](results/palette/timings.json) · [验证记录](results/palette/verification48.json)

## 从 ast-grep 位置开始

如果需要证明一次局部读取的数值及其来源，取命中表达式的完整 UTF-8 半开字节区间。下例只将绘图函数当作文本。省掉写入和别名证据时仍可用原有 `state`，它的语言范围和假设不同。

```python
from jstring import Inspector, Reason, Request

content = b"def draw():\n a=[2,0,9]\n b=a\n b[0]=a[2]\n a[2]=0\n return a[0]\n"
view = Inspector({"art.py": content})
start = content.rindex(b"a[0]")
where = "art.py", start, start + 4, "sequence_state"
query = Request(*where, {"require": "length-prefix"})
decision = view.decide(query)
assert decision.reason is Reason.SOLVED
answer = decision.answer["facts"]["sequence_state"]
assert answer["value"] == 9 and answer["comparison"] == "differs"
assert answer["initial"] == [2, 0, 9] and answer["final"] == [9, 0, 0]
```

`b` 与 `a` 共享存储，`b[0]` 保存的是当时的整数。后来重写 `a[2]` 不会改变已经复制的 9。`origin` 从返回位置回溯经手写入到字面量，`writes` 记录所选存储上的全部写入。`aliasDeclarations` 给出共享存储的名字声明位置，含所选对象自己的名字。选择另一处下标、改写过的源码快照或不支持的语法时，之前的答案均不可直接代用。

- Java、JS、TS、TSX、ArkTS 和 Python 允许直接共享。C 与 C++ 支持函数内的原生数组及直接指向首元素的指针。按 [Go 赋值规则](https://go.dev/ref/spec#Assignments)，切片绑定后仍共享底层数组，定长数组按值复制。Rust 的整数数组使用 [Copy 语义](https://doc.rust-lang.org/reference/special-types-and-traits.html#copy)。复制创建新存储，记录当时的内容，单个元素的来源仍可回溯到复制前。
- 范围限直线的无参函数或方法，以及最后一条完整的下标返回语句。以解析节点的形状为准。只支持非空、完备的整数列表，元素与下标使用 0 到 32767 的规范十进制文本。允许声明、绑定新名字、常量下标读写和元素间复制。每组最多 64 个元素，最多 64 个操作、32 个名字和合计 512 个元素槽位。选定单元上限 64 KiB 与 2,048 个语法节点。C 和 C++ 要求文件只含该定义。假设程序有效，选定前缀正常结束，无外部改写与预处理影响。完整前提见 `assumptions`。
- SQL 只选单条 `SELECT` 的整数投影部分，含 SELECT 关键字，不含结尾分号。无表、别名或表达式。这里只确认一行的列次序和数值，不推断结果集有几行。没有存储写入或对象身份。
- 不传要求时得到 `unrequested`。`length-prefix` 需要第一项等于剩余元素个数。对数组还可以传 `{"require":"no-loss","marker":0}` 或 `no-gain`、`preserve`，依次要求指定数值的数量不减少、不增加或不变。只比较开始与结束，不排除中途变动。`matches` 和 `differs` 是对明示要求的回答。若 `reason` 不是 `solved`，继续检视，不取默认值。普通 PR 简报隐藏列表、计数、读点值和下标，依赖假设的结论仍需复核。新事实须显式选择。

## 首次观察

先在 [1a30c7c](https://github.com/OuYang-HX/source-flow/commit/1a30c7c1a7b9db08340d11fd743c450bf25b8680) 固定求解器、测量和评分，再打开 [24048e0](https://github.com/OuYang-HX/source-flow/commit/24048e088a461c04dc22c4ca765a8b37081c1cc0) 的试题。ast-grep 共找出 1,551 个位置，指定的 407 个目标全部在内。其他位置包括左右两边的下标，不进入题目分母。两台 Linux 和 Windows 的应答摘要一致。每个目标的单项、顺序批量、逆序批量也一致。

原 `state` 的 [0.46 答案](results/palette/legacy.json.gz)与本次同接口逐项相同。330 个常规读点中的 210 个有精确整数，另 120 个未知。新的 [sequence_state 答案](results/palette/answers.json.gz) 在相同读点准确回答 330 个整数，并答对全部初始列表、最终列表、别名、下标和存储类别。原有 210 个中没有退步。新增 120 个由 C、C++、Go 和 Rust 各贡献 30 个。SQL 的 36 个常规投影全部一致。题目跨语言共用数学结构，不能按 366 个独立项目理解。

41 个保护位置都按新接口的预期拒答，含数组 33 个和 SQL 8 个。旧接口在 33 个数组保护位置给出 21 个整数。这些位置没有独立单值标签，不能计作旧接口错误或新接口的精度提升。

| 明示要求 | 常规题 | 语法基线 TP / FP | 追加查询后 TP / FP / TN / FN | 含保护题的实际保留量 |
|---|---:|---:|---:|---:|
| 第一项给出后续项数 | 366 | 236 / 130 | 236 / 0 / 130 / 0 | 277 / 407 |
| 指定数值个数不减少 | 330 | 42 / 288 | 42 / 0 / 288 / 0 | 75 / 363 |
| 指定数值个数不增加 | 330 | 100 / 230 | 100 / 0 / 230 / 0 | 133 / 363 |

均将违反要求的行作为正例。三个要求有重复题目，不能相加。课堂队列只精化符合明示前提的命中。[累计目录](results/palette/overview.csv)仅记录长度关系与 [CWE-130](https://cwe.mitre.org/data/definitions/130.html) 的联系，以及 C 和 C++ 标记数的净变化与 [CWE-463](https://cwe.mitre.org/data/definitions/463.html)、[CWE-464](https://cwe.mitre.org/data/definitions/464.html) 的联系。SQL 要求调用方明确将首列解释为长度。这里没有确认数据是否来自外部、标记位置是否正确或代码是否存在实际缺陷。共 196/957 个编号有练习，其中 7 个有公开教学计分、110 个有条件事实、79 个仅有语法例对，761 个缺少证据。

## 查询成本

每台设备 24 对轮换，合计 363 个数组读点，含保护题。单位毫秒，每格为每轮合计的中位数 / P95。首次计入 Inspector 构造，重复沿用同一对象，排除定位、进程启动与序列化。两种接口提供的信息量不同，耗时不能外推到全仓。

| 设备 | state 首次 | sequence_state 首次 | state 重复 | sequence_state 重复 |
|---|---:|---:|---:|---:|
| Linux A | 162.844 / 194.606 | 57.231 / 64.887 | 7.284 / 8.293 | 11.358 / 13.177 |
| Linux B | 291.879 / 309.796 | 98.036 / 109.787 | 12.843 / 13.883 | 20.243 / 20.902 |
| Windows | 355.351 / 401.834 | 136.936 / 149.722 | 15.582 / 17.724 | 25.821 / 28.523 |

逐对比值的中位数显示，首次耗时下降 62% 到 66%，重复耗时增加 56% 到 63%。仅比较双方整数都准确的 210 个读点，重复耗时仍增加 45% 到 53%。因此不以新事实替换默认路径。

Linux A 另做 192 对既有 PR 对照，单个 Python 文件含 100 个函数，改动一个，显式选择 `state`。中位耗时从 20.552 变为 20.553 ms，P95 从 25.112 变为 25.697 ms。另一组 `state,constraints` 的首次合计中位从 138.442 变为 137.974 ms，P95 从 157.508 变为 158.593 ms。`reachability` 首次中位从 125.061 变为 124.783 ms。原有路径的变化很小。

在仓库根运行 `python -B -m unittest discover -s tests -p 'test_palette*.py'` 重算。提供可信的 AST_GREP 和 CWE_GRAMMARS 环境变量可核对实际定位。按语法查证据可用 `python -B -m evaluation.quality.catalog 130 Go`。用 `evaluation.quality.palette_study.observations()` 核对旧答案与评分，`timings()` 重建逐轮对照。
