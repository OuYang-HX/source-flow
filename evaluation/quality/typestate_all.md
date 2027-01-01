# 0.118 · 把规则的所有命中都放进待审队列

[标注范围](typestate.md) · [回放脚本](typestate_all.py) · [变更前](results/typestate_all/before/checks.json) · [变更后](results/typestate_all/after/checks.json)

同一份 [ast-grep 定位](results/typestate/calls.yml) 给出 720 个文件的 3,090 个候选。每个文件的全部命中作为一次 `review` 的输入，复用原始规则编号、字节范围和文本。与每个文件只送入一道标注题相比，实际留给下游的比例很不同。

| 分组 | 输入 | 仍待审 | 暂缓 |
|---|---:|---:|---:|
| 有标注的常规位置 | 480 | 240 | 240 |
| 必须保留的保护位置 | 240 | 240 | 0 |
| 没有标注的位置 | 2,370 | 2,370 | 0 |
| 合计 | 3,090 | 2,850 | 240 |

原标注子集缩减 33.3%，全候选缩减 **7.8%**。未标注项全部未知，不能计作误报或正确判断。优化后序列化简报合计 1,446,035 字节，按 `handle-state` 选择后为 1,388,975 字节，缩减约 3.9%。本页不增加 CWE 覆盖。

## 减少重复回溯

根据契约判断一个直接名称是否可能是观察点。若不匹配，在创建分析计划或取出缓存前直接返回未知。匹配仍要校验语法、声明、调用关系、实参和先前的操作，后续查询经过该语句也照常处理其副作用。对释放类问题同时考虑两种释放标记。所有模型中，名称相同本身不足以给出否定结论。

| `review` 共 720 次的累计中位数 | [0.117](https://github.com/OuYang-HX/source-flow/commit/0a911b0a22f599002c9d1520d79184d7bc6353e4) | 0.118 | 变化 |
|---|---:|---:|---:|
| Linux | 1,020.5 ms | 663.7 ms | −35.0% |
| Windows | 2,141.6 ms | 1,289.9 ms | −39.8% |

各版本连续三轮，计时排除定位、读取归档及简报序列化。测试基于十种语法的绘画练习，样本短，按先旧后新执行，不能外推到所有项目。原始时间见上方 Linux 记录和 Windows 的[旧](results/typestate_all/before/windows.json)、[新](results/typestate_all/after/windows.json)记录。

每一版两端的完整报告摘要一致。两版间按位置核对状态、比较结果、选择和证据，摘要一致。提前停止可改变未知原因，优化后总简报比旧版多 964 字节。原标注位置另与原先各自单独查询的完整结果逐项比较。

在相应版本运行 `python -m evaluation.quality.typestate_all --capture 新目录`。用 `--verify evaluation/quality/results/typestate_all/after` 离线核对，旧数据用 `before`。Windows 采集时可加 `--timings-only`，仅保存计时、计数和摘要，须核对同一版本的完整报告摘要。
