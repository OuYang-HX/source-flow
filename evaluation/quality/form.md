# 解码前后哪些输入被接收

对同一个源码位置用 `--facts text_acceptance --queue text-acceptance`。选择一个文本实参或完整 SQL CASE，提供两套判断。`different` 标出接受结果不同的输入，`excess` 只看多接收，`missing` 只看漏接收。示例比较同名字段最多出现三次和仅出现一次。

```json
{
  "actual": {"kind":"form","mode":"fields","fields":[{"name":"hue","minimum":1,"maximum":3}],"extra":"reject"},
  "expected": {"kind":"form","mode":"fields","fields":[{"name":"hue","minimum":1,"maximum":1}],"extra":"reject"},
  "relation":"different"
}
```

`hue=red&hu%65=blue` 解码后两个名字都是 `hue`，只有第一侧接收。`hue=red%26hue%3Dblue` 仍是一对。先按原始 `&` 切分、忽略空段，再按首个 `=` 切分，原始加号替换为空格，再解码百分号及 UTF-8。`%2B` 会得到加号。输入是 [WHATWG 表单正文](https://url.spec.whatwg.org/#concept-urlencoded-parser)，没有 URL 前缀处理。错误 UTF-8 用替代字符，非十六进制的百分号保留。

- `{"kind":"form","mode":"pairs","pairs":[["hue","red"],["hue","blue"]]}` 比较完整、有序、可重复的键值对。两边都是表单时，同一段文字只解析一次。正文限 4096 个字符、128 对，字段策略最多 32 个名字，超过分析预算保留。
- 在 `rewrite.steps` 里放 `{"op":"percent-decode","mode":"component"}` 可做一次[百分号解码](https://url.spec.whatwg.org/#percent-decode)。加号原样保留，改用 `form` 时按字段处理。可与普通替换、规范化及最终匹配组合。允许最多四步，顺序由调用方明确给定。
- 报告保留分歧行和策略标识，模型摘要省略原文、名字和值。仅说明两种给定策略的差异，不推测被检视项目实际采用的框架和运行配置。

## [预登记](form_plan.md)和结果

两端对 48 道课堂题、11 种语法的 528 个选点结果一致。440 个常规判断和分歧行与手标相符，校准和留出各 132 正、88 负、44 个保护项。队列误报 176 → 0，漏报 0 → 0。88 个未知及 80 个未标注候选保留，合计 608 → 432。选点非空上下文 393086 → 294274 字节。单次 Linux 和 Windows 求解耗时约 424 和 921 毫秒，生成队列上下文约 38 和 80 毫秒，均不含定位。这些是 CWE-174、177、235、236 的条件练习。

[WPT 表单原题](https://github.com/web-platform-tests/wpt/blob/b0099c748bac89b857e77ba9e132123b7db61693/url/urlencoded-parser.any.js)共 35 个输入、44 对输出。每种语法均输入全部原题，另接一个追加字段的负对照。两端均有 384/385 组正负对照通过，错误接收和错误拒绝各 0，1 组未决。原始 U+FEFF 出现在 Go 源文件中部，[Go 规范](https://go.dev/ref/spec#Source_code_representation)允许实现拒绝此字符，保留原题及未知结果。两端源码求解约 267 和 429 毫秒。该组直接选位置，不经过 ast-grep 或队列。它检验的是源码承载及有序字段对，没有运行 WPT 脚本或测试浏览器。

运行 `python -m evaluation.quality.form_study --capture NEW` 和 `python -m evaluation.quality.public_form PATH` 分别采集两组。若需核对公开对照，使用预登记链接的原始数据文件。
