# 从断言位置反查局部条件

在指定的 Java 方法或 Python 函数中，`local_assertions` 同时回答启用和禁用断言时的结果。给定完整语句的 UTF-8 字节范围，按声明顺序穷举至多 8 个布尔形参。返回每一种输入落在哪条路径，还可复核局部写入和控制条件。默认检视路径不开启此项。

```python
from jstring import Inspector, Request

file = "Paint.java"
text = b"""class Paint {
    void draw(boolean blue) {
        String ink;
        if (blue) ink = "ab"; else ink = "";
        assert ink.length() == 2;
    }
}"""
start = text.index(b"assert ")
q = Request(file, start, text.index(b";", start) + 1, "local_assertions")
r = Inspector({file: text}).decide(q)
assert r.reason.value == "solved"
f = r.answer["facts"][q.fact]
assert f["enabled"]["rows"]["passed"] == [1]
assert f["enabled"]["rows"]["stopped"] == [0]
assert f["disabled"]["rows"]["skipped"] == [0, 1]
```

输入向量从 0 编号，源码行从 1 开始。向量最低位代表第一个布尔形参。`passed` 和 `stopped` 表示抵达且通过或失败，`skipped` 表示抵达但禁用了断言。`returned`、`earlierStop`、`bypassed` 分别表示提前返回、前一断言失败、未进入目标所在分支。每个模式下所有输入恰好各出现一次。只有 `solved` 可以读作求值成功。未知语义、资源不足和非法请求分别保留诊断。不把没有答案当成条件为假。

## 适用范围

