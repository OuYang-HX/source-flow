# 在接收策略之前还原源码字面量

`text_acceptance` 可显式添加 `"literals":"common"`。先还原源码的双引号字面量，再沿原有赋值、分支和拼接取得到达的文本，最后比较两套策略。原始字符、反斜杠转义、接收端百分号解码属于不同阶段。

```python
def paint(day):
    ink = "blue" if day else "\u0025" + "62lue"
    draw(ink)
```

选最后一个 `ink`，用如下契约比较。

```json
{
  "literals":"common",
  "actual":{"kind":"rewrite","steps":[{"op":"percent-decode","mode":"component"}],"test":{"kind":"allow","case":"exact","words":["blue"]}},
  "expected":{"kind":"allow","case":"exact","words":["blue"]},
  "relation":"different"
}
```

夜间分支先产生 `%62lue`。再经过一次百分号解码才是 `blue`，因此只有夜间分支产生分歧。两种字面量选项的缓存隔离，缺乏依据时保留。选项复用[有限转义语法](../../jstring/text_spelling.py)，只支持各语言的简单转义子集。六种语法支持非代理区 `\uXXXX`，Java 不启用 Unicode 预处理，SQL 仍沿用 CASE 的解析策略。

## [补充登记](form_spelling_plan.md)与实测

把 [WPT 表单数据](form.md)的 35 条原题在六种语法中的每个字符都写成转义，含 ASCII 字母和百分号。两端默认均为 6 组正确、204 组未决。打开选项后 210 组均正确，追加字段的负对照无误接收，默认完整答案摘要保持一致。新旧两组都用同一套适配器，原文对照的 384/385 结果不变。数量只表示迁移执行次数，不能叠加成更多独立样本。

单次采集时，Linux 上旧默认、新默认、开选项分别为 170、166、146 毫秒，Windows 为 380、371、307 毫秒。计时含构建 Inspector 及直接求解，不含定位、生成源码和验收，不据此推断一般性能。`python -m evaluation.quality.form_spelling` 可核对两端观察，`--input PATH` 使用相同公开文件重新采集。
