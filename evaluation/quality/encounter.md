# Java 增强 for 中的引用身份

在 `object_paths` 中传入 `{"scope":"iteration"}`，观察一个顶层增强 for 后的语句。前缀须能在已知输入下完整解释，数据来自当前函数的局部对象数组、列表或集合。使用时保留具体实现类型，如两条路径分别选择 ArrayList 和 LinkedList，逐条路径记录实际类型。

- 数组和 [List](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/List.html) 保持元素顺序和重复项。[LinkedHashSet](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/LinkedHashSet.html) 按首次插入去重。[HashSet](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/HashSet.html) 按对象身份去重后枚举所有顺序。后一种处理覆盖规范允许的顺序，可能包含某个具体运行库永远不会出现的排列。
- 每种顺序从同一堆快照开始。[增强 for](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.14.2) 允许局部引用更新、受限条件、break 和 continue。空容器不进入循环。`--include-values` 可查看逐路径的 `visited`、`objects` 和 `container`。
- 集合需要确认标准类型及元素的默认相等性和散列。迭代中调用函数、变更容器、来源不明或自定义相等性均留审。无序集合最多 4 个不同对象，有序序列最多 32 项，布尔输入与顺序合计最多 64 条路径。方法不超过 1536 个节点，超限整次返回未知。

## 冻结回放

[预先登记](encounter_plan.md)（`0a0991f`）的两组手写题各有 9 道答对、4 道保护题留审。公开 PointerBench 仍按 45 个文件中原有 33 个位置、74 对引用评分。

| 模式 | 相同一致 | 分离一致 | 分歧 | 未知 |
| --- | ---: | ---: | ---: | ---: |
| 0.143 合并 | 24 | 38 | 0 | 12 |
| 仅遍历 | 0 | 1 | 1 | 72 |
| 加入遍历 | 24 | 39 | 1 | 10 |

新增的两项判断都来自 [Set1](https://github.com/secure-software-engineering/PointerBench/blob/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01/src/collections/Set1.java)。循环在第一项退出，`c` 与集合本身分离。`c` 可能与 `b` 相同，原标签要求分离，按冻结标准计入一次错误。对已赋空值的引用保留未知。之前答对的 62 对保持一致。

在 Linux 上对[首次实现](results/encounter/initial/checks.json)和[加入混合类型记录、无循环快速返回后的实现](results/encounter/checks.json)各回放一次。26 题累计查询分别用时 79.3 和 78.7 ms，33 个公开位置分别用时 24.8 和 11.1 ms。两次评分相同。单次耗时仅供定位开销，未做吞吐量推断。运行 `python -m evaluation.quality.encounter_study` 可离线重新评分。手写题和公开题均做回归使用，本组不增加 CWE 覆盖。
