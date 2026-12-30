# 0.43　断言第一次通过，循环以后还会失败吗

```python
from jstring import Inspector, Request

file = "Canvas.java"
text = b"""class Canvas {
    void draw() {
        for (int i=0; i<3; i++) {
            assert i==0;
        }
    }
}"""
start = text.index(b"assert ")
q = Request(file, start, text.index(b";", start) + 1, "finite_assertions")
result = Inspector({file: text}).decide(q)
assert result.reason.value == "solved"
fact = result.answer["facts"][q.fact]
assert fact["enabled"]["rows"]["passed"] == [0]
assert fact["enabled"]["anyVisitFails"] is True
assert fact["enabled"]["laterFailureWitness"]["visit"] == 2
assert fact["disabled"]["visitCounts"] == [3]
```

启用时，`i` 为零时通过，为一时在同一位置失败。禁用时三次都跳过检查。对于可能重复的断言，用 `complete` 和 `enabled.anyVisitFails` 回答“是否有一次会失败”。只有 `reason == solved` 且满足本页前提时才可使用布尔结论。`rows`、`verdict` 和普通见证描述**第一次抵达**，`failureRows` 和 `visitCounts` 则覆盖每个输入下所有访问，直至退出或断言失败。`laterFailureWitness` 给出一个后来失败的路径。PR 简报保留 `verdictScope`、`anyVisitFails` 和计数，省略逐行见证和原始值。

## 何时使用

在已有 ast-grep 的 `assert_statement` 结果上，先保留可能失败和不能解释的位置。已有 `local_assertions` 时可以只对未决的 Java 候选补问 `finite_assertions`。需要两种模式的访问次数时可直接请求增强事实。两种事实都不默认加入全量查询，带有前提的回答仍要求检视。

[实现](../../jstring/finite_assertions.py)只解析同一教学快照内的一个普通 Java `void` 方法。按已完成初始化、类型正确、字符串为 `java.lang.String`、所有实参为原始布尔值、同一类使用相同断言开关的契约分别枚举启用与禁用。参数声明顺序的第一个参数取行号最低位。禁用时不求值断言，启用且失败时才求值附加消息。先在语法树上检查所有分支的操作是否可支持，包括不会选择的分支。计算仅在实际选择的路径上进行。

- 支持部分整数与布尔运算、字符串字面量及长度、直接拼接和条件表达式。局部写入可以包含简单自增、自减和整型复合加减。字符串身份、一般对象、整数溢出和无法证明类型的转换都可能拒答。
- 可跟踪无副作用的同类私有静态单返回助手和按声明顺序可验证的 `private static final` 常量。不解析任意对象、继承分派和外部字段。
- 支持 `if`、传统冒号式 `switch`、自然贯穿、无标签 `break`、普通 `for`、`while` 和提前 `return`。单层循环最多 8 次，每次方法遍历最多 512 步，表达式深度上限 24。另有至多 8 个布尔参数、64 个局部槽、16 KiB 方法、64 KiB 所在源文件与 32,768 点共享工作预算。任一需要的行或模式超额就整体返回 `exhausted`。未覆盖的结构返回 `unsupported`。不输出部分真假表。

## 独立题与历史对照

