# 数组复制与共享

[固定位置的求解](cell_flow.md)现在也可以处理 Go、Rust、C 和 C++ 的部分局部标量存储。对选中调用或返回使用 `argument_dependency` 的 `"storage":"indexed"`。约定普通标量运算，不推断泛型实例化、重载运算符、运行时类型、借用有效性或执行是否成功。

```go
a := [2]int{x, y}
b := a
b[0] = y
exhibit(a[0])
```

这里展示的值仍来自 x。若改为 `a := []int{x, y}`，b 对同一底层数组的修改使展示值来自 y。复制时仅复制已知位置到最后写入的映射，原表达式和写入位置继续复用。后续更新各自的记录。对照[Go 的值表示](https://go.dev/ref/spec#Representation_of_values)。

* Go 局部数组和切片支持顺序初始化，不推断追加、重切片或指针。Rust 支持[原语元素的数组](https://doc.rust-lang.org/reference/types/array.html)逐项初始化与按值复制，不推断借用、宏或自定义移动语义。
* [C](https://en.cppreference.com/w/c/language/array.html) 和 [C++](https://en.cppreference.com/w/cpp/language/array.html) 限于显式固定大小的一维 `int` 局部数组和列表初始化。可以逐格复制，不接受数组退化为指针的推断。C++ 的单实参特例只适用于最外层直线语句在进入被调函数前的读取。其他调用继续检查引用传递。
* 仅显式查询创建单独的局部绑定和指令视图。一般的标量求解不会获得数组写入权限。默认初始化只用于语言规定的剩余位置并要求确定界内。算不清位置、存在逃逸或超过预算继续复核。

## 画板擦除的补充对照

沿用 CWE-212 的[课堂移除条件](value_cells_cases.md)。首次载入完整选择器时，输入没有 ArkTS 文件，定位器未启用其语法，在扫描前失败。保留原包摘要，按实际后缀取[原样的四条规则](results/value_cells/calls.yml)并另行固定摘要。没有更改选择器内容、题卡或评分。

48 个指定调用全部命中。校准和留出各 24 项，各 8 正、8 负、8 保护。常规 32 项位置和依赖位都正确，16 个不确定项均保留，正例丢失 0，误留负例 16 → 0，待看 48 → 32。Linux 单轮定位 14.2 ms、审查 84.2 ms、普通与筛选页面生成 1.6 和 26.2 ms，含空页字节数 31,895 → 29,801。这是条件练习的单次观察。用 `python -m evaluation.quality.value_cells_study` 离线复核[归档](results/value_cells/checks.json)。
