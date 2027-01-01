# 0.83 · 位置实参的来源与数量

[调序题与标注](role_cases.md) · [数量题](count_cases.py) · [评分协议](role_study.py) · [采集摘要](results/role/checks.json) · [增量证据](results/role/layer.json)

## 选择一个普通调用

`argument_origins` 现可在 C++、JavaScript、TypeScript、TSX、ArkTS 和 Python 查询简单局部复制。已支持的 Java、Go、Rust 和 C 保留各自语法边界。复用已有定义到读取的反向追踪，单个实参记录读取、写入和最终形参声明或固定位置。两个相同字面量的源码位置可以不同。函数名、变量名或实参数量不会自动决定期望顺序。

选择调用表达式的 UTF-8 半开字节区间。未提供契约时只问实际来源。提供 `target` 和 `pairs` 时，`target` 是目标定义中**函数名**的位置。每个 `pair` 的 `parameter` 是目标形参名，`source` 是预期的调用者入口形参名或合规字面量的位置。每个位置都用 `start`、`end`，完整覆盖所有目标参数。下面把绘图的第一、二个位置分别约定为 `a` 和 `b`。

```python
from jstring import Inspector, Request

body = b"def dot(u,v):\n    pass\ndef paint(a,b):\n    dot(b,a)\n"
def site(token, width=1):
    start = body.index(token)
    return {"start": start, "end": start + width}

required = {"target": site(b"dot", 3), "pairs": [
    {"parameter": site(b"u,"), "source": site(b"a,")},
    {"parameter": site(b"v)"), "source": site(b"b)")},
]}
start = body.index(b"dot(b,a)")
decision = Inspector({"sheet.py": body}).decide(
    Request("sheet.py", start, start + len(b"dot(b,a)"), "argument_origins", required))
print(decision.to_dict()["answer"]["facts"]["argument_origins"]["verdict"])  # permuted
```

新路径要求同文件、顶层、普通直接调用。调用者由简单初始化和一条末尾调用组成。C++ 使用按值 int，类型化脚本使用 number，Python 允许无标注或简单 int。单个文件最多 4096 个语法节点和 256 KiB，最多 16 个实参、32 个初始化。出现歧义、改写或超出范围时请求保留未知。

`arity` 对 C 和 C++ 单独查询声明的形参数与调用处的实参数。先按名称解析，再比较数量，避免用预期数量反过来锁定声明。要求同文件前置的唯一顶层标量定义。C 用 `(void)` 表示无参，不对 `()` 推断无参。预处理、间接调用、重载、默认参数、可变参数不在这一路径内。只给源码关系，不推断编译或运行结果。

## 配对观察

冻结输入、手工预期和声明区间后复用 ast-grep 0.51.4 的调用选择器。162 个调用节点中，160 个标注位置均被选中，2 个非标注位置不计准确率。计分要求数量与声明证据一致，或每个实参来源、形参和给定角色都对齐。明确未决的保护题继续送审。下表三个问题单独计算，后两行共用 120 个位置。

| 题目 | 普通精确 | 只做定位时 FP | 加事实后 TP / FP / FN / TN | 保留保护题 |
|---|---:|---:|---:|---:|
| C 和 C++ 数量不符 | 32 / 32 | 16 | 16 / 0 / 0 / 16 | 8 / 8 |
| 六种语法中同一来源集合调序 | 96 / 96 | 60 | 36 / 0 / 0 / 60 | 24 / 24 |
| 六种语法中超额重复或替换 | 96 / 96 | 72 | 24 / 0 / 0 / 72 | 24 / 24 |

每一半结果相同，校准和留出采用不同配方。初次采集在 TSX 声明查询抛出未捕获异常，未生成成绩。补齐脚本语法类型映射后，用相同输入与原评分重新采集。Linux 逐题新建 Inspector，160 次判定三轮总耗时为 126.7、66.4、65.7 ms，不含定位、评分或压缩。

计入 [CWE-685](https://cwe.mitre.org/data/definitions/685.html) 的两格数量练习和 [CWE-683](https://cwe.mitre.org/data/definitions/683.html) 的六格调序练习。重复或替换与 [CWE-688](https://cwe.mitre.org/data/definitions/688.html) 的变量问题相关，但本组没有该条目点名的 C 或 Perl，沿用原协议只作类比。样例不能证明任意程序的调用意图，也不代表缺陷检出率。

使用 `python -m evaluation.quality.role_study` 回放原始证据，`--capture 新目录` 另行采集。
