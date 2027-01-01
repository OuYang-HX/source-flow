# 惰性绘图的实参选择题

每个记录是一份独立源码，按单文件判断。只追溯调用处唯一位置实参写出的依赖。范围为 UTF-8 字节半开区间 `[start, end)`，包含整个表达式。函数体仅提供静态分析上下文，不运行样例，不判断风险或绘图成本。未知读取函数刻意没有定义。

题面和标签独立预设。若沿源码中已写出的全部直接调用与定义只能追到固定字面量，且没有值选择，标为 `defer`。无已知调用者的形参视为开放输入。有不同可能值、开放输入或无法确认来源时标为 `keep`。

| 分区 | 题族 | 依据 | 标签 |
| --- | --- | --- | --- |
| calibration | alias | 局部变量只由一个字面量初始化 | defer |
| calibration | single_caller | 只有一个直接调用者，传入常量 | defer |
| calibration | distinct_callers | 两个直接调用者分别传入不同常量 | keep |
| calibration | unknown_result | 未定义函数的返回值，保护题 | keep |
| heldout | fixed_sum | 两个固定字面量相加 | defer |
| heldout | open_sum | 加法的一侧为开放形参 | keep |
| heldout | branch | 条件成立时将初值改为另一字面量 | keep |
| heldout | dynamic_index | 数组内容和索引均未知，保护题 | keep |

首次观测前按以下题族追加 80 题，保留前 80 题的顺序、题面和标签。

| 分区 | 题族 | 依据 | 标签 |
| --- | --- | --- | --- |
| calibration | literal | 直接传入字面量 | defer |
| calibration | open_parameter | 直接传入开放形参 | keep |
| calibration | open_caller | 唯一调用者传入自己的开放形参 | keep |
| calibration | unknown_caller_input | 唯一调用者传入未定义函数的结果，保护题 | keep |
| heldout | fixed_helper | 辅助函数只返回一个字面量 | defer |
| heldout | fixed_relay | 字面量经两层传递后乘以固定整数 | defer |
| heldout | open_relay | 开放形参经两层传递后乘以固定整数 | keep |
| heldout | unknown_helper | 辅助函数返回未定义函数的结果，保护题 | keep |

共 10 种语法、160 题。每个分区 80 题，每种语法在每个分区都有三道常规 defer、三道常规 keep 和两道保护 keep。只用 calibration 校准，冻结策略后再对 heldout 计分。各分区和保护题分别报告，禁止依据结果改题、移动分区或调整标签。
