# 按编号和语法查教学证据缺口

在仓库根目录运行。默认读取仓内公开表，输出 JSON 汇总。无需联网、构建、扫描器或外部题库。

```sh
python -m evaluation.quality.gaps
python -m evaluation.quality.gaps CWE-129
python -m evaluation.quality.gaps --abstraction Base --mapping Allowed --open-only
python -m evaluation.quality.gaps 834 --language java
python -m evaluation.quality.gaps --language python --open-only --csv
python -m evaluation.quality.gaps --csv
python -m evaluation.quality.gaps --catalog-zip /path/to/cwec_v5.1.xml.zip
```

指定编号会附逐格明细。仅指定语法时看汇总，加 `--csv` 看明细。
`--open-only` 只选未验证格，空结果保留 CSV 表头。筛选后 `fullCatalog` 仍保留全表分母和计数。
现行 CWE 5.1 共 957 个编号，逐一列出 11 种语法，共 10,527 格。已弃用编号不进入分母。

| status | 格内证据（CSV 的 evidence 列是 JSON） |
|---|---|
| pair | 语法对照，列出该语法的规则、节点和练习边界 |
| fact | 条件事实，保留契约、计数、首发表和数据行。补充事实放在 supplemental 内，同一格只计一次 |
| juliet | 教学计分，列出 Java Juliet 规则及计分表，或另行发表的方法级计分及其假设 |
| outside | 所选练习范围外，附原表理由。换一道题可能不同 |
| open | 未验证，当前目录没有该格的练习证据，分析能力待核实 |

例如 CWE-129 的 C++ 有语法对照，Java 有教学计分，SQL 在该练习范围外。
`explicitlyNamed` 表示目录明确列出该语法对应的语言，`languageIndependent` 表示编号带语言无关标记。
两项可以同时为 1，汇总不可相加。两者都不推断具体语法适用性，也不改变状态。
`definition` 仅提供定义链接。[层级与映射建议](results/gaps/levels.csv)从 [MITRE CWE 5.1 目录](https://cwe.mitre.org/data/downloads.html)提取。无需下载即可查看。可用 `--catalog-zip` 指定同版 ZIP，通过 [taxonomy](../cwe/taxonomy.py) 核验摘要、版本、编号、弃用集合和逐项元数据。

`numberAbstraction` 和 `numberMappingUsage` 统计筛选后出现的不同编号，其余以格为单位。官方目录给出的 `mappingUsage` 说明是否适合映射真实漏洞。755 个为 Allowed，101 个为 Allowed-with-Review，44 个为 Discouraged，57 个为 Prohibited。即使某题有条件事实，真实漏洞映射仍应遵循对应编号的限制。抽象层级包括 519 个 Base、293 个 Variant、128 个 Class、10 个 Pillar 和 7 个 Compound。层级本身无法确定静态可分析性。

## 怎样安排核对

`primaryEvidence` 和中文 `need` 沿用[编号级工程判断](../cwe/inventory.py)。
仅对 open 格给出建议阅读顺序 `review`，先核对源码中的直接证据（包括可能需要跨语句推理的情况），
接着核对配置或运行环境、需要人工确认的契约或设计、硬件资料，最后整理待细分或依据不足的项。
顺序只用于安排查证，不表明难度、风险、根因或可分析性。每项练习只支持自身条件下的结论。

工具按 [catalog](catalog.py) 的当前矩阵逐格展开，核对状态总数和明确点名的计数。
[首发记录](provenance.py)与当前事实按编号和语法对齐，对照[规则表](../cwe/results/catalog/rules.csv)
和[范围说明](../cwe/results/catalog/outside.csv)。不沿父子关系补格，不写回原表。
