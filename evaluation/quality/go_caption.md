# Go 的局部文字构造器

[手标题面](go_caption_cases.py) · [两版采集](go_caption_study.py) · [完整回包](results/go_caption) · [实参追踪](../../docs/caller-components.zh.md)

0.157 在 `storage=accumulators` 下承认有限的 [Go strings.Builder](https://pkg.go.dev/strings#Builder) 用法。检查标准库路径、包别名、同包声明及局部遮蔽后，只放行函数体中单独声明的零值对象。按顺序处理 `WriteString`，读取 `String()` 的位置决定所见片段。保存后的文字可以传到另一个构造器。复制构造器本身不在约定内。

```go
package studio
import ink "strings"

func paint(hue string) {
    var draft ink.Builder
    draft.WriteString("label-")
    text := draft.String()
    draft.WriteString(hue)
    draft.WriteString(text)
    draw(draft.String())
}
```

选择最后一个 `draft.String()`，没有提供调用者时包含形参来源。`text` 仅取自第一次写入。分析只读取源码，假定程序使用标准库约定，不执行库函数、不解析构建配置。通过指针传递、用户自定义同名类型、动态方法、未知副作用或不支持的导入继续留审。

## 同一批命中

在 `54c42460` 冻结两组各 12 题。两版使用同一实参契约和表达式一致性队列，只运行一次定位。两组各 8 道常规题由全部未知变为来源及一致性均符合标注，各 4 道保护题继续未知并送审。

| 分区 | 原 TP / FP / FN / TN | 新 TP / FP / FN / TN | 标注送审 |
|---|---|---|---:|
| 校准 | 4 / 4 / 0 / 0 | 4 / 0 / 0 / 4 | 12 → 8 |
| 留出 | 4 / 4 / 0 / 0 | 4 / 0 / 0 / 4 | 12 → 8 |

送审为正类。定位 81 条，保留另外 57 条未标注的候选时，总计 81 → 73 条。标注位置的非空上下文 25,656 → 18,524 字节。Linux 单轮定位 10.7 ms，24 次独立分析 41.7 → 64.6 ms，简报 5.5 → 6.5 ms。包含首次使用开销。这些人工教学题不增加 CWE 计分。可用 `python -m evaluation.quality.go_caption_study` 离线复核。
