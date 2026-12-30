# 0.37 · PR 中的逐项判定

ast-grep 负责选出位置。把匹配记录中的 UTF-8 半开字节区间和**同一版本**的源文件交给 `Inspector`。每项只问一个事实，单次可混合不同文件和契约。输入是文本，目标项目无需编译。

```python
from jstring import Inspector, Reason, Request

code = b"def draw(flag):\n    return not flag\n"
start = code.index(b"not flag")
view = Inspector({"brush.py": code})
request = Request("brush.py", start, start + 8, "boolean_outcomes",
                  {"inputs": [{"name": "flag", "nullable": False}]})
answers = view.decide_many([request, Request("brush.py", start, start + 2, "value")])
print([answer.reason.value for answer in answers])
print(answers[0].answer["facts"]["boolean_outcomes"]["complete"])
assert [answer.reason for answer in answers] == [Reason.SOLVED, Reason.INVALID_INPUT]
assert answers[0].answer["facts"]["boolean_outcomes"]["complete"] is True
```

输出 `['solved', 'invalid_input']` 和 `True`。第二项截断了单词，无精确节点。单项用 `view.decide(request)`。用 `decision.to_dict()` 生成可独立修改的 JSON 记录，包含 `reason`、`answer` 与 `diagnostics`，没有拷入原始请求。返回值可以含源文件名、位置或常量，交给下游前应按需要筛选。

| 枚举的字符串值 | 可据此采取的步骤 |
|---|---|
| `solved` | 读取 `answer["facts"][请求的事实]`，核对判定、条件与依据。完整答案也可能是“可能发生”或“不会发生” |
| `invalid_input` | 先检查文件键、选区、事实名和契约形状 |
| `invalid_source` | 核对所提供源码的编码和解析结果 |
| `unsupported` | 超出已建模的语法或语义子集，保留复核 |
| `exhausted` | 达到已识别的预算，保留复核。可考虑更小的独立请求 |
| `indeterminate` | 旧求解器给出不完整回答但缺少分类依据。保留原答复，不按诊断字符串猜测原因 |

`Request` 以精确字节参数发问，`boolean_outcomes` 和 `call_totals` 要求显式契约。原有 `at`、`at_many` 和 `assess` 仍可使用。每次最多 2,048 项，超过时在分析开始前抛出 `jstring.decision_errors.Exhausted`，不给出部分列表。传入迭代器的异常仍会到达调用方。每个视图仅供串行调用。无契约重复项可共享计算，返回的可变内容相互独立。每份契约单独检查。

新边界用类型传递已知的输入、适用性和预算问题。已接入严格模式的路径包括布尔契约、调用计数和部分 SQL 查询。未建模的内部异常在这些边界向调用者传播，处理器应记录错误并保留候选。仍有旧路径会先自行折叠异常，新接口不保证每个未决项都有精确类别。任意错误和未决都不应自动消警。

## 结果与偏差

[封存方案](decision_plan.md)固定引擎、输入与评分。以下都属于课堂检视问题，真实 PR 的误报率、漏报率及可控性仍需额外标签。

* [原布尔组](results/decisions/typed.jsonl)的 453 项中，369 个完整答案与旧版逐字段相同，另有 53 个不支持、18 个源码问题、11 个输入问题、2 个超限。11 个输入问题原来以异常呈现。增加分类未增加完整答案数。
* [首次混合组](results/decisions/score.json)**未通过**。38 个编号各呈现 4 次，包含 4 个未定类别观察项。152 次呈现中 132 次符合登记，20 次偏差涉及 5 个编号。114 次与单问的逐行比较均一致。登记错误地将 SQL 的 24 层限制用于四种语言的 31 次逻辑非，还遗漏了 Java 要求静态方法。四个深度题原定均应超限，实得三个完整、一个不支持。Java 实例方法的简单形参题原定完整，实得不支持。保留原评分和原文。
* [事后边界复核](decision_depth.md)按根深度 0、最大 64 重测，32 个预算内完整、16 个超限、8 个实例方法不支持。56/56 符合新登记，不回填首次得分。
* [调用计数盲测](totals.md)已用于开发。旧组 148 个完整答案逐字段保留，补出 22 个 Python 和 18 个 C 的精确范围。188 个有界问题现全部精确，20 个对照均保留未决，其中 4 个的拒绝原因变化。只有在调用含义和前提全部成立时，才可排除 62 个不超限的负例。无条件队列保留 208 项。[逐项变化](results/decisions/observations.json)含 44 条。
* [独立确认](totals_confirmation.md)比较 [0.36](results/decisions/prior.json) 和 [0.37](results/decisions/candidate.json)。Python 从 0/48 到 41/48，C 从 16/48 到 24/48。共 65/96，剩余 31 项包括 7 个整数标注的条件形参、16 个未接受的头文件形式和 8 个未通过 C 语法解析的输入。12 个保护题没有错误确定结论。未改变选择规则。
* Python 限普通形参及简单标注，依赖标注名解析无副作用且 `bool` 为内建类型。C 仅识别受限的首行有效指令 `#include <stdbool.h>`，依赖标准定义及无其他相关宏。两者均继承[调用次数的前提](totals.md)。[矩阵](results/decisions/overview.csv)增加 4 个有条件的语言组合，涵盖 621 个事实组合。957 个编号中仍为 6 个有公开场景评分、105 个有条件事实、79 个只有语法练习、767 个待验证。

## 时间与复算

[同机 192 对](results/decisions/verification37.json)`state` PR 中位数 21.467 → 21.386 ms，P95 为 27.231 → 26.677 ms。`state,constraints` 首次查询 143.070 → 142.078 ms，`reachability` 为 128.867 → 128.490 ms。重复查询的 P95 分别为 9.877 → 9.946、3.406 → 3.826 ms。短测波动不能证明普遍提速。

[另测新接口](decision_costs.md)，17 组全行及完成状态相同，预热后每组 6 对。64、512、2,048 个不同 `value` 位置的逐对耗时比中位数为旧批量入口的 2.56、2.53、2.13 倍，各有一半未决。2,048 次循环 8 个位置为 1.08 倍。三组布尔契约为 1.06 至 1.11 倍。[原始样本](results/decision_costs/pairs.jsonl)包含预热。

旧 SQL 审计锁定求解器文件的精确摘要。新增异常分类后该审计按设计拒绝在新文件上运行。保留原审计，在旧版本上复核，再用[同一组输入](results/decisions/sql-table.json)对比两版。27 个原例、180 个组合的结果和正反序稳定性一致，定位复算相同。[迁移记录](results/decisions/sql-transfer.json)分别保存了两份源码摘要。两台 Linux 与 Windows 上[更早的 323 份评分和位置](results/decisions/prior37.json)无变化，三端本期重放和矩阵校验值一致。

仓库根执行 `python -X utf8 -B -m unittest discover -s tests -p test_decisions_release.py`，复算首次成绩、补测、调用计数、矩阵和时间。复核当前版本的采集用 `evaluation.quality.decisions_study.evidence(live=True, binary=可执行路径)`，按[原调用次数协议](totals.md)配置同一语法包。对比结果时固定版本，避免将未来的语义改动计成同一版本的重放。
