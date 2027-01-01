# 比较选中位置的两套文字接受条件

[登记与分母](word_policies_plan.md) · [题卡](word_policy_cards.py) · [评分](word_policies_study.py) · [完整记录](results/word_policies/checks.json)

`text_acceptance` 在指定的完整实参或 SQL CASE 上查询。调用者提供当前和预期的两套条件。工具只对能到达该位置的求值结果做比较。条件来自显式契约，源码中的外部服务、实际接受策略或目标语言的正则引擎行为需要另行确认。

```python
from jstring import Inspector, Request

src = b"""def paint(day):
    ink = "Ochre" if day else "dusk"
    draw(ink)
"""
pos = src.rindex(b"ink")
opts = dict(actual=dict(kind="allow", case="ascii", words=["ochre"]),
            expected=dict(kind="pattern", pattern="dusk"), relation="different")
q = Request("Paint.py", pos, pos+3, "text_acceptance", opts)
answer = Inspector({"Paint.py":src}).decide(q).to_dict()
```

`actualRows=[1]` 表示在 day 为真时实际条件接受。`expectedRows=[0]` 表示预期条件只在 day 为假时接受。`relation` 取 `different` 时两行都有差异，`excess` 只取多接收的第 1 行，`missing` 只取少接收的第 0 行。

- `allow` 和 `deny` 分别表示允许和拒绝名单。1 至 32 项，每项最多 128 个 Unicode 标量，`case` 可为 `exact` 或仅折叠 ASCII 大写的 `ascii`。
- `pattern` 为区分大小写的整串正则子集。支持普通字符、字符集合、范围、分组、选择、`?`、`*`、`+` 和转义元字符。点不匹配 LF。空模式只接受空串。不支持反向引用、断言或目标引擎特有语法。参考 [Russ Cox 对 Thompson NFA 的说明](https://swtch.com/~rsc/regexp/regexp1.html)，同时推进一组状态，无递归回溯。模式至多 128 个码点、16 层分组和 256 个状态。
- 十种过程语法按第一个布尔参数变化最快排列。可复用已有的 `helpers="locals"` 与 `transforms="literal"` 子集。SQL 必须指定 `nulls="possible"` 或 `"absent"`，按列首次出现顺序、最后一列变化最快处理 [CASE](case_ribbons.md)。不把未到达输入记作拒绝。
- 仅公开输入行与源码位置，不附模式、名单和推导出的文本。每个位置合计至多 4,096 行，文字及逐项开销至多 65,536，按模式长度加权至多 524,288。超限或存在未决来源时保留。契约自身非法时明确报错。
- `review --facts text_acceptance --contract '…' --format context-pages --queue text-acceptance` 使用完整实参的 `--capture X` 或单个 CASE 的 `--match`。只有对已到达输入完成核对且指定方向没有差异时才暂缓。前后版本各自检查。契约必须由调用方确认适用。

## 结果

11 种语法共享 60 组手标，共 660 项。每个分区有 275 个普通答案、55 个未知保护。两区 TP / FP / FN / TN 各从单纯定位的 165 / 110 / 0 / 0 变为 165 / 0 / 0 / 110。两套接受行和差异行全部核对。另 100 个未标注命中保留，合计队列 760 → 540。已标位置的完整简报 490,824 字节，分流后含空页 440,340，非空页 367,520。Linux 单次共用定位 201.8 ms，检视 513.4 ms，队列分页 44.5 ms。只为目录新增 5 个有条件的教学问题和 55 个格子。

## Fowler 整串匹配对照

[上游固定版本](https://github.com/rust-lang/regex/tree/fde4946d4a3cb367338a21493ec91ec7106a12b4/testdata/fowler) · [分组与评分](fowler_words.py) · [原始统计](results/fowler_words/checks.json)

345 项中排除只有局部匹配的 95 条和要求其他选项的 7 条。保留 243 条，含 226 个应当接受和 17 个应当拒绝。完整判断覆盖 155 / 243，所有已回答者与上游一致。未知 88 个中应接受 78、应拒绝 10。留出 61 项里正确接受 30、正确拒绝 1、未知 30。匹配器只测试整串关系，无法从这组结果推断语言解析、局部搜索或捕获组准确性。

执行 `python -m evaluation.quality.word_policies_study` 与 `python -m evaluation.quality.fowler_words` 离线复核。两者均支持 `--capture 新目录`，后者另加 `--fixtures 三个固定TOML文件所在目录`。
