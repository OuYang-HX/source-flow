# C、C++ 和 Rust 的直接文字实参

0.158 的 `argument_sources` 在 `returns=text` 下接受只读文字的顺序复制和同文件直接转交。接收函数也必须能绑定，并具有受支持的形参。无需加载头文件、工具链或目标项目的运行环境。

```c
void draw(const char *caption) {}
const char *label(const char *source) {
    const char *local = source;
    return local;
}
void paint(const char *tone) { draw(label(tone)); }
void sketch(void) { paint("clay"); }
```

选中 `label(tone)` 整个实参。作用域为函数时，数据来源停在 `tone`。使用[快照和按名查找](../../docs/caller-components.zh.md)时可以回到 `sketch` 的文字。每次调用分别绑定实参，即使复用了相同的辅助函数源码。支持[两版文字比较](../../docs/review-queue.zh.md)。

- 限定为普通函数组成的文件，C 和 C++ 采用 `const char *`，Rust 采用 `&str`。允许一次初始化的局部副本、括号、普通无转义双引号文字、已验证的直接返回。Rust 省略返回生命周期时只接受一个引用输入。按普通 UTF-8 文字和符合声明的源程序解释。
- 只读声明通过专用的语法与绑定检查。通用指针、宏、预处理、未知调用、重写、控制分支、间接存取、重载、隐式转换和未验证的声明留给复核。不会根据调用者的名字猜测结果。文件最多 256 KiB、8192 个语法节点，每个函数最多 32 条初始化，且与全部调用链共享工作量、深度和证据预算。
- 该模型检查的是写在源码中的组成关系。无法据此推断外部控制、运行时可达性或对象生命周期。

## 复用一次定位

[先验题卡](native_caption_cases.py) · [固定采集器](native_caption_study.py) · [原始记录](results/native_caption) · [原有 C 语句上下文选区](native_ribbons_correction.md)

`d8d6ecfe` 冻结两组各 36 个实参，0.157 和 0.158 使用相同选项、命中和评分。正类为应送审的常规题，每组另有 12 个保护位置。答对要求来源及一致性都符合。

| 分区 | 常规答对 | 常规未知 | 原 TP / FP / FN / TN | 新 TP / FP / FN / TN | 保护留审 | 标注送审 |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| 校准 | 0 → 24 | 24 → 0 | 12 / 12 / 0 / 0 | 12 / 0 / 0 / 12 | 12 / 12 | 36 → 24 |
| 留出 | 0 → 24 | 24 → 0 | 12 / 12 / 0 / 0 | 12 / 0 / 0 / 12 | 12 / 12 | 36 → 24 |

183 个候选中还有 111 个没有标注，全部保留则整批 183 → 159。标注简报非空字节合计 74,158 → 51,409。Linux 单轮含首次使用，定位 24.5 ms，72 次独立分析 50.4 → 77.1 ms，简报 8.4 → 9.2 ms。人工问题只衡量上述程序分析能力，不增加 CWE 计分。

在仓库根目录运行 `python -m evaluation.quality.native_caption_study` 可离线复核两版答案。
