# 源码模式比约定多接受哪些分支

`text_acceptance` 的 `actual.kind="source-pattern"` 将选中位置到达的每个字符串当作一个整词模式。它将整组可接受的词与参考模式比较，不需要调用方提供一批待匹配单词。

```python
from jstring import Inspector, Request

text = '''def paint(day):
    ink = "[a-z]+" if day else "[a-z]{2,4}"
    draw(ink)
'''
pos = text.encode().rindex(b"ink")
contract = dict(actual=dict(kind="source-pattern"),
                expected=dict(kind="counted", pattern="[a-z]{2,6}"),
                relation="excess")
q = Request("Page.py", pos, pos+3, "text_acceptance", contract)
answer = Inspector({"Page.py":text}).decide(q).answer["facts"]["text_acceptance"]
assert answer["excessRows"] == [1] and answer["missingRows"] == [0]
```

选中的是实参读取。分支 1 允许长度 1 的词，分支 0 会少收长度 5 的词。`languages` 按实际模式分组，保留行号和两个方向最短差异的 Unicode 标量长度。长度 0 对应空词，`null` 表示该方向差集为空。`relation` 可以选择 `excess`（多收）、`missing`（少收）、`different`（任一差异），`disputed` 汇总所选方向的分支。对同一模式，两个方向都可以有差异。

- 参考 `kind` 选择已有 `pattern` 或 `counted` 语义，实际与参考使用同一方言。支持字面量、字符类、补集、分组、选择、可选和重复。`counted` 另有计数与绝对首尾锚点。点号只排除 LF。不给宿主库的查找模式、选项、回溯引用或前后断言推定含义。
- 源码可经分支、局部变量、已支持的拼接和助手产生模式。SQL 选择 CASE 并显式设 `nulls`。对 PR 可用现有的 `--facts text_acceptance --queue text-acceptance`。只有完整负例、方向与行证据相符时才可依该契约延后检视。模式内容和差异词均不加入结论。
- 对两个 Thompson 自动机取可达状态集合的积。Unicode 范围按端点、端点后继与换行切分，排除代理区间。广度优先遍历，任一方向首次出现接受差异的深度就是最短长度。只有遍历完整个可达积才能回答该方向不存在差异。单模式至多 128 个字符、每对至多 4,096 个积状态，跨模式共享工作预算。无到达、未支持、预算耗尽都不会产生已证的空差集。

## [预登记](pattern_delta_plan.md) · [手写集合标签](pattern_canvas.py) · [原始记录](results/pattern_delta/)

20 组课堂分支展开至 11 种语法，共 220 项。两端 88 个多收、88 个无多收与手标相符，同时核验反向差集。44 个保护项保持未知。宽语法规则命中 2,180 处，1,960 处没有标注。检视保留 2,092 处。只在所述整词条件下登记 [CWE-625](https://cwe.mitre.org/data/definitions/625.html) 的局部证据。

[初始冻结](https://github.com/OuYang-HX/source-flow/commit/2c22977a3d49dd2ff68234ed7e50a2375168ac59) 的通用表格要求每种语言共用一份契约，实际参考模式随题变化。初始采集完成后保留 `capture.json`，只改报告汇总器，改为逐题列出契约。`checks.json` 标记 `reportOnly`。回归检查固定题目、定位规则、原始答复、评分、引擎以及其他依赖脚本相同。可运行 `python -m evaluation.quality.pattern_delta_study` 离线核对。
