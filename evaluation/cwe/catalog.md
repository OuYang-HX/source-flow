# 从语法样例到固定规则对照

[语言矩阵](results/catalog/matrix.csv) · [全部编号及原始定义链接](results/catalog/inventory.csv) · [规则和适用边界](results/catalog/rules.csv) · [引擎对照](results/catalog/engine-comparison.json) · [逐类计数](results/catalog/java-coverage.csv)

对 6 类 Java 教学场景，已有 ast-grep 规则选出 47,669 个待复核场景。加入 Source Flow 和原有保守策略后剩下 42,385 个，减少 11.08%。其中**本次常量字段能力净减少 112 个**。其余收益在原版本里已经存在。语法例对、手工设计的能力测试和独立语料上的成绩分别记录。

[后续的可选实验](../quality/numeric.md)沿用本页的候选和评分方式。加入位宽推导后送审 40,599 个，进一步替换局部声明表后送审 39,891 个。下文保留最初固定的语法例对、默认基线和分母。

## 先按编号查证据

查询累计的专项事实和语法样例可用 `python -m evaluation.quality.catalog 696 go`。
单独运行 `python -m evaluation.quality.catalog` 可查看当前统计，[0.30 说明](../quality/projections.md)列出各分母与保留项。下面的命令仅查询原始语法清单。

在仓库根目录、已安装项目依赖的 Python 环境运行。离线查询无需安装 ast-grep 或下载语料。

```sh
python -m evaluation.cwe.example 484 C++
python -m evaluation.cwe.example 484 go
python -m evaluation.cwe.example 570 python --yaml
```

第一条给出 C++ 隐式贯穿练习的语法规则、正反例、选中节点和局限。第二条说明同一构造在 Go 中的区别。第三条只输出选定的 YAML。输入也可写作 `CWE-484`。返回的 `evidence` 是判断该类问题通常需要的依据。某个例子已取得哪些证据，要看 `status`、规则边界和实际分析结果。

## 覆盖如何计算