[计划与计分口径](branch_plan.md)和求解器封存在 [a9a7e23](https://github.com/OuYang-HX/source-flow/commit/a9a7e2319fc8fe705fb2eeed5a4338ac5cf3deaa)。收到[独立登记](branch_cases.md)后，核对了 136 个指定断言、32 个其他断言、208 个方法。初次汇总沿用了每个文件只有一个方法的假设，包含辅助方法的文件触发了校验失败。改为独立解析全部方法并要求每个断言恰有一个所属方法，重放同一批原始应答。没有修改计分器、规则、引擎、样本或先前记录。

| 指标 | local_assertions | finite_assertions |
| --- | ---: | ---: |
| 128 个有标签目标，全部行和两种模式均正确 | 24 | 120 |
| 目标未决 | 104 | 8 |
| 已回答但有错误的目标 | 0 | 0 |
| 728 个输入合计 1,456 个模式结局，逐项正确 | 320 | 1,392 |
| 另 8 个无标签保护目标，保留候选 | 8 | 8 |

旧版正确的 24 个仍然正确。新增 96 个，余下 8 个涉及字符串引用身份。4 个保护题的循环在预算内，得到可能失败的结论，其余 4 个涉及可变状态，保持未决。独立标签只验证首次抵达。重复访问有另外的[边界测试](../../tests/test_finite_assertion_edges.py)，没有把开发例算入这 128 道题。旧版的 21 道 Java 题与 3 个演示均保持正确，Python 按 0.41 另行回放。

## 公开教学组

[NIST SARD #111](https://samate.nist.gov/SARD/test-suites/111) 的 Java 617 组沿用原先的 34 个用例、166 个方法边界、98 个断言位置。带独立标签的 94 个入口无一缺少候选，另 72 个方法没有标签。本组已有历史成绩，变体属于相近模板。留出列对应原来的 66 个入口，不能据此推断其他项目的效果。这里只评估特定契约下的局部失败条件，实际影响和调用方能否触发仍需独立检视。

| 做法 | 送审方法 | TP | FP | FN | TN | 留出 FP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 原 ast-grep 定位 | 94 | 34 | 60 | 0 | 0 | 42 |
| 加 0.41 局部断言 | 88 | 34 | 54 | 0 | 6 | 38 |
| 加 0.43 有限控制流，单用或补问 | 80 | 34 | 46 | 0 | 14 | 32 |

与直接定位相比少审 14 个方法，误报减少 23.33%，精确率从 36.17% 到 42.50%。相对 0.41 额外移除 8 个负例。仍有 **70 个位置、66 个方法含未决事实**。未决全部保留，零漏报不能理解为逐项认出了所有正例。其余 28 个位置各有 14 个可能失败与 14 个未见失败。三个视图都保留直接评分和零匹配回退，独立计分编号数不变。

## 性能

[成对计时](results/branches/timings.json)每组 24 对，先后顺序交替。表内为每批总时间的中位数，单位为毫秒。新建 Inspector 的首次求解和同实例复查分开计时。两侧单独运行，不将两次测量相加估计按需补问成本。

| 平台 | 新题 136 个首次 | 新题复查 | 公开 98 个首次 | 公开复查 |
| --- | ---: | ---: | ---: | ---: |
| Linux A | 53.172 → 182.282 | 3.849 → 8.620 | 25.210 → 30.489 | 2.189 → 2.684 |
| Linux B | 87.017 → 339.743 | 6.703 → 15.396 | 44.672 → 53.272 | 4.045 → 4.970 |
| Windows | 85.530 → 277.655 | 5.753 → 12.863 | 43.523 → 50.847 | 3.637 → 4.348 |

对两种事实都能求解的新题 24 个目标，首次耗时按配对比值的中位数增加约 33% 至 48%，复查增加约 17% 至 19%。公开组中双方均可解的 12 个位置，首次耗时降低约 3% 至 5%，复查增加约 5% 至 8%。样本很少，两个小组不能相互抵销。全组还有解出更多问题的额外工作。

默认路径单独在 Linux A 测量 192 对。PR 首次中位数 20.543 → 20.539 毫秒，P95 为 25.239 → 25.218。`state,constraints` 首次中位数 138.369 → 138.133，P95 为 158.469 → 160.232。`reachability` 首次中位数 124.261 → 124.911，P95 为 143.117 → 142.958。这组微小差异不表明默认路径已加速。

## 复核方法

[逐题结局和方法计分](results/branches/observations.json) · [无源码首答](results/branches/first.json.gz) · [上版原始结果](results/branches/previous.json.gz) · [三端校验记录](results/branches/verification43.json)

在仓库根目录运行。首条只需要本项目的 Python 依赖。第二条还需将 `AST_GREP` 指向 0.51.4 可执行文件，`JULIET_JAVA_ZIP` 指向已登记的原始归档。按原假设验证位置、评分和计时，不编译或运行教学源码。封存引擎时三端各通过 3,034 项测试，随后又加入了题库及发布复核。

```sh
python -B -m unittest discover -s tests -p 'test_branch*.py'
python -B -c 'from pathlib import Path; import os; from evaluation.quality import branch_study as s; p = Path(os.environ["JULIET_JAVA_ZIP"]); assert s.evidence(live=True, binary=os.environ["AST_GREP"], archive=p) == s.read(s.ROOT / "observations.json"); assert s.timings(archive=p) == s.read(s.ROOT / "timings.json")'
```
