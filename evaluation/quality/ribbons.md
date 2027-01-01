# 文字变化与格式变化是两个问题

给定一个绘图函数和一个格式条件，调用者可能只想检查某个参数能不能改变条件的真假。把 `"蓝墨"` 改成 `"蓝青"`，文字变了，但“蓝的出现次数为奇数”仍然成立。把 `"蓝蓝"` 改成 `"青"`，两边都不成立。两组对格式的影响都相同，但如果问题是“所有结果都不包含奇数个蓝”，只有第二组满足。

```python
from jstring import Inspector, Request

source = 'def paint(day):\n    draw("蓝墨" if day else "蓝青")\n'
raw = source.encode()
lo = raw.index(b'draw(') + len(b'draw(')
hi = raw.rindex(b')')
spec = dict(model="dfa", alphabet="蓝", initial=0,
            accepting="01", transitions=[[1, 0], [0, 1]])
effect = dict(spec, model="structure", check="dfa", mask=1)
view = Inspector({"panel.py": source})
membership, change = view.decide_many([
    Request("panel.py", lo, hi, "text_structure", spec),
    Request("panel.py", lo, hi, "input_influence", effect),
])
```

`text_structure` 的 `matching` 列出符合条件的输入行。`input_influence` 的 `comparison` 返回 `stable`、`changes` 或 `unknown`。最低位对应第一个布尔参数。`--queue input-influence` 可暂缓已经证实对所选输入稳定的记录，包含始终满足的情形。想保留任一可能满足的记录时应看 `--queue text-structure`。两种队列均保留未知项。

按 Unicode 码点从左向右读取，起始状态和目标状态从零编号。每一行是当前状态，列依照 `alphabet` 的字符顺序，最后一列处理其他字符。`accepting` 按状态标出是否接受，处理空串时检查初始状态。最多 16 个状态、16 个不同字符，单次读取与文本长度成正比。无归一化或回溯。自动机和文本语义由调用者指定。没有接收者约定时不能据此推断真实行为。

## 固定题卡

[登记](ribbons_plan.md)中有 120 组手写输入，每组用七种语法表达。首次取证遇到默认检视省略见证行号，评分前改为在同一位置另取原始答案核对行号，未调整标签、题卡、定位或决策。下表的“正”指给定的布尔参数可改变这个格式条件。

| 输入集 | TP | FP | FN | TN | 普通文本变化的 FP | 未知保护题 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 校准 | 140 | 0 | 0 | 140 | 140 | 140 |
| 留出 | 140 | 0 | 0 | 140 | 140 | 140 |

560 项常规问题的原文变化、格式接受行和影响判定均与手写预期相符。另 280 项未知全部保留。ast-grep 在 840 个指定位置外还找到了 280 个没有标签的调用，全部计入待复核量。按普通文本变化保留 1,120 个，按给定格式变化保留 840 个。Linux 单次采集定位 175 ms，检视 695 ms，另取原始对照 662 ms。对照时间单列，未测吞吐上限。

结果仅适用于这些教学条件，语言展开和留出组共同使用同一组格式定义。不能据此估计真实缺陷的误报率或漏报率。`python -m evaluation.quality.ribbons_study` 离线复算，[记录](results/ribbons/checks.json)包含原始回答摘要、引擎和题卡指纹。
