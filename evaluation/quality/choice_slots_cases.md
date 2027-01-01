# 绘画课的条件选色

在 reply 课例中，老师指定回复格只显示 `replyTile(x, shade, z)` 的第二项。入口 `sketch(x, y, z)` 的三个整数中，只有 x 供个人练习，y 和 z 公开。输入位为 1，展示位为 2。空的展示函数只是标记，所有源码只供静态阅读。仅在这个可见回复格约定下评估 CWE-204 的条件差异。

普通题的色号都是整数常量。固定 y、z 后，只要存在一对 x 使显示色号不同，就标 present，否则标 absent。每题的 `dependencies` 是单元素列表，将所有能独立改变显示色号的形参按 x、y、z 的位值 1、2、4 合并。第一项总是传 x，不能据此判断展示结果。

| 分组 | 题名 | 选色规则 | 依赖 |
| --- | --- | --- | --- |
| calibration | sun | x 正时选 2，其余选 1 | [1] |
| calibration | leaf | y 正且 x 负时选 4，其余选 3 | [3] |
| calibration | sky | y 负时选 6，其余选 5 | [2] |
| calibration | grass | z 正时选 8，其余选 9 | [4] |
| heldout | moon | x 负时选 5，其余选 6 | [1] |
| heldout | petal | x 负且 z 正时选 8，其余选 7 | [5] |
| heldout | cloud | z 负且 y 正时选 3，其余选 2 | [6] |
| heldout | pond | z 负时选 7，其余选 6 | [4] |

`OUTCOMES` 独立手填八个色号，顺序为 xyz 的 ---、--+、-+-、-++、+--、+-+、++-、+++，符号分别表示 -1 和 +1。测试逐次翻转单个符号，对照依赖位和分类。每题每个输入最多使用一个严格符号比较，零会落入已有的假分支。grass 和 moon 的初值在两个分支都被覆盖。

保护题统一标 unknown，依赖为 None。calibration 的 borrowed-brush 使用未定义的判断函数，unsigned-tile 缺少指定入口。heldout 的 borrowed-paint 在赋值时调用未定义函数，borrowed-stencil 的内层条件调用未定义函数。

每题有十种语言写法，首行语言名区分相同语法。共 120 份源码，每种语言每组各有两题 present、两题 absent、两题 unknown。`start` 和 `end` 表示最终调用的 UTF-8 字节范围，左闭右开，包含括号，排除分号。
