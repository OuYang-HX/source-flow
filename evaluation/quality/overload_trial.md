# Java 静态重载的独立留出复验

这组练习考查一个问题。给定完整的方法调用表达式，`inferred_constraints` 能否选中正确的静态声明，并给出可信的整型返回值、区间和证据位置？

输入是手写生成器构造的小型画板函数，共 336 个独立内存快照。每个快照只查询一个位置。全部题目在候选复验前封存，没有抽出开发题。生成、评分、复验均不编译、导入或执行 Java 样例。

## 离线入口

在已有项目依赖的仓库根目录运行。前两条命令只需 Python 标准库和本目录的资料。第三条从压缩首答还原指定一侧的全量结果。最后三条查询当前工作树并核对正反顺序。

```sh
python -B -m evaluation.quality.overload_trial --verify
python -B -m evaluation.quality.overload_trial --manifest > questions.jsonl
python -B -m evaluation.quality.overload_trial --history baseline > earlier.json
python -B -m evaluation.quality.overload_trial > now.json
python -B -m evaluation.quality.overload_trial --reverse > reversed.json
cmp now.json reversed.json
```

`--history` 还接受 `candidate`。历史成绩与当前工作树可以不同。Python 调用方式如下。

```python
from evaluation.quality import overload_trial

current = overload_trial.run()
print(current["score"]["totals"])
previous = overload_trial.history("candidate")
assert current["manifestSha256"] == previous["manifestSha256"]
```

`run()` 每题新建一个 Inspector，对精确的 UTF-8 半开字节区间调用 `at(file, start, end, facts="inferred_constraints")`。返回值不含计时。它按题目 ID 给出全量原答 `answers` 及评分 `score`，其中 `totals`、`groups`、`details` 分别保留总计、分组及逐题结果。查询异常仅记录异常类别，原题仍参与评分。该接口不检查引擎版本，也不读取任何历史答复。反向查询使用 `run(reverse=True)`。

`history(arm)` 解压指定一侧的原始首答，校验文件、题目顺序和原答摘要，复用封存判定器重新评分，返回同样的结构。`verify()` 进一步核对两份历史逐题结果、改进与退步以及未给出的返回表达式位置。运行 `python -B -m unittest tests.test_overload_trial` 可检查封存数据、错判保护和与当前引擎的隔离。

## 标签如何确定

264 个闭合快照的普通静态重载都只涉及整型基本类型。每题以正常进入调用者为条件。编译期类型与运行时可能取值分开推导。布尔选择使用全部允许赋值，重复引用同一个选择时保持关联。没有数值约束的整型参数只用于实际取值不影响返回常量的练习。闭合组含 176 个跨文件快照，204 个单值和 60 个双值结果。返回类型为 171 个 `int` 和 93 个 `long`。

1. 按 [JLS 21 §5.6](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6) 处理一元、二元和选择表达式的数值提升。移位结果取左操作数提升后的类型，见 [§15.19](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.19)。
2. 按 [§15.25](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.25) 和 [§15.29](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.29) 单独核对条件表达式中较窄类型与可表示的整型常量表达式。布尔值已知时，两个结果臂仍参与静态定型。
3. 根据 [§5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3) 与 [§15.12.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2) 的适用性和最具体声明规则选择目标。在本组基本类型域中，用各坐标的最近可用类型再核对一次。没有唯一目标时保留未决。
4. 根据 [§5.1.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.3) 处理显式窄化。用独立的整型算术和位宽规则计算允许的返回值，按生成文本直接定位调用、目标声明和返回表达式。

另外 72 个保护快照包含缺失声明、无适用声明、重载歧义和参数数量不匹配。部分输入有意缺少类型信息或无法通过 Java 静态类型检查。未引入外部类路径。

## 计分与缺失

