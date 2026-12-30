# 三层绘图条件题

`layer_cases.cases()` 按 id 排列 330 对改动。每种语言在 calibration 和 heldout 中各有 6 对等价、6 对结果不同、3 对含外部调用。前者覆盖交换、结合、重复与取反，后者覆盖分配、提取、德摩根律与吸收。分组按结构族隔离，同一设计在不同语言中复用。

`before` 和 `after` 的 `start`、`end` 标记源码中完整表达式的 UTF-8 字节半开区间。普通函数按 a、b、c 枚举，SQL 两侧均按旧表达式首次读取的列顺序枚举。每一列依次取 False、True，SQL 再取 None，最右列变化最快。SQL 保留 UNKNOWN。逐行比较结果，返回值计数相同也可能有差异。

独立表达式树分别用于渲染和计算真值，无需执行目标源码。有外部调用时不假设纯度，两侧 rows 均为 None，标签为 unknown。保护题中的 probe 仅代表未知依赖，未提供实现。

`registration()` 返回数量及两份 SHA-256。输入摘要覆盖 id、language、file 和两侧源码，标签摘要覆盖 id、expected 和两侧 rows。两份记录均以 before、after 存放对应值，按 id 排序，使用键名排序的紧凑 UTF-8 JSON。
