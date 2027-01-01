# 绘画课的副本和快照

`sketch(x, y, z)` 把个人练习色 x 和公开色 y、z 放进草稿板 a。老师要擦去个人颜色后再展示。题卡只问最后一行 `exhibit` 展示的值是否仍依赖 x。展示函数留空，所有片段仅供静态阅读。

`redact` 的两个掩码均为 1。输入 x、y、z 的位值依次为 1、2、4。唯一展示值的全部依赖写作单元素列表。含 x 为 present，确认无 x 为 absent，常量的依赖为 [0]。不支持的下标标为 unknown，依赖为 None。`[start, end)` 按 UTF-8 字节标出末次调用，包含括号，排除分号和换行。

Go 的 `[3]int` 和 Rust 的三个 i32 元素组成的数组赋值时复制全部元素。C 与 C++ 用 a 的三格逐项初始化 b。Go 另有两张题卡使用 `[]int`，此时 a、b 共用底层数组。比较 separate-pad 和 shared-pad，两题都改写 b 并展示 a，只有共享时才能擦掉原板上的 x。

| 分组 | 题卡 | 展示值的来源 | 依赖 |
| --- | --- | --- | --- |
| calibration | separate-pad | 改写副本后原板保留 x | [1] |
| calibration | early-sample | 擦除前抄下的 x | [1] |
| calibration | replace（Go 用 shared-pad） | 从第 1 格取 y 覆盖首格，Go 经共享切片写入 y | [2] |
| calibration | blank | 首格改为零 | [0] |
| calibration | chosen-cell | 写入位置由 y 决定 | None |
| calibration | chosen-color | 读取位置由 y 决定 | None |
| heldout | first-proof | 原板改写前的副本保留 x | [1] |
| heldout | restore（Go 用 shared-restore） | 从第 2 格还原 x，Go 经共享切片还原 x | [1] |
| heldout | late-sample | 改为 z 后抄下，随后改回 x 不影响快照 | [4] |
| heldout | second-proof | 副本首格已改为 y | [2] |
| heldout | moving-proof | 在副本上按 y 选择写入位置 | None |
| heldout | moving-copy | 按 y 从副本取色写回原板 | None |

每种语法 12 张，共 48 张。保护题把动态下标与 1 按位相与，确保下标在 0 和 1 之间。Rust 先转为 usize。保护题的判定依据是下标非常量。