- 闭合题的严格通过要求完整、非空的整数事实，正确的返回存储类型、精确结果集合及其区间，另有调用点 `call` 和完整声明 `callee` 的准确位置。每个位置都核对文件名、从 1 起的行号和字节区间。仅凭返回数值不能取得调用绑定分。若仅给出收窄的连续区间，须与完整结果集合逐值等价。
- 保护题应给出未完成及理由，不能声称已有确定目标或值。单独的存储类型提示另记。遗漏真实取值、指向错误声明或错误返回位置、宣称错误存储类型均单计过强断言。宽而保守、拒答、格式不符另计。
- `return` 角色是否精确指向返回表达式是预登记的独立指标。候选没有提供该角色的 73 条均返回 `int`，旧版在这些位置均未解。实际出现的返回点没有指向其他重载。
- 评测仅限这里的纯源码课堂子集。它不覆盖任意 Java 编译器特性、装箱、泛型、实例分派或真实项目中的出现频率。

| 指标 | 历史基线 | 冻结候选 |
|---|---:|---:|
| 闭合题严格通过 | 48/264 | 264/264 |
| 精确返回值集与区间 | 48/264 | 264/264 |
| 调用与完整声明位置均正确 | 48/264 | 264/264 |
| 另有准确返回表达式位置 | 48/264 | 191/264 |
| 保护题保留未决 | 72/72 | 72/72 |
| 过强断言 | 0/336 | 0/336 |
| 总严格通过 | 120/336 | 336/336 |

按同题配对，216 条改进，120 条持平，严格通过退步 0 条。首次、同位置复查及正反序结果在各自引擎中一致。

## 证据和成本

原答按最初出题顺序存为 [基线](results/overload_trial/baseline.jsonl.gz) 与 [候选](results/overload_trial/candidate.jsonl.gz) 两个 gzip 文件。解压后每行是 `[题目 ID, 原始响应]`。校验值、引擎指纹、配对结果和计时汇总见 [history.json](results/overload_trial/history.json)。引擎指纹仅用于辨识历史两侧。规范化 JSON 使用排序键、紧凑分隔符、ASCII 转义和末尾换行。

- 独立教学随机数以十六进制保存在 [overload_trial.py](overload_trial.py) 的 `SEED_HEX`。清单包含题面、位置和全部期望，SHA-256 为 `24fb0835b06e0b5feef6353a0483ee02b07c92c281472ca7e714c454f9cdfa56`。生成结果发生变化时复验会拒绝变更后的清单。
- [生成器](overload_generator.py) 的旧启动段会写文件，公开副本逐行加上 `# archived: ` 前缀。按 UTF-8 和 LF 读取后移除此前缀即可还原封存字节，无需执行旧启动段。原始 SHA-256 为 `c8da84a9f836553707d8507d9b2e51bc76436b7168465e949e624f36c13d6b83`。
- [判定器](overload_judge.py) 原样保留，SHA-256 为 `581e2ff870f3e362bf27f75d3fa4571037c682a29da799731282b74942c68103`。评分代码及题目生成逻辑均未依照候选结果调整。

每侧 8 轮独立进程，交替安排两侧先后和题目顺序，同一单核。首查包含快照构造及首次按需加载，复查沿用同一 Inspector 和位置。计时不含进程启动、顶层包导入、序列化和评分。下表以微秒给出中位数和按顺位向上取整的 P95。

| 测量项 | 每侧次数 | 历史基线 | 冻结候选 |
|---|---:|---:|---:|
| 首次查询 | 2,688 | 760.70 / 1,363.05 | 858.34 / 1,239.84 |
| 同位置复查 | 2,688 | 14.87 / 28.75 | 15.51 / 24.99 |
| 每进程首题 | 8 | 63,823.60 / 69,443.37 | 62,946.38 / 68,308.10 |

候选的首查和复查中位耗时分别上升 12.8% 和 4.3%。基线有两轮耗时较高，合并后的 P95 下降不足以证明稳定提速。复验只重算判定，保留原时序汇总。
