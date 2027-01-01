# 绘画课的查询列

36 张题卡均为静态阅读的单条 PostgreSQL 查询。paints 是虚构的颜料表，入口 swatch 的 x、y、z 依序占位 1、2、4。题面约定由课堂活动决定哪些查询结果会对外使用。查询本身只选取数值，无真实记录。

| 模型 | 课堂用途 | 需保护的输入 | 选中的结果列 | 输入及输出掩码 |
| --- | --- | --- | --- | --- |
| card（CWE-201） | 卡片的两个外侧色块将发给其他同学 | x | 第一、三列 | 1，5 |
| journal（CWE-532） | 公开课堂日志仅记录中间一项 | y、z | 第二列 | 6，2 |
| redact（CWE-212） | 展示前须除去个人练习色 | x | 唯一一列 | 1，1 |

沿派生表和非递归 CTE 的列名及位置向前追溯。依次记录各选中列涉及的全部入口位，包括可公开的输入。常量记 0。任一选中列用到受保护输入即为 present，全部未用到为 absent。算术抵消保留结构依赖，例如 cancelled 的 x - x 仍含 x，zero-factor 的乘零也保留输入位。

| 分组 | 模型 | present | absent |
| --- | --- | --- | --- |
| calibration | card | outer-panels [1,4]，border-mix [6,3] | private-center [2,4]，plain-corner [0,6] |
| heldout | card | rotated-panels [4,3]，paired-trims [5,7] | turned-center [4,2]，split-border [6,0] |
| calibration | journal | middle-note [2]，mixed-note [5] | fixed-note [0]，scaled-note [1] |
| heldout | journal | layered-note [7]，renamed-note [4] | side-notes [1]，empty-note [0] |
| calibration | redact | unchanged [1]，cancelled [3] | blank [0]，public-blend [6] |
| heldout | redact | restored-color [5]，zero-factor [1] | replaced-color [4]，second-wash [2] |

renamed-note 将 y、z、x 按位置改名为 x、y、z，因此 page.y 取自原来的 z。replaced-color 的 wash.x 同样取自 z。每组还有两张保护题，opaque 和 unlisted 系列只给出无副作用的虚构调色函数名，未说明输出依赖。duplicate 系列刻意使用歧义列名，无法唯一绑定。这些题标为 unknown，依赖留为 None。

`[start, end)` 按 UTF-8 字节标记完整外层语句，包含开头的 WITH（如有），排除首尾注释和分号。