- 来源固定为无环、普通的局部代码，假定已成功进入函数，Java 已正常完成类初始化。输入只有真正的布尔值。Python 注解本身不保证运行时类型。两种模式依据 [JLS 14.10](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.10) 和 [Python assert](https://docs.python.org/3.13/reference/simple_stmts.html#the-assert-statement) 分开求值。
- Java 可有同文件其他方法和 `throws`。支持部分局部 `int`、`boolean` 和 `java.lang.String`、常量拼接、空引用判断、`isEmpty()` 及按 [UTF-16 代码单元](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html) 计算的长度。假定代码类型正确。拒绝不确定的引用相等、可能溢出的整数运算和未建模调用。不会运行样例。
- Python 按[物理行规则](https://docs.python.org/3.13/reference/lexical_analysis.html#physical-lines)处理单独的 CR。解析时等长替换，原字节、CRLF 和半开区间保持不变。回归用例包括注释后的赋值和不支持的源编码。
- 函数最多 16 KiB、2,048 个语法结点、128 个控制流块、64 个局部槽，所在文件至多 256 KiB。求值和证据也有预算。旧接口 [assertion_paths](assertion_paths.md) 保留输入限制契约。新接口固定完整布尔域。

## 单独计分的 Java 教学场景

[预登记方案](assertion_plan.md)和[引擎提交](https://github.com/OuYang-HX/source-flow/commit/9c16784496ddfef0e8b838aa750ff6112a693870)在首测前冻结。按 [SARD #111](https://samate.nist.gov/SARD/test-suites/111) 的[方法登记](lesson_groups.md)，检查全部 34 个文件、166 个方法。正负标签来自教学套件入口约定。另有 72 个方法无独立标签，均未命中。真实 ast-grep 0.51.4 的[固定规则](assertions/java.yml)定位 98 条断言，覆盖全部 94 个带标签方法。每个方法按命中并集只计一次。本轮没有未命中方法，完整回退与直接视图重合。

在假定启用断言、约定输入和执行语义成立时，只移除完整证明全部输入不会在此失败的位置。未决一律保留。旧接口在这组的 98 个位置全部未决。[首次应答](results/assertions/public.json)与[新计分](results/assertions/public-local_assertions.json)保留全部方法与两套模板、17 个变体的分组。

| 分组 | 方法 | 正例保留 | 语法误报 → 局部误报 | 漏报 | 待复核 |
|---|---:|---:|---:|---:|---:|
| 校准 | 28 | 10/10 | 18 → 16 | 0 | 26 |
| 留出 | 66 | 24/24 | 42 → 38 | 0 | 62 |
| 合计 | 94 | 34/34 | 60 → 54 | 0 | 88 |

两个模板各保留 17 个正例、27 个负例。误报数量下降 10%，误报率从 100% 降至 90%，精确率由 36.17% 升至 38.64%。仅 12 个位置得到答案，其中 6 个可能失败，6 个可排除。82 个方法仍有未决位置。86 个未决位置的首个原因分别为标量操作 24、字符串观察条件 20、缺少局部定义 16、前置语句 12、循环或异常路径 8、其他控制流 6。这里的召回依赖保守保留，不能说明求解器已解释全部正例。

[CWE-617](https://cwe.mitre.org/data/definitions/617.html) 还涉及触发者和后果。本组只检验教学方法标签和局部失败条件，两种模板的结果不能推断实际仓库准确率。[原六类计分](numeric.md)保持独立。同一语法只计一格，累计 [192/957 个现行编号](results/assertions/census.json)涉及某种练习，其中 7 个有公开教学计分、106 个为条件事实、79 个仅有语法样例。765 个尚无练习。只用 `python -m evaluation.quality.catalog 617 java` 即可离线查看当前计分与规则，`status` 保留原始表状态，`exerciseStatus` 为本次累计状态。

## 独立课堂题

[42 道布尔题](condition_cases.md)与上述方法独立，Java 与 Python 同构。每种语言 21 个目标全命中，另有 16 个前置断言。按原标注逐行核对 292 个输入、584 个模式结果。两个接口都全部吻合。6 个演示另列。两种语言各有 7 个可失败、7 个可达且不会失败、7 个未抵达。没有外部前提时，条件事实不触发默认降噪。Python 只登记局部事实。冻结前一版本直接重放的 82 个文件应答和当前旧接口相同。

## 成本和核验

[每端 24 对交错样本](results/assertions/timings.json)中，首次耗时包含新建 Inspector，第二次在相同实例复用请求。定位含临时文件和外部命令开销。各组按整批毫秒中位数列出。独立板每种语言 21 个文件、37 条断言，包括前置语句。

| 机器 | Java 独立板首次，旧 → 新 | Python 独立板首次，旧 → 新 | 34 文件公开组定位 | 公开组新查询首次 / 重复 |
|---|---:|---:|---:|---:|
| Linux A | 13.972 → 14.479 | 13.149 → 13.594 | 10.439 | 16.305 / 1.576 |
| Linux B | 24.846 → 25.525 | 21.854 → 24.250 | 14.794 | 31.276 / 3.425 |
| Windows | 22.537 → 23.468 | 19.547 → 21.475 | 73.591 | 28.369 / 2.751 |

在能够完整比较的独立题上，新增校验和语义有成本。公开组两端的作答数量不同，只列绝对成本。[Linux A `state` PR 对照](results/assertions/verification41.json)测量 192 对，中位数 20.700 → 20.723 ms，P95 为 26.339 → 25.600 ms。`state,constraints` 和 `reachability` 另各测 192 对。三端重放[之前的 323 份记录](results/assertions/prior41.json)，并核对 0.39 与 0.40 的观察和图证据。

离线检查可运行 `python -B -m unittest discover -s tests -p 'test_assertion_release.py'`。在本次引擎快照上，设置 `SG` 和 `JULIET_JAVA_ZIP` 为 ast-grep 与原始归档的绝对路径，可重做定位、首答、反序、逐项和交错计时。计时输出文件须为新路径。

```python
import os
from pathlib import Path
from evaluation.quality import assertion_cost, assertion_study
options = dict(binary=os.environ["SG"], archive=Path(os.environ["JULIET_JAVA_ZIP"]))
cells, summary = assertion_study.evidence(live=True, **options)
assert summary["public"]["unknownSites"] == 86
assertion_cost.measure(Path("assertion-timings.json"), **options)
```
