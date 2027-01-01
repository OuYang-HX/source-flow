# 0.84 · 从调用点反查执行上下文

[入口与共享目标题](context_cases.md) · [嵌套题](reentry_cases.md) · [计分实现](context_study.py) · [证据与时间](results/context/checks.json)

## 如何使用

选择一个完整直接调用。`entry` 是当前文件中唯一的普通顶层函数或 Java 顶层类的静态方法名。跨文件时可传 `entryFile`，另一个入口可指定 `otherFile`，都只查显式快照。输出的 `evidence` 按入口到调用点的顺序列出文件、行和字节范围。

```python
from jstring import Inspector, Request

code = b"def ink(v): pass\ndef line(v): ink(v)\ndef tick(v): line(v)\n"
pos = code.rindex(b"ink(v)")
query = Request("paper.py", pos, pos + 6, "call_contexts", {"model": "entry", "entry": "tick"})
answer = Inspector({"paper.py": code}).decide(query).to_dict()
print(answer["answer"]["facts"]["call_contexts"]["comparison"])  # present
```

也可在 `review` 中用 `--match --facts call_contexts --contract '{"model":"entry","entry":"tick"}'`。结果取决于入口、绑定和实际提供的文件。覆盖调用者的文件应纳入快照。提交里的调用位置可以只给 PR 涉及的候选点。

| model | 问题 | 要求 |
|---|---|---|
| `entry` | 从指定入口能否走到这个位置 | 最后一条边必须是所选调用 |
| `shared-target` | 上述条件是否成立，且另一个入口也能调用同一个声明 | 再给 `other`。另一条路径可以结束在不同调用点 |
| `reentry` | 从入口到所选调用前，被调声明是否已出现在该路径上 | 按访问声明和是否已遇到该目标共同记忆访问状态 |

按名称查询相关调用点，再按解析出的声明身份核对。使用反向广度优先搜索，不展开无关函数的所有路径。每次查询最多展开 64 个不同声明、128 条入边和 8 层调用。还受原有的快照解析、名称检索与工作量限制。只在当前快照中缓存少量入口文件的声明目录。入口不唯一、无法绑定相关调用或预算耗尽时返回未知，证据不保留半条路径。

声明图不证明实际分支可行性、阻塞、并发、线程调度或运行时重入。没有处理反射、间接调用和快照之外的入口。`absent` 只回答给定模型下的图关系。对依靠这些机制的项目请继续语义检视。

## 教学对照

明示以下课堂假设。在 [CWE-1322](https://cwe.mitre.org/data/definitions/1322.html) 练习中，入口采用单线程非阻塞模型，所选点假定为阻塞操作。在 [CWE-663](https://cwe.mitre.org/data/definitions/663.html) 练习中，两个入口允许同时运行，目标声明假定不可重入。在 [CWE-1265](https://cwe.mitre.org/data/definitions/1265.html) 练习中，目标也假定不可重入，只问直接调用关系是否能产生嵌套。样例均为不执行的绘图函数。没有据此判定实际系统存在弱点。

| 模型 | 标注位置 | 普通精确 | 全部定位时 FP | 按关系保留 TP / FP / FN / TN | 未决保护 |
|---|---:|---:|---:|---:|---:|
| 指定入口 | 120 | 80 / 80 | 40 | 40 / 0 / 0 / 40 | 40 / 40 |
| 第二个入口共享目标 | 120 | 80 / 80 | 40 | 40 / 0 / 0 / 40 | 40 / 40 |
| 嵌套重入 | 96 | 64 / 64 | 32 | 32 / 0 / 0 / 32 | 32 / 32 |

前两项各十种过程语法。第三项八种，C 和 C++ 的前置声明练习未覆盖。SQL 未纳入过程模型。每种语法每个问题按不同配方分校准、留出，各两道正例、两道反例、两道保护题。每条肯定路线逐边与独立读取的绘图函数及调用位置核对。统计按关系模拟保留，仍未决时保留。ast-grep 共选中 1148 处，336 个标注位置全部定位，812 个无标签位置不计准确率。Linux 逐题新建 Inspector，336 个位置三轮总耗时为 120.8、98.0、101.9 ms，不含定位、评分和压缩。

通过 `python -m evaluation.quality.context_study` 可离线复算。加 `--capture 新目录` 使用 ast-grep 0.51.4 重采。
