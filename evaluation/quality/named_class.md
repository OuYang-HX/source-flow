# 局部名字与模板实例的来源

[继承图](class_chart.md)和[虚析构](virtual_class.md)的同一组问题现可处理 C++ 单层命名空间、前向声明、少量类型别名和单类型参数模板。只读本文件。先在当前命名空间查找，然后查全局。遇到局部未完成的声明就停止。前向声明只有在同一作用域找到唯一后续完整定义时才链接。以 `site` 表示用户选择，以 `classes[selection].declaration` 表示实际定义。两者不一定相同。

`template<class P> struct Tile : P {};` 还需要实例依据。`using Gray = Tile<Shape>;` 只建立别名，出现同文件完整对象声明 `Gray tile;` 后才能将 `P` 绑定到先前完整的 `Shape`。记录实参对应的类编号、依赖参数的基类槽、对象及可选别名位置。假定只有本文件中完整对象声明提供实例，所有实例参数一致，无外部声明、特化和隐式实例化。若有多个实参、仅有别名、找不到基类、依赖外部作用域或超过 128 个声明，保留未决。没有模板或命名空间的普通声明仍走原图路径。

## 固定输入的新旧版对照

[独立题目与评分](named_class_plan.md)按精确位置发问。两个系统同版答案和报告摘要一致。校准与留出各 6 个常规位置，在 0.187 均未知。0.188 每组各判对 3 阳 3 阴，另 3 个保护位置均未知。合计误留由 6 降至 0，漏留 0。旧 170 个位置的完整报告摘要逐组不变。

| 系统 | 原 170 个位置，毫秒 | 新 18 个位置，毫秒 |
| --- | ---: | ---: |
| [Linux 旧](results/named_class/linux-before.json) → [新](results/named_class/linux-after.json) | 71.0 → 68.6 | 2.33 → 4.35 |
| [Windows 旧](results/named_class/windows-before.json) → [新](results/named_class/windows-after.json) | 129.7 → 122.0 | 3.91 → 6.96 |

每组为一次检视与队列求和，使用预选位置。新问题从提前停止变为完整计算，存在额外开销。旧组耗时差异可能来自噪声。`python -m unittest tests.test_named_class_study` 可重放结果。

## 公共声明回放

沿用[原输入、断言及掩码](class_hierarchy_plan.md)。[新结果](results/virtual_classes_public/bound.json)中整文件与[旧结果](results/virtual_classes_public/flat.json)相同，37 条声明全部受解析错误影响，28 个有标注位置全部留审。分区时，24 条警告中从 16 条相符增加到 18 条，余下 6 条宏相关位置仍未决。4 条明确禁止的诊断从未决变为相符，均从该队列移出。未漏留警告，原先已判定的每一行均未改变。9 条未标注仍不计精度。该外部回放可见，不独立计入 CWE。