固定 [MITRE CWE 5.1](https://cwe.mitre.org/data/downloads.html) 的 [XML 压缩包](https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip)。仅统计 Weakness 条目，剔除 28 个已弃用编号后为 957 个。每项都有[所需主要依据](scope/)的工程分类。分类由本项目给出，未把 MITRE 的静态分析标签直接当成可用语法规则。

- 770 个现行条目标有语言无关，约占 80.5%。其中 103 个还给出具体语言。另有 9 个没有语言元数据。不能仅因语言无关，就假定各语言有相同的对象、数值、异常和控制语义。
- [语法注册表](../../jstring/languages.py)列出 11 种语法。JavaScript 包含 JSX，TSX 使用独立语法。ArkTS 有单独解析器。SQL 采用项目支持的查询子集，不推及各数据库的过程语言。
- **85 / 957 个编号**有练习。全部 85 个在至少一种语法下有例对，其中 6 个还在 Java 有固定送审计分。只具备语法练习的有 79 个。其余 872 个列为 `open`。现行条目中能把明确点名的语言直接映射到项目的有 391 个组合，85 个已测编号内的 70 个都已覆盖，余下 321 个仍待验证。
- 在这 85 行中，666 个 `pair` 加 6 个 `juliet` 形成 672 个已测组合。22 行有全部 11 种语法的练习。另外 263 格为 [`outside`](results/catalog/outside.csv)，逐格说明选定构造的边界。例如 Go 的 switch 需要显式贯穿。同一 CWE 在该语言下可能还有其他可表达的场景。
- 28 个以局部结构为主要依据的现行编号都有练习。其余分类包括数据流、控制流、类型、区间、资源生命周期、并发、配置、硬件和业务契约等。`open` 并不说明无法构造语法锚点，`retired` 也不进入现行分母。

| 语法 | 语法例对 | Java 独立计分 | 已测组合 |
|---|---:|---:|---:|
| [Java](results/catalog/rules/java.yml) | 73 | 6 | 79 |
| [JavaScript](results/catalog/rules/javascript.yml) | 68 | 0 | 68 |
| [TypeScript](results/catalog/rules/typescript.yml) | 68 | 0 | 68 |
| [TSX](results/catalog/rules/tsx.yml) | 68 | 0 | 68 |
| [ArkTS](results/catalog/rules/arkts.yml) | 67 | 0 | 67 |
| [Python](results/catalog/rules/python.yml) | 66 | 0 | 66 |
| [Go](results/catalog/rules/go.yml) | 56 | 0 | 56 |
| [C](results/catalog/rules/c.yml) | 58 | 0 | 58 |
| [C++](results/catalog/rules/cpp.yml) | 70 | 0 | 70 |
| [Rust](results/catalog/rules/rust.yml) | 48 | 0 | 48 |
| [SQL](results/catalog/rules/sql.yml) | 24 | 0 | 24 |

[自带正反例](syntax/)和[跨语言示例生成器](portable/)用于检查规则是否表达了预期的语法。每条规则有一个正例和一个反例，共 1,332 段源码。每个文件有独立标记，防止没被扫描的反例冒充通过。另用带非 ASCII 注释的 CRLF 布局重放，并核对捕获的原始 UTF-8 区间和 Source Flow 节点。两种布局均有 666 个预期命中，反例上同编号命中均为 0。另有其他规则命中 176 次和 87 次，缺少独立标签，不计为正确或错误。SQL 的 1052 练习可以对齐语法，语句摘要仍然不完整。见[核验记录](results/catalog/inventory.json)。

## 固定规则下的引擎对照

[NIST SARD #111](https://samate.nist.gov/SARD/test-suites/111) 的 Juliet Java 1.3 有 28,881 个合成用例、46,177 个 Java 文件，含 10,927 个多文件用例。清单中的 112 个历史分组均参与。398 是旧分组，另有已弃用编号，不能直接和现行 CWE 数相加。全量运行检查了 91,835 个带条件的操作位置，复核 86,073 个。全量位置包括跨类别命中。

**只有 6 类按同类别模板场景计分**，分母为 13,592 个正例和 35,770 个反例。一个场景留下至少一个候选就入队一次。反例入队数量用作本实验的误报数。方法分组和保护策略沿用[历史协议](full.md)，其中有面向教学模板的约定。实验没有编译、执行样例或调用大模型。

| 固定语法候选 | 入队场景 | 入队反例 | 入队正例 |
|---|---:|---:|---:|
| 含条件的 ast-grep | 47,669 | 34,077 | 13,592 |
| 加入 Source Flow，关闭常量字段读取 | 42,497 | 28,905 | 13,592 |
| 加入 Source Flow，开启常量字段读取 | 42,385 | 28,793 | 13,592 |

[0.22 位宽数据流](../quality/storage.md#固定规则的整套-java-对照)在同样的输入与计分下把送审数进一步降到 40,599 个，负例为 27,007 个。[0.23 路径分组](../quality/partitions.md)在相同输入下给出逐场景一致的结果，没有进一步减少工作量。两者都是可选查询，下表继续给出原字段实验的固定对照。

开启常量字段后相对语法基线，反例减少 5,284 个，降幅 15.51%。以所有反例为分母，入队率仍有 80.49%。有明确标注行的 10,137 个同类正例中，4,740 个命中标注所在行，过滤前后相同。场景进入检视队列并不代表定位到了缺陷行。

| CWE | 语法基线入队反例 | 关闭字段 | 开启字段 | 新增 | 移出 |
|---|---:|---:|---:|---:|---:|
| 129 | 7,344 | 5,340 | 5,352 | 12 | 0 |
| 190 | 11,730 | 10,218 | 10,218 | 0 | 0 |
| 191 | 9,384 | 8,614 | 8,614 | 0 | 0 |
| 197 | 1,716 | 1,078 | 1,078 | 0 | 0 |
| 369 | 3,644 | 3,420 | 3,308 | 0 | 112 |
| 476 | 259 | 235 | 223 | 0 | 12 |

[诊断程序](transitions.py)在两份决定已固定后，对全部 68 个发生变化的用例重放原始命中，涉及 136 个变化场景。112 个位置取得非零证据，12 个取得非空证据。还有 12 个位置因上游分支已可判定而收不到输入。原策略对缺值位置保留复核，因此这 12 个反例重新入队。[块级可达性](../dataflow.md#条件收窄后的可达性)可以解释这一差异，没有用它追改计分。

- [成对运行](replay.py)只在对照组关闭 `Symbols.primitive_literal`。该组逐例摘要必须等于[已发表的历史结果](results/summary.json)。两组使用同一份引擎源码，声明的版本号本身不足以证明一致。
- [比较器](engine_delta.py)验证 ZIP、[原规则文本](results/catalog/juliet-java.yml)、8 个评测模块、引擎源码、运行环境和逐例分组。源字节与所有 590,494 条原始捕获的文件、规则和起止位置在求解前单独生成摘要，其中包含文件标记、通用实参及两种候选基线。分组在预测后加入。若原有正例消失、已有行命中丢失或两组输入漂移，比较会失败。
- 关闭字段的历史结果和开启后的结果分别保存。首轮 195 文件、781 个方法的子集可对照[旧版](reference.csv)与[当前](results/catalog/primitive-fields.csv)。送审方法数 503 → 447 → 419，入队反例 308 → 252 → 224，195 个正例仍然保留。子集已经包含在全量中。
- 单独的[模拟 PR](results/pr.csv)每例改一个方法，比较变更文件内送审所有方法与只看局部符号等证据的工作量。161,931 → 69,892，少送审 56.84%，编辑目标漏掉 0 个。它衡量编辑影响范围。CWE-78 只有通用位置和 PR 工作量数据，没有命令注入准确率结论。
- 可确定单值的通用实参有 12,307 / 433,778 个。若把所有此类实参都固定的场景一律免审，会移除 116 个正例。单独逐位置过滤且不考虑方法内其他命中的策略也会额外丢掉 25 个正例。均未采用。

## 规则迁移与能力实验

**样本使用说明。** 首次查看 Java 样本结果后曾试写 22 个同类写法，原组命中由 38 增至 351。C++ 首轮后也试写过 5 个变体。这 27 个变体均已从发布规则中移除，调校成绩不计入收益。最早的 Java 63 条规则通过[编号顺序](java-initial.txt)和独立摘要锁定。后续新增的不同练习另列全集，原始交集逐类核对。新发现的规则错误需通过独立的最小正反例说明，并单独报告修正前后的语法差异。引擎改进沿用同一套输入和计分程序。

下表的语法实验只认同一编号、同一场景的命中。其他类别的位置、未配对的用例和解析恢复分别计数。例对通过并不能保证换一种表达方式就能找到候选。

| 语法迁移对照 | 正例命中 | 反例命中 | 条件 |
|---|---:|---:|---|
| [Java 最初 63 条](results/catalog/syntax-initial.json) | 38 / 577 | 0 / 1,104 | 与 #111 有 26 个编号交集，18 个有配对 |
| [Java 当前 73 条](results/catalog/syntax-trial.json) | 38 / 647 | 0 / 1,226 | 29 个交集，21 个有配对，另有 1,166 个其他编号位置 |
| [C++ 异常处理](results/catalog/cpp-trial.json) | 0 / 92 | 0 / 157 | #112 的 390、396、397，排除 1 个解析恢复用例后仍为 0 / 91 |

另有四种能力检查，均独立于上面的 6 类主评分。

1. **11 种语法的布尔条件。** [相同源码](branch_trial.py)包含直接值、局部变量、复制和覆盖赋值等组合。88 个可定值条件中，只认字面量判对 22 个，[原组合](results/catalog/branches-before.json)判对 80 个，[加入 C 布尔和 SQL 过滤输入传播](results/catalog/branches.json)后判对 88 个。另外 44 个未知输入仍为未知。样例由项目生成，只检验这些能力。
2. **Java 的 570、571。** 在 #111 的 32 个配对用例、70 个条件上，字面量判对 2 个，[关闭字段](results/catalog/boolean-before.json)时判对 6 个，[开启字段](results/catalog/boolean-trial.json)后判对 10 个。22 个仍未判定。正例方向错误及反例命中均为 0。
3. **C 的 570、571。** [#112 的 32 对案例](results/catalog/c-boolean-trial.json)包含 68 个条件。只识别整数字面量判对 2 个，加入值事实后判对 6 个，26 个仍未知。正例方向错误及反例命中均为 0。
4. **Java 的 563。** [局部写入实验](results/catalog/store-trial.json)在 214 个配对正例和 494 个反例中，原规则命中 152 个正例和 492 个反例。只要存在可能读取就移除候选，会移出 388 个反例，同时丢掉 24 个正例。保守策略在此语料上没有降低工作量，未采用激进策略。

[NIST SARD #112](https://samate.nist.gov/SARD/test-suites/112) 的 C/C++ 1.3 压缩包核对了全清单的 64,123 个条目，其中有标注的 64,099 个与官方数量一致。仅对表述清楚的上述 32 个 C 和 92 个 C++ 用例做了相应实验。没有给整个 #112 计分。所有语料的反例分组均依据测试模板，不能推算真实 PR 的误报率和召回率。

## 如何复现

使用 Python 3.13、预构建的 ast-grep CLI 0.51.4 和项目锁定的解析器。先在本地准备上述三个官方 ZIP。下载 [ArkTS 语法包](https://registry.npmjs.org/tree-sitter-arkts/-/tree-sitter-arkts-0.3.0.tgz) 和 [SQL 语法包](https://registry.npmjs.org/@ast-grep/lang-sql/-/lang-sql-0.0.9.tgz)，分别保存为 `arkts.tgz` 和 `sql.tgz`，无需解压。仅跨语法测试需要这两个包。[加载器](grammars.py)先核对整个归档的 SHA-256，再使用平台对应的预构建语法库。这里验证了 Linux x86-64 和 Windows x64。SQL 的 ast-grep 语法和 Python 绑定版本有差异，故保留双解析器区间核对。

以下命令在仓库根目录运行。Linux 示例使用 POSIX shell，Windows 可在激活的虚拟环境中设置同名环境变量并运行相同的 Python 模块。只看已提交的示例或汇总时无需下载语料。

```sh
uv sync --locked --python 3.13 --no-build --no-install-project
. .venv/bin/activate
export AST_GREP="$(command -v ast-grep)"
export CWE_CATALOG_ZIP="$PWD/dist/cwec_v5.1.xml.zip"
export CWE_GRAMMARS="$PWD/dist/grammars"
export JULIET_JAVA_ZIP="$PWD/dist/juliet-java.zip"
export JULIET_CC_ZIP="$PWD/dist/juliet-cc.zip"

python -B -m evaluation.cwe.inventory --out dist/catalog
python -B -m evaluation.cwe.branch_trial --out dist/catalog/branches.json
python -B -m evaluation.cwe.syntax_trial --initial --out dist/catalog/syntax-initial.json
python -B -m evaluation.cwe.syntax_trial --out dist/catalog/syntax-trial.json
python -B -m evaluation.cwe.boolean_trial --out dist/catalog/boolean-trial.json
python -B -m evaluation.cwe.c_boolean_trial --out dist/catalog/c-boolean-trial.json
python -B -m evaluation.cwe.cpp_trial --out dist/catalog/cpp-trial.json
python -B -m evaluation.cwe.store_trial --out dist/catalog/store-trial.json
python -B -m unittest discover -s tests -v
```

全量对照要求新的输出目录，避免混入旧报告。模拟 PR 只看符号，单独运行一次，并将相同的 PR 对照报告交给两个目录的校验器。查看单次运行可以直接用 [full](full.py)。跨平台复核使用 [compare](compare.py)。

```sh
python -B -m evaluation.cwe.replay --juliet "$JULIET_JAVA_ZIP" --without-fields --out dist/control
python -B -m evaluation.cwe.replay --juliet "$JULIET_JAVA_ZIP" --out dist/fields
python -B -m evaluation.cwe.pr_trial --juliet "$JULIET_JAVA_ZIP" --ast-grep "$AST_GREP" --out dist/fields
cp dist/fields/pr.json dist/control/pr.json
python -B -m evaluation.cwe.engine_delta dist/control dist/fields --juliet "$JULIET_JAVA_ZIP" \
  --out dist/catalog/engine-comparison.json
```

`fieldEffect` 比较关闭与开启字段读取时的队列，`vsSyntax` 比较开启后的队列与语法基线。省略最后一条命令的 `--juliet` 可以仅核验两份结果，不重放变化场景。源文件只在临时目录里交给解析器，未执行被检视代码。CI 默认运行离线检查，缺少外部包或数据时，相关集成测试会标明跳过。

CWE™ 是 The MITRE Corporation 的商标。分类来源及授权见 [MITRE 的使用条款](https://cwe.mitre.org/about/termsofuse.html)。本目录提供编号、定义链接、独立工程分类和自编教学示例，不随仓库分发 MITRE 原始目录、NIST 源码压缩包或第三方语法二进制。
