# Java 局部引用与实例读写

0.127 延用 `argument_dependency` 和 `argument_policy` 的 `storage:"fields", writes:"local"`。可以追踪同文件普通记录字段之间的引用。构造、重定向、保存到局部以及替换时保留对象身份。通过别名对同一个对象写入时以程序顺序为准。只对单个确定对象的字段做覆盖。标量的分支合并逻辑保持原样，引用本身在分支里改写时暂不判定。

例如下列场景中，最后交给 draw 的颜色来自原画笔。把架子上的画笔换成另一支并不会改变手中那支。

```java
class Brush { int color; }
class Shelf { Brush brush; Shelf(Brush b) { brush = b; } }
class Studio {
    static void sketch(int ink, int paper) {
        Brush a = new Brush();
        a.color = ink;
        Shelf rack = new Shelf(a);
        Brush held = rack.brush;
        rack.brush = new Brush();
        rack.brush.color = paper;
        draw(held.color);
    }
}
```

同时支持只返回一个标量字段或将唯一参数直接赋给该字段的实例方法。检查方法体和本次分配，不按方法名猜测。辅助方法可以转调这样的写入方法，先代入调用方的实参再顺序回放。静态类输入仅在显式选用 `inputs:"parameters-and-fields"` 且能确认值稳定时生效。`receiverLinks`、`valueWrites` 和 `getter` 记录声明、实例和读写位置，队列核对引用链的连续性、来源位置和证据数量。

边界包括最多 8 层成员路径、16 次局部分配、32 个访问方法和 256 处写入或路径证据。未知接收者、继承、重载、任意副作用、空引用、无法确认的转交继续待审。只对真实到达的普通读写给出结构来源。

## 公开教学题复核

沿用 [IFSpec 字段题的声明、11 个标注位置与聚合规则](if_presence.md)，仅重算两种存储模型。公开旧题参与过缺口分析，属于回归集。10 题有 9 题校准、1 道留出负例。以下均以题为分母，正例在未知时也保留。

| 相同的观察契约 | 待审 | 正例保留 | 正例中未知 | 误留负例 | 负例中未知 | 确定判正的负例 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.123 | 8 | 4 | 2 | 4 | 2 | 2 |
| [0.127](results/if_record_calls/checks.json) | 6 | 4 | 0 | 2 | 0 | 2 |

两个新确定的负例都来自校准组。仍有两个负例存在结构依赖，不足以判断可见值是否真的不同。3 处受控调用均保留。4 个未分配角色的语法候选不计入 10 题。单轮 Linux 先字段后索引耗时为 76.34 / 3.15 ms，共享视图和首次加载成本。

另在[原有 22 道返回值题](if_defaults.md)复核，19 题有唯一位置。与上次一样，[合并口径](results/if_record_returns/checks.json)保留 16 题，9 个正例保留，7 个负例误留，10 个未知。旧有限求值和新结构路径仍有 1 个相反判定，按冻结顺序保留原判。单轮字段和辅助写入分别 103.16 / 47.57 ms，无性能增益主张。

使用 `python -m evaluation.quality.if_presence --verify evaluation/quality/results/if_record_calls` 和 `python -m evaluation.quality.if_writes --verify evaluation/quality/results/if_record_returns` 离线重算。
