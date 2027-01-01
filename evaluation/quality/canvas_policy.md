# C++ 字段与内联方法

沿用 [member_policy](member_policy.md) 的 `open`、`variable`、`publicUse` 和最短访问路径。按 class 默认 private、struct 默认 public 和最近的访问标签绑定声明。只接受一个普通顶层类型、简单 int 字段和显式内联方法。variable 以 const 表示只读声明。成员 final 键在此表示 const，不推断对象不可变性。遇到预处理、基类、mutable、volatile、重载和未知调用等保留。CWE-766、493、767 仅对应这些附加条件下的观察。

[手标题卡](canvas_members.md) 于判定器开发前冻结。0.124 在 Linux 用 ast-grep 0.51.4 [规则](results/canvas_policy/members.yml) 定位 36 处，全部有标注。校准和留出各 12 处常规精确，6 个保护未知，各保留正例 6、误留 0、漏送 0。总共 36 → 24。结果仅适用于题面。

同批 Java 之后运行，定位 15.24 ms、求解 9.65 ms、普通上下文 0.95 ms、队列 1.49 ms。全页字节 22,335 → 21,112，跳过空页后 17,188。`python -m evaluation.quality.canvas_policy_study` 核对归档，另测加 `--capture 新目录`。
