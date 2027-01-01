# 从 Go 源码读取分层名称与多值赋值

选择 `text_acceptance`，传 `"transforms":"literal"`。在 Go 入口函数中可以沿条件和局部读写求值，也能解析同文件内满足原有约束的直接辅助返回。只观察绘图标签。输入来自用户给的源码，不读取目录，不运行 Go。

```go
package gallery
import "path"
func paint(day bool) {
    label := "rose/red"
    if day { label = "leaf/green" }
    head, tail := path.Split(label)
    label = tail + "-" + head
    draw(label)
}
```

选择 `draw` 的参数 `label`，结果只有 `red-rose/` 与 `green-leaf/`。两个分量继承同一次调用的输入行。对于 `a,b = b,a`，先读旧环境的全部右值再写入。遵循 [Go 赋值顺序](https://go.dev/ref/spec#Assignments)中适用于纯局部变量的部分。

支持 [Go path](https://pkg.go.dev/path@go1.23.6) 的 Clean、Base、Ext、Dir、Join、IsAbs、Split。只认已核实的普通导入与未被遮蔽的包名。只处理斜线分层的有限文字。与[显式假设的名称策略](album_names.md)可以分别使用。不会推断真实文件系统行为。Join 最多八项。多值赋值支持两个到八个互异的局部标识符，可一次新建或同时改写已有变量。单个多返回值表达式限 Split。混合新旧声明、下划线、重复目标、作用域不明、间接写入、类型不一致及预算耗尽均保留复核。

## 独立数据表

在实现前以 `a8302d37` 冻结[提取与评分](go_path_study.py)。只从 [Go 1.23.6 path 测试源码](https://github.com/golang/go/blob/go1.23.6/src/path/path_test.go)读取固定哈希的七张命名数据表。共 89 行，Clean 36、Split 5、Join 11、Ext 5、Base 11、Dir 13、IsAbs 8。Clean 的 36 行也用于此前的折叠对照，不重复统计为新增独立数据。既有公开数据用于核对符合性，未另作盲测。每个样例生成一段有两个输入行的绘图源码。只在选择的行、对照行、分歧行与可达性全部一致时计为答对。另复制每题并替换成同名非标准包作负向保护。没有匹配规则参与本组评分。

| 阶段 | 正确 / 错误 / 未知 | 非标准包保留 | Linux 常规 / 保护 ms | Windows 常规 / 保护 ms |
| --- | --- | --- | --- | --- |
| 0.160 | 0 / 0 / 89 | 89 | 95.5 / 28.8 | 228.4 / 71.0 |
| 标量操作 | 84 / 0 / 5 | 89 | 116.0 / 31.8 | 未测 |
| 加多值赋值 | 89 / 0 / 0 | 89 | 131.1 / 35.9 | 293.6 / 83.1 |

时间是逐个新建 Inspector 并求解的单轮累计，包含此前提前返回未知的工作。常规题 Linux 增加 35.6 ms，Windows 增加 65.2 ms。两端前后版本分别核对每题答案和报告摘要。仅说明这七张表在当前模板上的表现，不扩大 CWE 覆盖计数，也不估算真实 PR 误报率。

执行 `python -m evaluation.quality.go_path_study` 离线对照[记录](results/go_path/)。重新取数可对固定版本的原始数据文件调用 `go_path_study.run(path)`。
