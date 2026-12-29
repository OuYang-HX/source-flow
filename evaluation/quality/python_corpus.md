# Python 函数内不可达语句对照

## 固定输入

选取 [Pylint v3.3.8](https://github.com/pylint-dev/pylint/releases/tag/v3.3.8)
的完整 [W0101](https://pylint.readthedocs.io/en/stable/user_guide/messages/warning/unreachable.html)
功能测试。它用小函数覆盖返回、循环跳转、异常、生成器、普通与异步调用。
上游[许可](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/pyproject.toml)
为 GPL-2.0-or-later。只读取这两个外部文件，仓库不包含副本。

| 文件 | SHA-256（原始字节） |
|---|---|
| [unreachable.py](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/unreachable.py) | `199de0075a75c2f567710334449fc7f7bcac569219a7f84c161eb0d9a596cadd` |
| [unreachable.txt](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/unreachable.txt) | `43d89a75c29dd0ad1c9071cab827bc2b133e466b6db6d2e067e71f1bd4c5b83e` |

## 取样与判定

1. 先校验两份输入。由 Tree-sitter 独立枚举函数体及其子块中的单行表达式（含赋值）、`return`、`raise`、`break`、`continue` 和 `pass`。排除独立字符串、类体与模块顶层。每个语句只查一次，使用完整语句的字节范围。
2. 按 [Pylint 功能测试约定](https://pylint.readthedocs.io/en/stable/development_guide/contributor_guide/tests/writing_test.html#functional-tests)，从同名 `.txt` 读取全部 12 个 `unreachable` 的位置和置信度。行号从 1 开始，列为从 0 开始的 UTF-8 字节偏移，右端不含。与源码行尾标注及语句范围交叉核对。校验失败则拒绝计分。
3. 把所有注释逐字节换成空格，保留字符串和换行。对每个候选独立查询 `Inspector.at(..., facts="reachability")`。只读源码，不编译、导入或运行样例，也无需安装 Pylint。
4. 按上游预期告警与预期静默分别计数。仅在 `complete` 为真时把 `mayReach=false` 记作 `unreachable`，把 `mayReach=true` 记作 `may-reach`。分析不完整计 `unknown`，查询异常或响应格式错误计 `error`，只列清单而未查询计 `untested`。

上游静默仅表示该位置没有预期的 W0101。例如同一不可达区段中，后续多条语句可以只有首条收到告警。
因此不能把所有静默位置当成真实可达的阴性样本，也不能用这组数字估算真实项目误报率。
同样，`may-reach` 只表示分析没有排除该路径。该实验只比较代码质量诊断位置，不分配 CWE。

在首次分析前，`--inventory` 确认 47 个位置，含 5 个 `HIGH`、7 个 `INFERENCE` 和 35 个预期静默。
去除注释后的分析输入 SHA-256 为 `fbeff4f68fc3b92af7153dd88230b51f5fad6441df425b982a120791b50c5d05`。
清单 JSON（LF 换行）的 SHA-256 为 `11f57a1bf9ed72981fcc3c98d6c3823543f94339111205fee6077847abe881dd`。

## 首次基线

Source Flow `934f109` 在 Linux、Python 3.13.18 上查询全部 47 个位置。
在 12 个上游预期告警中，分析确认了 4 处不可达，另有 5 处没有排除路径，3 处无法作出判断。

| Pylint 预期 | 位置数 | 不可达 | 可能可达 | 未知 | 错误 | 未测 |
|---|---:|---:|---:|---:|---:|---:|
| 告警，HIGH | 5 | 4 | 0 | 1 | 0 | 0 |
| 告警，INFERENCE | 7 | 0 | 5 | 2 | 0 | 0 |
| 静默 | 35 | 0 | 23 | 12 | 0 | 0 |

第 11、16、22、26 行的前序控制分别涉及返回、跳出循环、继续循环和抛出异常。
第 43、65、70、75、81 行涉及调用，分析保留了继续执行的路径。
第 39、90、98 行的未知原因涉及 `yield`、嵌套声明或 `await`。
结果 JSON（LF 换行）的 SHA-256 为 `b768a6a4dab4e9c3ad7b99483fcbbcf6ae8a573f37c938fc9d9e9f0f0683e57c`。

## 复现

在项目根目录使用已有依赖。输入放在仓库外，脚本自身不联网。先生成清单，再运行对照。更换引擎时沿用同一版脚本、同一清单和同一输入。

```sh
fixtures=$(mktemp -d)
base=https://raw.githubusercontent.com/pylint-dev/pylint/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u
for file in unreachable.py unreachable.txt
do
    curl -fsSL "$base/$file" -o "$fixtures/$file" || exit 1
done
uv run --no-sync python -B -m evaluation.quality.python_corpus "$fixtures" --inventory
uv run --no-sync python -B -m evaluation.quality.python_corpus "$fixtures"
uv run --no-sync python -B -m unittest tests.test_quality_python_corpus
```

JSON 的 `counts` 按告警和静默汇总，`rows` 保留每个坐标、置信度、结论与原因。
输入缺失或校验失败时退出码为 2，不产生分数。单点查询出错时仍列出其他结果，退出码为 1。
