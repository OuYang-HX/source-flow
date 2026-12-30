# 绘图练习的跨版本文本读取

六种语法各有 24 对单文件样例。每个结构族的六种写法都留在同一分区。每种语法的 calibration 和 heldout 各有 10 对普通题和 2 对保护题。普通题中两类各占一半。

`cases()` 按 id 排序。before 和 after 中的 start、end 是 source 编码为 UTF-8 后的左闭右开字节范围，定位最终 return 中的局部变量。两版形参按位置对齐。输入行号从零开始，第 i 位表示第 i 个形参是否为真，第一个形参占最低位。inputs 给出改动前的参数个数。

oldValues 与 newValues 来自手写表。逐行比较到达时的完整文本，保留空串、空白和 Unicode 字符。提前退出在表中记为 null。任一行到达性改变或共同到达时文本不同即为 changed，其他普通题为 equal。保护题涉及可达的未解析调用或形参数量变化，两个值表整体为 null，判定为 unknown。样例源码仅作为文本处理。

`registration()` 分别对完整列表、移除 oldValues/newValues/expected 的输入列表、仅含 id 和上述三项的标签列表计算 SHA-256。各列表均按相同顺序以紧凑 JSON、键排序、保留非 ASCII 字符、末尾一个 LF 编码成 UTF-8。评估时仅向待测方提供输入投影，留出分区的标签用于最终核对。
