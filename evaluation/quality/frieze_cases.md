# 整数绘图读点对照

`cases()` 按 id 升序返回 176 对单文件快照。每种语言各有 calibration 和 heldout 两个分区，每区 8 对，changed 和 equal 各 4 对。每个结构族共用一个起始快照，分别与两种修改配对。跨语言沿用相同结构族时，整族固定在同一分区。

过程语言的校准题使用一至两个局部定义，留出题使用三至四个定义，包含更长的复制链或多条依赖路径。读点只覆盖末行 return 读取的变量名。SQLite 题只含一个无表 SELECT，读点覆盖完整投影表达式，校准题至多一次加减，留出题有多次运算。

start 和 end 是 UTF-8 字节偏移，左闭右开。value 是人工标注的整数。expected 只比较两个 value。生成和测试均不执行样例。此对照仅考察所选整数结果，无法据此判断任意程序的行为等价性。

`registration()` 返回 cases、inputs、labels 三个 SHA-256 十六进制摘要。inputs 从完整记录移除 expected 和两侧 value。labels 只保留 id、expected、before、after，后两项直接取整数。三个列表均保持原顺序，JSON 键排序、无额外空格、保留 Unicode 原文，末尾追加一个 LF 后按 UTF-8 编码。
