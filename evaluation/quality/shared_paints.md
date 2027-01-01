# 交出的色板是否仍与原色板共享？

每张题卡指定局部变量 `palette`。在调用 `show(view)` 或执行 `return view` 的位置，比较此时两个名字指向的可变数组。Go 使用切片，按共享的底层存储判断。所有题卡只供静态阅读。

| 手标关系 | 含义 | 结果 |
| --- | --- | --- |
| same | 外层是同一份数组 | present |
| nested | 外层独立，仍共享至少一行 | present |
| separate | 外层和所有可变行都分离，数字可以相等 | absent |
| None | 题面不足以确定共享情况 | unknown |

校准题只用一维数组。direct 和 through-tray 分别直接复制引用和经托盘转交。fresh-paint 另配同色数组。new-palette 先让 view 保存原引用，再把 palette 重新绑定到新数组。borrowed-view 和 borrowed-palette 分别用未给出定义的绘画函数取得 view 或改写 palette。

留出题显式新建二维外层。saved-row 留下一行，inserted-row 后来换入共享行。separate-rows 使用独立的同色行，replaced-row 替换了唯一共享行。uncertain-row 的 slot 在 0 和 1 中任选，写入 0 会移除唯一共享行，写入 1 则保留。borrowed-row 无法确定借来的行是否与原行相同。

`originStart` 和 `originEnd` 只选中 palette 首次声明的标识符。`start` 和 `end` 选中完整调用或返回语句。调用排除分号，返回语句包含源码中实际写出的分号。两处均采用 UTF-8 左闭右开字节区间。

七种语言各有调用和返回两种观察方式，每种方式的校准组和留出组各有两张 present、两张 absent 和两张 unknown，共 168 张。

## 0.126 验证

[使用方式和边界](../../docs/object-sharing.zh.md)。指定局部是需隔离的可变对象，指定实参或返回位置被要求转交独立副本。CWE-374 与 375 分别只覆盖这两个附加条件下的存储共享事实。

| 观察位置 | ast-grep 候选 | 指定角色 | 常规一致 | 保护未知 | 未标注保留 | 最终保留 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [实参](results/shared_paints/argument.yml) | 105 | 84 | 56 | 28 | 21 | 77 |
| [返回](results/shared_paints/return.yml) | 84 | 84 | 56 | 28 | 0 | 56 |

两组各含七种语法，校准和留出各 14 正、14 反、14 保护，正例全部保留，反例全部推迟。合计按 189 处保留 133 处，降幅 29.6%。未分配角色的位置直接保留。保护题与未标注项不参与误报漏报评分。等量配平的合成题无法估计自然 PR 的命中率。

Linux 单次实参和返回定位分别为 73.84 和 64.47 ms，求解 67.85 和 33.80 ms，队列生成 11.82 和 3.93 ms。实参先执行，包括首次加载。普通上下文共 106,630 字节，队列 100,187 字节，跳过空页后 81,763 字节。用 `python -m evaluation.quality.shared_paints_study` 检查归档，增加 `--capture 新目录` 可重测。
