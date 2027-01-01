# Unicode 规范化的源码接入对照

[方案与范围](normal_form_plan.md) · [按行记录](results/normal_forms) · [来源文件](https://www.unicode.org/Public/15.0.0/ucd/NormalizationTest.txt) · [Python 标准库](https://docs.python.org/3/library/unicodedata.html)

每行的第一列是要从源码得到的文字。将一个原始字段放进一份简短的分支或 CASE，在普通接入路径按精确位置提问。随后将标准库的规范化结果与相应的公开预期列比较。每次比较另验一次添加额外字符的负对照。每行轮到一种语法，并非每种语法都重跑了整个数据集。

| 形式 | 第一列原本已等于预期 | 接入后正例和负对照都正确 | 未决 |
|---|---:|---:|---:|
| NFC | 16,095 | 19,074 | 0 |
| NFD | 3,885 | 19,074 | 0 |
| NFKC | 12,287 | 19,074 | 0 |
| NFKD | 89 | 19,074 | 0 |

共 76,296 个比较位置。左列是测试输入的属性。正例漏接收、负对照误接收和输入行矛盾均为 0。两机的运行时 Unicode 数据均为 15.1.0，外部题为 15.0.0。Linux 12.56 秒，Windows 25.72 秒。两份清单的引擎、驱动、分母以及逐行结果完全相同，共用一份压缩记录。每机各测一次，用时包含 19,074 个分析器的构建及批量提问，不包括产生输入、评分或 ast-grep 定位。

使用 `python -m evaluation.quality.normal_form_study` 离线核对。另行采集传入 `--source NormalizationTest.txt --capture 新目录`。这是源码、求值、标准库以及最终匹配一起工作的对照，不能当作所有 Unicode 字符的全组合证明，也不表示任何语言自身默认做了规范化。
