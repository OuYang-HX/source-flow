# 三份既有 lint 夹具的增量配对协议

在同一位置补问一项公开事实。只比较证据的变化，不改动上游标签、旧选择器或旧计分。原夹具、配置、位置、语法依赖及许可分别见 [Python 与 Go](independent_lint.md) 和 [ESLint](condition_corpus.md)。此次登记仅用冻结文件、Tree-sitter 及模拟应答复核协议，未加载引擎、读取新增预测或运行外部样例。

## 保留分母

| 夹具 | 原始单位 | 选中位置 | 旧事实，逐项对照 | 补充事实 |
|---|---|---:|---|---|
| Pylint v3.3.8 | 1 份文件，52 个测试表达式 | 52 | `guards`、`state` | `truth` |
| golang/tools v0.17.0 | 1 份文件，87 个移位 | 87 | `shifts` | `shift_operands` |
| ESLint v9.39.1 | 307 个用例，311 个语法槽 | 308 | `guards`、`state`、`relations` | `truth` |

- Python 使用 [W0125 原始预期](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/using_constant_test.txt)。29 个 W0125 中 27 个精确标注表达式，2 个只标整句并选择语句中的测试表达式。另有 1 个 R0133 和 22 个静默位置。保留嵌套条件、推导过滤及同一行多个位置，分别按原始坐标对齐。
- Go 使用 [shift 原文件](https://github.com/golang/tools/blob/0b1f1d4bc227cc2e610854f23e14696becb9e46c/go/analysis/passes/shift/testdata/src/a/a.go)的 56 个二元移位和 31 个复合赋值。48 个 `want` 都能按上游行号唯一配对，33 个明示位宽及次数，15 个只要求宽度关系。39 个静默位置保留。Go [整数移位规则](https://go.dev/ref/spec#Integer_operators)允许计数超过位宽，不能从该关系推出程序错误。
- ESLint 使用[原始测试文件](https://github.com/eslint/eslint/blob/e2772811a8595d161870835ff04822b25a2cdf45/tests/lib/rules/no-constant-condition.js)。145 个单判断告警用例、6 个多判断告警用例、156 个静默用例全部保留。对应 145、12、151 个显式位置。3 个 `for` 缺省条件按 `omitted` 跳过，3 个完全无槽的用例按 `no-slot` 跳过，两类都计入静默组用例分母。222 个 `if` 和 86 个其他显式位置保留原顺序。沿用原协议的 7 个无参函数派生位置，按 `wrapped` 单列，绝不加入原始结果。
- ESLint 的 [RuleTester](https://eslint.org/docs/latest/integrate/nodejs-api#ruletesterrun) 预期未给字节坐标、行列或方向。同一用例有多个判断时，不能将告警逐一分配给它们。[循环配置](https://eslint.org/docs/latest/rules/no-constant-condition#checkloops)等因素也会影响静默。所有夹具的静默只表示上游在该配置下没有相应告警，不能作为真负例。告警组新证据和静默组额外证据分开报告。

## 输入一致性

[配对程序](paired_lint.py)调用 [independent_lint.freeze](independent_lint.py) 与 [condition_corpus.inventory 及其原查询枚举器](condition_corpus.py)。先校验旧清单哈希，再固定新清单。原样保留语言、文件、标签所在层级、位置、选择顺序与重复用例。Python 和 Go 按各自冻结的原文与等长去注释快照查询，沿用旧程序的非注释语法、记号和区间核对。ESLint 每条解码后的原始片段和派生片段都核对等长去注释结果。本次 315 个输入字节均未变化，故可把旧原文应答与两个新版本分别对齐。只要有一处变化即停止，不能挪用旧应答。

每种快照分别查询。Python 和 Go 在同一文件的同一事实上共用一个 `Inspector`。ESLint 每个位置新建一个实例，文件名 `Page.js`。仅传原始文件名、源码、UTF-8 半开字节范围和选定的事实名。外部样例不导入、编译或执行。真实预测与计分分离。`score` 校验旧结果 SHA-256、原选择器摘要、新清单摘要、两个快照的条数、逐项序号及范围。ESLint 再按原组、组内编号、标签、原样或派生、条件种类及范围逐个比对。缺项或错序拒绝评分。

## 新事实及配对口径

1. 文件、语言、起始行和外层 `byteOffset` 必须精确。`truth` 的内部 `byteOffset` 也须精确。完整结论要求 `complete=true` 且 `reasons=[]`。未知须 `complete=false` 并给出原因。错位、调用异常、格式错误分别记 `misplaced`、`exception`、`invalid`。未查询位置不计入未知。
2. `truth` 沿用[局部真值协议](truth_oracle.md)的 `always-true`、`always-false`、`unknown` 及明示假设数组。无假设的完整方向单列。假设恰为 `normal evaluation`、还附带其他条件、仅有其他条件分别记 `conditional-normal`、`conditional-normal-plus`、`conditional-other`，保留方向与原假设文本。上游未提供正常完成的独立见证，无法仅凭 lint 标签判断是否漏写了假设。不能把局部真值投影为路径可达或方向准确率。
3. `shift_operands` 直接选择原表达式或复合赋值，保留 `<<=`、`>>=` 完整运算符和运算符证据范围。沿用原 `shifts` 投影，要求非负、超宽行为为 `defined`，按 `atLeastWidth` 分为 `wide`、`below`、`mixed`。只有 `wide` 支持对应告警所说的宽度关系。33 处数字标签再按原规则核验精确位宽和唯一计数，记录 `exact`、`different` 或 `unknown`。关系和数字核验均对带假设的结果分列，不能将两种核验相加。
4. 每个旧事实各自配对。先排除调用或证据失败，记 `failed`。若选中整条匿名函数，旧 `state` 的函数返回摘要与创建函数对象的真值单列 `function-summary`。完整旧方向仅报告同向、异向或本次未获方向证据。旧双解、不可达等记 `other-prior-domain`。新方向附带假设记 `conditional-only`，宽度混合记 `mixed-width`。只有旧结果未知且新结果获得无假设方向时计 `additional-方向`。两个事实的新增位置可能重叠，不能相加当作新增样本。
5. 每版 `results` 下的 `rows` 保存旧投影、新投影和转移，按 `index` 回查清单。`counts` 内 `position/`、`numeric/`、`pair/` 独立计数。ESLint 另有原始 `cases` 和 `case/`，依次区分跳过、任一位置失败、至少一个无假设方向、仅有条件性证据、其余未知。多判断告警用例即使取得方向也不能声称匹配了官方位置。`controlChanges` 分别列两个快照中完整应答和投影变化的序号。去注对照不与原文合并。

## 冻结与调用

各目录按上游原名放文件。`python/` 保存 `using_constant_test.py`、`using_constant_test.txt`、`LICENSE`、`pyproject.toml`。`go/` 保存 `a.go` 和 `LICENSE`。`eslint/` 保存 `no-constant-condition.js` 和 `LICENSE`。只使用旧版原始预测 JSON，不使用其评分摘要。下表为每个协议锁定的输入。

| 语言参数 | 新位置清单 SHA-256 | 旧结果 SHA-256 |
|---|---|---|
| `python` | `9ddceaca58fb02b4d70b9c9b3e424588f1265f4ae42ed62e04a0e4d68663a5c9` | `a3c01485c60b757db517375a4ef7bf71b096daeb148a2c72b763e5bdfddebfee` |
| `go` | `e42a4da839d3df312902b7ed6d4ed068cf10b602c55b2527b04ec2c2c05b3ed6` | `4b76dfae91fc0693b23d22d84d516daeb50bdde9a8a3e58f5ad7b2d274656730` |
| `eslint` | `6a3ae9764b4c67f3062ec58599381c5cf273bce56c4794c9dcf82c306ef9eef4` | `c732071883923105b8c623b64440df969486a88519efe929be52ba51872ab449` |

从工程目录执行。`fixtures` 指向三个子目录的父目录，`out` 指向空输出目录。此次只复核以下阶段。

```sh
python -B -m unittest -q tests.test_quality_paired_lint
for lang in python go eslint; do
    python -B -m evaluation.quality.paired_lint freeze "$lang" "$fixtures/$lang" \
        --out "$out/$lang.manifest.json"
done
```

后续独立预测时，为 `lang` 选择一行，`old` 指向对应旧结果。Python 与 Go 使用旧版 `independent_lint predict` 文件，ESLint 使用 `condition_corpus` 完整结果。

```sh
python -B -m evaluation.quality.paired_lint predict "$lang" "$fixtures/$lang" \
    --manifest "$out/$lang.manifest.json" --out "$out/$lang.new.json"
python -B -m evaluation.quality.paired_lint score "$lang" \
    --manifest "$out/$lang.manifest.json" --baseline "$old" \
    --predictions "$out/$lang.new.json" --out "$out/$lang.paired.json"
```

[八项模拟测试](../../tests/test_quality_paired_lint.py)涵盖重复用例、多候选、空槽、漏项、坐标、额外假设、整函数及复合移位。另以两侧均为模拟响应遍历全部原位置，逐项核对 52、87、315 个选择及其去注对照，确认数据通路完整。没有据此评价引擎表现。程序与测试 SHA-256 分别为 `b91a348df517c0a17e78627b74bd34c16f8cbe91be53cf5cbf93d18666fdfa44` 和 `9339d51b44ab4737d79a52031bc4643fa1bf050087b7280fb75a82a98e105fae`。
