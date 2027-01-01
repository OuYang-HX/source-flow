# 绘画课的草稿板

老师让同学们在 `sketch(x, y, z)` 里把三种颜色依次放入草稿板。第 0 格的 x 只供个人练习，y 和 z 可以公开。展示前要擦掉第 0 格的个人颜色。题卡问最后一次 `exhibit` 展示的颜色是否仍用到 x，包括提前抄到纸上的颜色。展示函数留空，所有片段仅供静态阅读。

模型 `redact` 的 `inputMask` 和 `outputMask` 均为 1。展示值用到 x 标为 present，确认未用到 x 标为 absent。`dependencies` 的唯一元素合并展示值依赖的全部输入位，x、y、z 分别占 1、2、4，常量记 0。保护题统一标为 unknown，依赖记为 None。

| 分组 | 题卡 | 手标依据 | 依赖 |
| --- | --- | --- | --- |
| calibration | next-cell | 擦掉的是第 1 格，第 0 格仍是 x | [1] |
| calibration | old-copy | 擦除前已抄下 x | [1] |
| calibration | blank | 第 0 格改为常量 0 | [0] |
| calibration | shared-pad | other 指向原板，写入 y | [2] |
| calibration | moving-mark | 写入位置取决于 y | None |
| calibration | borrowed-pad | 把原板的别名交给外部函数 | None |
| heldout | second-pad | other 是新板，原板仍保留 x | [1] |
| heldout | restored-tint | 擦除后通过别名写回 x 与 z 的混色 | [5] |
| heldout | new-copy | 改为 z 后才抄写 | [4] |
| heldout | mixed-wash | 通过别名写入 y 与 z 的混色 | [6] |
| heldout | moving-sample | 取色位置取决于 z | None |
| heldout | borrowed-color | 写入外部函数返回的未知颜色 | None |

每张题卡分别用 Java、Python、JavaScript、TypeScript、TSX、ArkTS 表达，共 72 份。首行注明语言。`[start, end)` 是最后一次展示调用的 UTF-8 字节区间，包含括号，排除分号和换行。
