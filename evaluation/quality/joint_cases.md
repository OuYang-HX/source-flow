# 绘图调用的联合余量

每张题卡选中完整的 `draw(...)`，以 UTF-8 字节记录左闭右开的范围，末尾分号不在范围内。绘图函数为空，源码仅作静态阅读。十种语法共用 36 份手标，文件首行注明语言以区分语法相同的文本。360 份源码中，每种语言、每个模型、每个分组各有两张 present、两张 absent 和两张 unknown。

没有调用者时，paint 的每个形参独立取 1 到 6 的整数。同一形参在一次绘图中的各处取值一致。若有 first 和 second，只取这两次 paint 调用给出的整组实参。辅助函数使用实际传入的值。

| 模型 | 单次调用余量 |
| --- | --- |
| index | `min(index, extent - 1 - index, extent)` |
| window | `min(start, count, extent, extent - start - count)` |
| storage | `min(count, capacity, capacity - 3 * count - 2)` |

对全部允许输入取最小余量。负值表示存在越界的画法（present），零或正值表示所有画法都合规（absent）。空条带的起点可以等于画布长度。图块每块占三单位，边框另占两单位。变量乘积和无定义的辅助调用属于保护题，手标 unknown，余量留空。

## 手算核对

下表按源码中的常规题顺序列出最小余量及一个达到该值的输入。单个数字按相关形参解释，未列形参任取。两处调用分别用 first 和 second 表示。

| 分组 | 模型 | present 甲 | present 乙 | absent 甲 | absent 乙 |
| --- | --- | --- | --- | --- | --- |
| calibration | index | −2，x=1 | −5，x=6 | 1，x=1 | 0，first |
| calibration | window | −4，y=6 | −3，x=1 | 0，x=1 | 1，x=1 |
| calibration | storage | −2，x=1 | −5，x=6 | 0，x=1 | 1，first |
| heldout | index | −8，x=6 | −3，second | 2，x=y=1 | 0，x=1 |
| heldout | window | −4，x=1 | −2，second | 0，x=6 | 1，first |
| heldout | storage | −3，x=6 | −3，second | 2，x=y=1 | 0，x=1 |

例如 shrinking-row 的右侧余量为 `2 * (5 - x) + 1 - 1 - x`，在 x=6 时降至 −8。matched-panels 两组的右侧余量都为 1，若把第二组的起点和长度配上第一组的画布长度，就会误判。
