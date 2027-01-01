# 条件成立处的画带

先固定[片段边界](ribbon_guard_edges.py)、[控制字符](ribbon_guard_symbols.py)、[渲染与评分](guard_words_study.py)，再实现路径约束。每个开放形参取约定字符集上的任意有限串，允许空串。接收者按顺序拼接全部实参。只有条件成立才画，校准用正向分支，留出改写为反向条件提前返回。判断的是接收位置的一个必要格式约定。

| 约定 | 输入字母 | 所问性质 |
| --- | --- | --- |
| [117](https://cwe.mitre.org/data/definitions/117.html) 单行课堂记录 | a、b、换行 | 本应为一行的内容是否可能包含换行 |
| [158](https://cwe.mitre.org/data/definitions/158.html) 禁止零字符的下一环 | a、b、NUL | 是否可能留下 NUL |
| [790](https://cwe.mitre.org/data/definitions/790.html) 画带的保留标记 | a、~ | 是否可能留下保留标记 |
| [1236](https://cwe.mitre.org/data/definitions/1236.html) 约定首等号有特殊含义的表格字段 | a、= | 是否可能以等号开头 |

没有实际写文件、打开表格、调用外部程序或判断输入信任关系。上述四项都是显式条件事实。每项的两组各 2 道混合、2 道从不、2 道未知，共 48 道。短串检查以独立文本操作遍历长度 0 到 3 的输入对，校对手算和见证。任意长度下的阴性需要手标约束与分析证据。对 Java、Go、Python、JavaScript、TypeScript、TSX 和 ArkTS 各渲染一遍。复用调用定位规则，所有无标签和未知调用保留。
