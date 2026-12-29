# 字符串求值回归评测

从仓库根目录运行以下命令。默认使用 [人工标注清单](manifest.json) 和仓库中保存的 ast-grep 记录，无需安装 ast-grep、构建项目或连接数据库。

```sh
uv run --no-sync python evaluate.py
uv run --no-sync python -m unittest tests.test_evaluation -q
```

三组界面文案样例有 7、14、16 处捕获，覆盖 11 种语言或语法模式。预期为 23 个单一值、5 组有限候选和 9 个未知。未知有时是应当保留的答案。例如，传入包装函数的参数只有在运行时才能确定。评测不会根据运行结果重写预期。

此集合是合成回归样例。全部通过只能说明这些样例符合预期，不能据此估算其他项目的准确率或误报率。`bench.py` 单独测量性能。

## 带标签的 Java 教学样例

[Juliet CWE-369 和 CWE-476 配对评测](cwe/README.md)有独立的数据集、两组 ast-grep 规则和方法级评分。用 `python -m evaluation.cwe --help` 查看入口。该实验不改变文案评测的样例和分母。

## 分支及投影配对

```sh
uv run --no-sync python evaluate.py --manifest evaluation/paired/manifest.json
```

[独立专项清单](paired/manifest.json) 有 25 例。前 8 例检查两组配对，接下来 8 例检查三组配对，再用 8 例检查完整组合。最后一例检查不同分支共用同一前缀。每组覆盖 Java、JS、TS、ArkTS、C++、Go、Python 和 SQL，最后一例使用 Java。25 例均应为有限候选，且要逐条核对完整集合。专项评测独立于默认 37 例，避免改变旧指标的分母。

## 结果和退出码

标准输出是一个 JSON 对象。`overall` 给出汇总，`by_language` 使用规范化语言名称分组。`issues` 报告从 1 开始的组序号 `suite`、标注序号 `case` 和错误类别。没有对应标注的额外记录只有组序号。报告不输出源码、路径、候选字符串或求值原因。

| 字段 | 口径 |
|---|---|
| `total` | 人工标注数量，包含未在命中记录中找到的标注 |
| `kind_matches` | 分类一致的数量。单一值、有限候选和未知分别计为三种分类 |
| `exact`、`exact_rate` | 分类和完整候选集合都一致的数量及其占 `total` 的比例。忽略候选顺序，严格比较每个字符串，未知只匹配未知 |
| `constant`、`finite`、`unknown` | 在有标注且有记录的表达式中，实际得到三种结果的数量 |
| `unknown_rate` | `unknown / (total - missing)`。分母为零的比例输出 `null` |
| `wrong_constant` | 实际给出单一值、但不符合人工标注的数量。包括标注为未知或有限候选的情况 |
| `missing`、`unexpected` | 有标注无匹配记录、有匹配记录无标注的数量。两者都使评测失败 |

退出码 `0` 表示逐项匹配。`1` 表示分类或候选值不符、缺项或多项。`2` 表示输入无效，例如缺文件、解析失败、坐标过期、同一位置重复或 JSON 不合法。无效输入不能以 `unknown` 抵消。

## 评测自己的脱敏样例

在本地准备一个小目录，将下列两行以 UTF-8、LF 换行保存为 `panel.py`。

```python
caption("home")
caption(name)
```

在同一目录新建 `labels.json`。以下模式直接查询人工标注的位置。

```json
{
  "suites": [
    {
      "sources": ["panel.py"],
      "expected": {
        "panel.py@8:14": ["home"],
        "panel.py@24:28": null
      }
    }
  ]
}
```

运行时将示例路径替换为自己的清单位置。建议将自有样例放在仓库之外。

```sh
uv run --no-sync python evaluate.py --manifest /path/to/labels.json
```

- 可选的 `root` 相对于清单文件所在目录，默认是该目录本身。每组独立建立快照。`sources` 明确列出全部样例和依赖文件，使用相对于 `root` 的路径。不遍历目录，不根据捕获记录追加文件。
- `expected` 的键为 `文件名@起点:终点`，文件名须与 `sources` 中的名称完全一致。坐标为从零开始的 UTF-8 字节偏移，包含起点、不含终点。必须覆盖完整的表达式节点。使用 ast-grep 时读取捕获本身的 `range.byteOffset`。
- `null` 表示应保持未知。非空数组表示完整的字符串候选集合，值不可重复。`[""]` 是单个空字符串，`[]` 无效。
- 若要同时检查已有命中是否漏项，在同一组中添加 `"matches": "matches.ndjson"` 和 `"capture": "TITLE"`。输入接受 JSON 数组或 NDJSON。按 `metaVariables.single.TITLE` 提供的文件和区间查找标注，不依赖记录顺序。每组用一个捕获名，每个区间只出现一次。没有提供命中记录时只能检查清单中明确列出的位置。
- 保存记录和标注时使用同一版源码。程序会核对命中范围、捕获范围和原文。这个核对无法识别范围外的等长修改。修改源文件或依赖后，应重新检查标注。
