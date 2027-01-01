# 字面替换后的实际文本

`transforms` 设为 `literal`，在 `text_structure`、`text_shape`、文本类 `input_influence` 或 `argument_sources` 的 `composed-text` 模式中开启。可叠加 `helpers` 的 `locals`。默认关闭。只读取源码。

例如一个画签有白天和夜晚两种配色。把 `a:x:b` 的 `x` 删掉会拼出分栏符，删去 `a:x` 的 `x` 则不会。让 [PR 检视](../../docs/pr-guide.zh.md) 选择最终绘图调用的文本实参，使用 `text_structure`、`--queue text-structure` 和下面的约定。再用 `input_influence` 的 `model=structure`、`check=separator` 和 `mask=1` 可以询问第一个布尔输入是否改变观察结果。

```json
{"model":"separator","token":"::","quote":"'","escape":"^","transforms":"literal"}
```

每个输入组合都保留自己的接收者、搜索串、替换串和辅助函数局部环境。仅在同一组合上求交。预算按表达式、交集和文本长度计，最大 1,024 个字符，累计拼接与变换不超过 65,536 个字符，先检查输出长度再分配。证据记录变换位置。运行库行为以标准字符串原语为前提。

| 语法 | 支持子集 |
| --- | --- |
| Java | [String.replace](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html#replace(java.lang.CharSequence,java.lang.CharSequence)) 两个字符串，全部替换 |
| JS、TS、TSX、ArkTS | [普通字符串的 replace 与 replaceAll](https://tc39.es/ecma262/multipage/text-processing.html#sec-string.prototype.replace)，分别替换首次与全部。假定该环境实现所选方法 |
| Python | [str.replace](https://docs.python.org/3/library/stdtypes.html#str.replace)，可选第三个位置常量 |
| Go | [strings.Replace 和 ReplaceAll](https://pkg.go.dev/strings#Replace)，核对标准包导入和局部绑定 |

拒绝空搜索串、正则、JS 替换模板、非字符串、动态次数、未解析调用。次数只接受五位以内无前导零的非负十进制数。超预算或有未解路径时，队列保留该项。

## 可复核的范围

[独立手标样例](replace_cases.md) 与 [评分器](text_panel.py) 先冻结，扫描使用 [同一份选择器](results/replace/calls.yml)。初次接入时审查入口拒绝新选项，未得到分数。补齐入口后完成首轮观测。随后补齐能力示例，复跑时原始回答、分数、选择器和登记均相同。180 个调用和实参的字节位置均命中，候选没有额外位置。校准和留出各 90 题，各有 30 正、30 负、30 保护。两组都保留全部正例和保护题，排除全部负例。完整队列 180 → 120，保护题均为未知。120 个常规答案核对具体行号、输入影响和选中位置。

| 条件事实 | 语法数 | 常规正确 | 保护保留 |
| --- | ---: | ---: | ---: |
| 182 删除后形成标记 | 7 | 56 / 56 | 28 / 28 |
| 793 只替换第一处 | 6 | 48 / 48 | 24 / 24 |
| 794 限次替换后残留 | 2 | 16 / 16 | 8 / 8 |

仅对这份画签协议的条件事实计分，不外推应用安全性或上位编号。Linux 单轮定位 80.1 ms，审查 194.6 ms，原始页面和队列页面生成各 6.4、30.0 ms。包含空页面时字节数从 115,817 降至 108,861。各阶段口径见 [采集器](question_panel.py)，没有测量真实仓库吞吐。

使用 `python -m evaluation.quality.replace_study` 离线重算[归档](results/replace/checks.json)。重新观察使用 `--capture` 和空闲的新目录，保留旧归档。
