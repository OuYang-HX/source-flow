# 绘画课的参数依赖

两堂课都从 `sketch(x, y, z)` 接收三个整数。老师事先指定哪些输入只供个人练习，哪些颜色会公开展示。每张题卡只问公开展示的颜色表达式里是否用到了个人练习的输入。展示函数留空，所有片段只供静态阅读。每个位置从左至右对应位值 1、2、4。

| 课例 | 个人输入 | 展示位置 | inputMask | outputMask |
| --- | --- | --- | --- | --- |
| card | x | `showCard` 向全班展示第一、第三色 | 1 | 5 |
| journal | y、z | `noteColor` 在班级画册里印第二色 | 6 | 2 |

`start` 和 `end` 标记展示调用的 UTF-8 字节范围，左闭右开，包含括号，排除分号。首行注明语言，区分语法相同的文本。24 张手标题卡各有十种写法，共 240 份源码。每种语言、课例和分组均有两题 present、两题 absent 和两题 unknown。

## 手标依据

按展示位置的先后顺序记录 `dependencies`。每个值合并该位置表达式中所有入口形参的位，包括公开输入。常量记 0。沿局部赋值、传参和返回表达式展开，只计数据叶子，忽略控制条件。任一展示位置用到个人输入即为 present，全部未用到则为 absent。

| 分组 | 课例 | present | absent |
| --- | --- | --- | --- |
| calibration | card | portrait [1, 4]，tinted-edge [2, 5] | hidden-center [4, 2]，plain-border [0, 6] |
| calibration | journal | color-line [2]，mixed-wash [5] | margin-dots [1]，fixed-swatch [0] |
| heldout | card | paired-shades [3, 4]，mounted-frame [6, 1] | unused-tint [2, 0]，rotated-frame [4, 2] |
| heldout | journal | two-pigments [6]，turned-page [4] | unused-dye [1]，mounted-page [1] |

例如 unused-tint 的 `shade(x, y)` 只返回第二个形参，因此第一色只使用 y。直接转交给 `mount` 时，形参 u、v、w 分别对应 z、x、y。经过 `layer(z, x, y)` 再调用 `mount(r, p, q)` 时，三者分别对应 y、z、x，所以 mounted-frame 的第一色取 y 和 z，第三色取 x。

保护题统一标为 unknown，`dependencies` 留空（None）。calibration 中 borrowed 系列直接使用未定义的调色函数，unsigned 系列缺少指定入口。heldout 中 borrowed 系列经局部变量使用未定义的结果，neighbor 系列虽有入口，展示调用所在的独立函数却没有从入口获得实参。
