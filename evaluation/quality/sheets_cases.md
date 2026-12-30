# 画图教学样例登记

`cases()` 返回按 id 升序排列的记录。Java 的 holder 与 Go 的 go-text 各有 30 项。每套的 calibration 和 heldout 各含 12 项 regular（fixed 与 varies 各 6 项）及 3 项 protection。每项有独立的 family。

source 是单文件文本，file 指定文件名。start 与 end 是最后一次出现的 tone 在 UTF-8 文本中的半开字节区间。inputs 表示入口布尔参数数量。普通题 outputs 按从零开始的行号排列，第一个参数对应最低位，位值 1 表示真。提前退出用 None，分类时忽略该行。保护题 expected 为 unknown，整个 outputs 为 None。

`registration()` 对完整列表 cases、去掉 expected 和 outputs 的列表 inputs、只保留 id 与上述两个字段的列表 labels 分别计算 SHA-256。每份列表使用按键排序、保留非 ASCII 字符、无额外空格的紧凑 JSON，末尾加一个 LF 后按 UTF-8 编码。摘要为小写十六进制。

静态测试检查登记格式与内部一致性，不启动样例程序。
