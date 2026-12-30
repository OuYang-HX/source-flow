# 0.42　局部整数复制、溢出与区间

Java 方法里把 `int` 表达式赋给 `long` 时，先按表达式自己的类型运算。`x` 取 `2147483647` 时，`x+1` 得到 `-2147483648`，再拓宽到 64 位。对照 `x+1L`，运算已经在 64 位中完成。因此两种写法里的 `a-x` 可能有不同的取值。

```python
from jstring import Inspector, Request

file = "Paint.java"
def offsets(initializer):
    text = b"class Paint { long offset(int x) { long a=" + initializer + b"; return a-x; } }"
    start = text.index(b"a-x")
    q = Request(file, start, start + 3, "stable_constraints")
    r = Inspector({file: text}).decide(q)
    assert r.reason.value == "solved"
    return r.answer["facts"][q.fact]["values"]

assert offsets(b"x+1") == [-4294967295, 1]
assert offsets(b"x+1L") == [1]
```

## 适用范围

只对需要精度的候选请求 `stable_constraints`。输入仍是文件、UTF-8 字节半开区间和事实名，目标项目无需编译或运行。先取原有 `inferred_constraints` 能提供的保守事实，再尝试追踪同一方法中没有后续写入的原始整数形参或字面量局部变量。普通区间、可能值和原文证据可以同时返回。看到 `values` 时应将其视为可能值的上界集合，不能推断每个成员都一定可达。若同时有区间，应取交集。

- 无环路径上，按词法绑定追溯至多四次局部复制，允许一次常量偏移。使用 [JLS 5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html) 的拓宽和提升规则以及 [JLS 15.18.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.18.2) 的整数加法语义。复制边有单独的 `stable copy` 证据。
- 用[差分约束矩阵](https://arxiv.org/abs/cs/0703073)表达诸如 `x-y ≤ k` 的关系。对每段有符号回绕区间独立求界，再合并各段结果。最多四个变量槽、八条约束、八个分支组合。过界或语义不明确时不追加这一层推理。不能把字段、可变读数和循环内复制当成稳定的参数。
- 查询可能保留较宽的既有上界。`decide` 中的 `exhausted` 标识确实耗尽工作预算，`indeterminate` 仍表示已分析但不能判定。两者都应保留给后续检视。`solved` 表示能提供事实，不能单独据此丢弃候选。

## 校验结果

[预先登记](stable_plan.md)和求解器封存在 [dd5d06c](https://github.com/OuYang-HX/source-flow/commit/dd5d06c2a700e2a611ed913b6176979c3acf26a0)。开题后没有改变求解器、答案、题目或评分。比较同一位置的两种事实。

| 题组 | 取值集合完全相同 | 只匹配上下界 | 范围仍过宽 | 非空子集上未决 |
| --- | ---: | ---: | ---: | ---: |
| [新题](stable_cases.md)中 83 个可抵达表达式 | 7 → 37 | 10 → 11 | 54 → 28 | 12 → 7 |
| [历史题](local_predicates.md)中 268 个非空真子集 | 173 → 186 | 25 → 25 | 11 → 1 | 59 → 56 |

新题共 88 个位置，独立模型枚举 3,155,968 组输入，1,156,614 次抵达。60 道主要题精确数从 1 变为 29，28 道保护题从 6 变为 8。总计 48 题的两个端点吻合，其中 10 个区间覆盖了实际不存在的内部值，另有 1 个离散集合包含多余值。其余 5 个空集原先有 1 个仍返回数值，本次全部拒答。拒答不证明不可达。

历史组保留全部 342 题和首次原档。其余 74 个全域或空集目标中，69 个保持拒答，**5 个空集仍返回了数值**。这类回答没有精度收益，不能拿来证明可达。两组均未发现任一分量排除真实值、证据位置无效或丢失已有精确答案。旧接口、逆序和重复查询与原记录相符。以上属于数值分析例题，不新增按 CWE 计分的编号，也不能转成误报或漏报改善率。

## 成本

同一台机器交替测量 24 对请求。每格为整批中位数，单位毫秒。首次包含新建 Inspector，同实例复查另计。只用双方均作答的 285 题比较同等任务延迟，另给出全部 430 题的绝对成本。

| 平台 | 285 首次 | 285 复查 | 430 首次 | 430 复查 |
| --- | ---: | ---: | ---: | ---: |
| Linux A | 150.962 → 184.400 | 6.552 → 6.876 | 221.644 → 266.123 | 9.781 → 10.302 |
| Linux B | 250.695 → 304.176 | 10.850 → 11.077 | 367.505 → 437.405 | 16.261 → 16.506 |
| Windows | 227.867 → 279.071 | 10.226 → 10.605 | 335.004 → 403.566 | 15.347 → 15.871 |

按同轮配对比值的中位数，增强查询首次增加约 21% 至 23%，重复增加约 3% 至 4%。因此保持显式请求。Linux A 单独测了 192 对旧路径。`state` PR 中位数 20.669 → 20.665 毫秒，P95 为 25.354 → 25.381。`state,constraints` 首次中位数 138.779 → 138.645，P95 为 161.191 → 160.077。`reachability` 首次中位数 125.103 → 125.553，P95 为 144.128 → 148.008。单台机器的微小差别不能解释为确定的加速。

## 复核

[逐题分数和变化](results/stable/observations.json) · [原始首答](results/stable/first.json.gz) · [计时汇总](results/stable/timings.json) · [三端核对与旧路径计时](results/stable/verification42.json)

在仓库根目录、已安装本项目依赖的环境中运行下列命令。首条离线核对历史记录，第二条按当前引擎重新求解并核对全部输出。冻结记录包括发布文档前的 2,949 项测试。后续版本若有意改变语义，应另存新结果并单列差异。

```sh
python -B -m unittest discover -s tests -p 'test_stable*.py'
python -B -c 'from evaluation.quality import stable_study as s; assert s.evidence(live=True) == s.read(s.ROOT / "observations.json"); assert s.timings() == s.read(s.ROOT / "timings.json")'
```
