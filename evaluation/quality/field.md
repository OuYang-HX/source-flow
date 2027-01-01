# 0.79 · 接收者身份与索引扫描行数

[固定题目](field_cases.md)覆盖两个过去未验证的条件。所有源码都是不执行的绘图文本，不能据此判断真实软件风险。每种语法各有 16 道校准、16 道留出，分组均为 6 正、6 负、4 保护。

| 观察 | 全部标识符 | 标注位置 | 无标签 | 精确 | 常规未知 | 保护题保留 | 标注待审模拟 |
|---|---:|---:|---:|---:|---:|---:|---:|
| C++ 接收者 | 220 | 32 | 188 | 24/24 | 0 | 8/8 | 32 → 20 |
| SQL 范围与访问量 | 377 | 32 | 345 | 24/24 | 0 | 8/8 | 32 → 20 |

每组普通题 TP / FP / FN / TN 均从 12 / 12 / 0 / 0 到 12 / 0 / 0 / 12。全部 64 个标注位置被同一版 ast-grep 定位，另外 533 个无标签位置不打分。保护题全部明确返回不支持。基线保留所有标注命中，增强组按选定问题模拟暂缓已证明的反例。未改变产品默认队列。

* [CWE-1082](https://cwe.mitre.org/data/definitions/1082.html) 的课堂问题限定为 C++ 类内的一次显式操作。只验证其中的指针是否为 [当前实例](../../docs/receiver-identity.zh.md)。即使相等也不能判断销毁时机是否合法。
* [CWE-1094](https://cwe.mitre.org/data/definitions/1094.html) 的课堂问题限定为给定完整均匀整数分布、固定索引及明确的[范围扫描模型](../../docs/sql-range-work.zh.md)。独立枚举与求解结果的行并集、访问总数和阈值分类逐项吻合。真实数据分布和选用的计划未知。
* MITRE 将这两项的实际漏洞映射均标记为 `Prohibited`。这里只记录对应结构和计数的教学证据，不作现实漏洞映射。
* [CWE-1045](https://cwe.mitre.org/data/definitions/1045.html) 的 C++ 格继续保留为未验证。根据 [C++ 虚函数规则](https://eel.is/c++draft/class.virtual)和[析构函数规则](https://eel.is/c++draft/class.dtor)，子类析构函数可能继承虚函数语义。沿用[既有析构研究](destructor_dispatch.md)的结论，不能按关键字缺失补正例。

[原始观察与摘要](results/field/checks.json)和[两格证据](results/field/layer.json)支持离线复算。

```sh
python -m evaluation.quality.field_study
python -m evaluation.quality.layers
python -m evaluation.quality.layers 1094 --language sql
python -m evaluation.quality.layers --open-only --csv
```

`layers` 保留 `previousStatus` 和 `baseline`，按当前最强证据去重。`gaps` 保持历史归档不变。0.78 的首轮双平台 CI 报告一项旧材料的摘要变化，原因是当时直接扩展了 `gaps.py`。已恢复原文件，将新查询单独放在 `layers.py` 中。旧版校验值、保护测试和原始评分未变。
