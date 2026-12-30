# Java 表达式的附加整数约束

## 目标与冻结

在同一源码快照的选定表达式上，检查能否得到比该表达式静态类型全集更多的整数信息。每条课堂输入是独立的 `Panel.java`，标记位置换算为 UTF-8 半开区间后删除标记。普通整数参与图形参数计算，所有可见分支、写入和方法体均来自课堂片段。未知调用或未提供实现的方法在正常返回时允许其声明或赋给局部的原始整数类型域内任意值。没有编译、加载、执行 Java 程序，也不假设数据库、类路径或外部 API 的行为。

真值独立于引擎和语法分析器。按 [JLS 21 整数类型](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.1)、[转换和提升](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6)和[表达式规则](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html)，手写各选区的静态类型，在包含它的返回或赋值转换之前比较。整数除法向零取整，余数按被除数减去商与除数的乘积求出。窄化按类型位宽取模后恢复符号，`char` 取无符号值。枚举布尔分支和有限输入域时保留重复读取的相关性，乘积最多 65,536 次。宽整数使用手工证明的连续像或有限集合，不用抽样值替代全集。只收集求值可正常结束的到达情形，空域不推出任何数值。

每个位置只计一次。两组按语义家族隔离，在读取候选之前同时冻结。开发组为 85 个独立位置，其中 56 个具有可展示的严格区间，21 个与静态域相同，2 个只是集合比全集小，3 个属于 JSON 边界，3 个没有可达正常值。留出组在候选摘要确认后方可测量，分组、题目、坐标和真值均不得按后续答案切换。开发组清单 SHA-256 为 `ea64b16c5f13e261158ebb4d816bdb39bfb1404be7e796c59586ab37c9117fe6`。每组摘要覆盖包含源码、位置、类型、值域、语义家族和标识的有序记录，按键排序的紧凑 JSON 编码。真值文件用十进制字符串保存整数，`support=null` 表示最小值至最大值之间所有整数都可达。

## 评分

使用 `Inspector.at(file, start, end, facts="inferred_constraints")`，旧版在相同位置请求 `partition_constraints`。公开响应须对齐文件、语言、行和精确区间。每个问题独立创建快照并原位复查。预测时只传源码与位置，按内容标识排序，不传标签或类型。旧版引擎摘要为 `891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b`。首轮原答、逆序原答和评分各保存一份，拒绝覆盖。耗时含建快照和查询，复查另计。

- `complete=true` 和 `reasons=[]` 时，`interval` 必须含 `lower` 和 `upper`。端点为整数或 null，按 [RFC 8259 第 6 节](https://www.rfc-editor.org/rfc/rfc8259#section-6)约定绝对值不超过 2⁵³−1。大于安全范围的端点留空，不能饱和到一个排除真值的假界。空端点只保留原始类型界。
- 可选的 `values` 是无重复、非空、安全整数的有限上界集合。已有有用集合时允许省略区间。集合与区间均须覆盖所有可达值，集合必须落在所报区间和类型域内。仅已知两个端点不能冒充完整的离散真值。静态类型的全部可能值本身不作为新增结论。
- `complete=false` 需保留非空原因且省略区间与集合。全集和空域的正确拒答、可求区间缺答、仅需集合才有用的缺答分别列出。旧版只有完整类型界的结果记 `legacy-type`，完整但没有数据记 `legacy-no-data`。在新接口，这两类完整回答都记 `no-information`。
- 正常区间按精确包络 `tight`、仅在可展示端点精确 `wire-tight` 和较宽但仍有严格信息 `wider` 区分。集合按 `exact-set` 和 `wider-set` 区分。若全部有效端点均超出展示范围，接受安全的严格保守界或明确拒答，另列 `json-estimate` 和 `json-withheld`。区间过窄、集合漏值、不可达位置断言、非法展示、越界、缺答和不稳定独立报告。
- 逐位置对照已发布基线。原有有效上下界消失算 `lost-bound`，任一端放宽算 `weakened`。两者独立于新增有效结果。集合以其最大最小值与旧版区间比较。旧版保护失效另计。位置数量不因解析失败、未决或重复测量改变，额外答复另报。

## 复现

使用 [评分工具](bounds_oracle.py) 和 [模拟响应单测](../../tests/test_bounds_oracle.py)。分别选择旧版和候选引擎目录，使用与 [engine_digest](public_python_bindings.py) 相同的包摘要。每次指定新的输出文件名。

```sh
python -B -m unittest discover -s tests -p test_bounds_oracle.py
python -B -m evaluation.quality.bounds_oracle freeze --cohort dev --out inventory.json
python -B -m evaluation.quality.bounds_oracle measure --cohort dev --fact partition_constraints --engine-sha256 "$BASE" --out old.json
python -B -m evaluation.quality.bounds_oracle score --cohort dev --run old.json --out old-score.json
python -B -m evaluation.quality.bounds_oracle measure --cohort dev --fact inferred_constraints --engine-sha256 "$ENGINE" --out first.json
python -B -m evaluation.quality.bounds_oracle score --cohort dev --run first.json --baseline old.json --out first-score.json
```

逆序复查时给 `measure` 增加 `--reverse`。已获准启封后才把 `dev` 切换为 `blind`，并在新的输出目录中按原流程重放。
