# 按教学证据选下一批练习

在仓库根目录运行。命令只读仓内表，沿用 [layers.assemble](layers.py) 合并后的格子，无需联网或运行扫描器。

```sh
python -m evaluation.quality.overview
python -m evaluation.quality.overview --language java --primary-evidence flow --without-fact
python -m evaluation.quality.overview --named-only --limit 5
python -m evaluation.quality.overview --without-fact --json
```

先用合计行看编号分布，再按语法或 `primaryEvidence` 选择一组。每行独立统计，跨语法相加会重复计算编号。明确点名的格子是全部格子的子集，目录中的语言无关标记不等于点名。

- 同一编号和语法只算一格。多项证据按教学计分、条件事实、语法对照的顺序取最高一项。编号在所选格子中也只取最高一项。
- 没有上述三类证据时，按纯未验证、全部在所选练习范围外、两者混合分别计数。混合只出现在编号列。范围外仅描述所选练习，未验证也不能推断为不支持。
- `--language`、`--primary-evidence`、`--named-only` 先筛格子，再给编号归类。例如只看 Java 时，其他语法的事实不会遮住 Java 的缺口。
- `--without-fact` 保留仅语法对照、混合和纯未验证编号的全部所选格子。全部范围外的编号不进入候选。Markdown 每类默认列前 8 个编号，按编号升序，`--limit 0` 只看数量。JSON 的 `candidates` 始终列全，键依次为 `pair`、`mixed`、`open`。
- JSON 的 `total`、`byLanguage`、`byPrimaryEvidence` 都包含编号、格子和明确点名格子的计数，未出现的状态计零。各题条件不同，不汇总准确率，也不向父级编号推断支持。

选定编号后用 `python -m evaluation.quality.layers CWE-129` 查原始练习和条件。字段含义见[逐格说明](gaps.md)。
