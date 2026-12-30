# 追查一项课堂事实的原始证据

在仓库根目录使用下面的离线命令。它们只读取仓库的既有记录，不调用定位器或分析器，也不进入 PR 的查询路径。

```sh
python -m evaluation.quality.provenance
python -m evaluation.quality.provenance CWE-908 js
python -m evaluation.quality.provenance 834 python
python -m evaluation.quality.provenance --csv > fact-history.csv
```

[当前总表](results/easel/overview.csv)按编号和语法列出证据等级。新命令只为其中的 `fact` 增加溯源信息。单项查询保留 `catalog.lookup` 的全部内容。`factHistory` 是这格首次入表时的完整记录。没有条件事实就返回 `null`。其他级别的证据及已有的规则仍通过原字段查询。补充题保留在 `supplementalFacts`，不替换主记录，也不额外占一格。

例如 `908 js` 最早在 [badge 表](results/badge/facts.csv)第 477 条数据记录中出现，依赖[显式票据和事件约定](badge.md)。`834 python` 的主记录来自 [contexts 表](results/contexts/facts.csv)第 37 条，另有一个嵌套循环的补充问题。这两种问题的分母和条件不同，不能把新题答案填回旧题。

`python -m evaluation.quality.fact_history` 保留 0.59 的 717 格历史视图及已登记的脚本摘要。查询后续记录请使用上面的 `provenance` 命令。

## 字段

- `firstTable` 和 `study` 是从仓库根目录起算的首份统计表和说明文档。`dataRow` 从 1 开始计数，排除标题。`tableSha256` 针对原表的文件字节，便于核对所用版本。
- `positive`、`negative`、`positiveMissed`、`negativeRetained` 和 `unknown` 来自原始登记，判定范围由 `contract` 和各阶段的研究说明限定。多个问题可能复用同一段代码或同一次求解，不能直接跨组合计检出率。
- `selection` 描述相关实验如何选择位置。定位只确认可询问的源码范围，判定还要看各自的题面约定和后续分析。一个实验可以有多个共用的定位器和对照。

0.65 新增 [9 条 CWE-1091 记录](pastel.md)。累计 726 条主记录，涉及 117 个不同编号。其中 610 条含语法选择或独立对照。审查细节见 [证据表](results/pastel/facts.csv)。

0.68 新增 [6 条 CWE-1051 记录](ochre.md)。累计 732 条主记录，涉及 118 个不同编号。其中 616 条含语法选择或独立对照。审查细节见 [证据表](results/ochre/facts.csv)。

0.70 新增 [4 条记录](atlas.md)，涵盖 SQL 有序前缀、Go 局部身份和两种语法的直接调用。累计 736 条主记录，涉及 120 个不同编号。其中 620 条含语法选择或独立对照。见[证据表](results/atlas/facts.csv)。两组保护题仍有失败，未追加记录。

0.71 新增 [2 条 CWE-1104 记录](paired.md)。Java 和 Python 各由题面指定停止维护的画图组件，只核对入口能到达哪些指定组件。累计 738 条主记录，涉及 121 个不同编号，622 条含语法选择或独立对照。见[证据表](results/paired/facts.csv)。平台组有四题与登记表不符，保留[单独核对记录](results/paired/audit.json)，未追加该组。

0.73 的[独立练习](easel.md)新增 Java、Python 各两条记录。题目声明生成器所需运行时或跨平台差异清单，每条结论都基于可追溯的布尔调用路径。见 [742 条主记录](results/easel/facts.csv)，涉及 123 个不同编号，626 条含语法选择或独立对照。0.71 的原始分歧仍单列。

## 0.59 的 717 个主记录

| selection | 格 | 可复核的依据 |
|---|---:|---|
| `syntax-check` | 601 | 有 ast-grep 语法选择或独立对照。含 [初始组](README.md) 19 格和 [advanced](advanced.md) 15 格。[routes](routes.md)、[storage](storage.md)、[partitions](partitions.md)、[numeric](numeric.md)、[positions](positions.md)、[paths](paths.md)、[finite](finite.md) 和 [projections](projections.md) 多为按组对照目标。之后的 [joins](joins.md)、[totals](totals.md)、[transfers](transfers.md)、[assertions](assertions.md)、[nest](nests.md)、[palette](palettes.md)、[tiles](tiles.md)、[badge](badge.md) 和 [gouache](gouache.md) 都应查各自的分组口径 |
| `prior-check` | 8 | [batches](batches.md) 的 4 格和 [decisions](decisions.md) 的 4 格沿用早期的定位台账，没有计为一次新定位 |
| `given-position` | 88 | 位置由题面预给或从拼接结构计算。包括 [contexts](contextual.md)、[lexical](lexical.md)、[structural](structural.md)、[portable](portable.md)、[selected](selected.md) 和 [origins](origins.md)。其中 structural 的两格另做同引擎循环祖先检查 |
| `design` | 12 | [人工设计约定](architecture.md)，可能涉及整个结构或手工选择的标记 |
| `graph` | 8 | 初始组中的[依赖图统计](evidence.py)，没有据此认定逐点定位 |

这些记录涉及 116 个不同的编号。其中一个编号在其他语法还有更强的公开教学计分，按编号的汇总只计更强的等级。另有 2 条补充问题。**有定位对照的格数不能用来推算专用规则数。** 例如 [transfers](transfers.md) 即使选中语法位置，仍需调用方指定参数角色。

## 如何复核

[当前入口](provenance.py)沿用[历史脚本](fact_history.py)的校验，从最早的 [27 格](results/initial/quality13-facts.csv) 逐表检查。相邻阶段必须保留每一条已有的条件及计数，拒绝缺失、重复、回写或没有登记的阶段。导出的顺序固定为编号和语法。汇总只读 32 张历史事实表及其元数据，随历史增长。要查询单一版本的分布可以直接运行 `python -m evaluation.quality.catalog`。原始材料的可信性仍需依据所用提交和[核验记录](results/easel/verification.json)判断。
