# 标题的比较范围

## 独立预登记

只讨论给定普通绘图标题和计分标签在一个确定输入上的比较事实。参考 [CWE-187](https://cwe.mitre.org/data/definitions/187.html) 对部分字符串参与比较的定义。前缀、后缀和指定区间都是普通文本操作，不能由调用名称推定应当比较全文。不得从本评测外推其他输入或使用者意图。

按 [Python 3.13 文本方法和切片](https://docs.python.org/3.13/library/stdtypes.html#str.startswith)、[Java 21 String](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/String.html)、[Go 字符串切片](https://go.dev/ref/spec#Slice_expressions) 和 [Go strings](https://pkg.go.dev/strings) 的语义，对已知文本分别使用 Unicode 标量、UTF-16 码元和 UTF-8 字节计数。Java、Go 中的区间端点可以位于一个标量内部。文本原值须为可严格编码的 Unicode 标量序列。忽略大小写只在 ASCII 范围内验证。无规范化、字形分割或区域设置推断。

选择完整的布尔比较表达式。只读显式源文件，不执行、编译或导入输入。[清单生成器](text_comparison.py)按手算文本长度、半开区间、局部比较结果、同一大小写策略下的全文结果、大小写敏感的原文结果和两侧源码坐标冻结标签。128 个互异源文件内容各取一处，不因解析或实现结果修改分母。规范化清单按紧凑 JSON 键排序的 SHA-256 为 `3a84d7a2ee57188ed7b3610ad2a20e9efbcdc0f17732a9650b82b1a52a5a2777`。

| 语言 | 部分匹配 | 全文相等但比较为假 | 与全文一致 | 保护 | 总数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 20 | 1 | 12 | 11 | 44 |
| Java | 20 | 1 | 13 | 9 | 43 |
| Go | 20 | 1 | 11 | 9 | 41 |

标题、切片、局部拷贝、语言特有操作和保护组分别为 39、27、15、18、29 项。保护包括不确定的局部值、语义未建模、过长文本、无效区间、外部实现、遮蔽、不同的大小写处理和 Java 引用身份比较。两侧操作数的源码位置指直接接收者和实参，或二元相等的左右表达式。文本范围指在完整原文上实际选入比较的部分，按操作语义计算，不模拟实现内部的早停。索引从 0 开始，端点不含末尾。空范围和完整范围允许重合。截取碰巧覆盖全文时记为完整范围。

`describe(flow,file,node,unit)` 只给观察，`comparison=None`。传入同一快照的 `FullTextContract(file,node)` 后，将实际结果和同一大小写策略下的全文相等比较。匹配为真而全文不同才是 `partial-match`。匹配为假而全文相等单列为 `missed-whole`。其余是 `agrees`，包括只取部分但没有匹配的负例。大小写敏感原文的相等结果另列 `exactEqual`。契约不能更改基础事实，两次观察不增加样本数。

旧版引擎摘要为 `d1fea9f2ec0d03d371e4334e47861efd8749de62875949b70eeee5071775451c`。先分别记录整个表达式的 `state`、`text_units` 以及两侧的 `text_units` 完整性。只保留状态分类，不把标量或长度换算成全文契约证据。候选在同一位置独立检查无契约和有契约结果，要求完整状态、字段值、文件、行和半开字节区间正确。未决须有理由且清空结果。保留错误确定、错位、漏答、异常和重复不稳定。独立进程逆序重放并核对按样例键排序的完整记录。

```sh
python -B -m evaluation.quality.text_comparison freeze --out inventory.json
python -B -m evaluation.quality.text_comparison baseline --out baseline.json
python -B -m evaluation.quality.text_comparison candidate --out candidate.json
python -B -m evaluation.quality.text_comparison candidate --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_text_comparison.py
```

基线命令在只含旧引擎的副本中执行，评测文件与候选分开加载。正逆序使用独立进程，输出路径必须尚不存在。

## 实现边界

[可选模块](../../jstring/text_comparison.py)接受精确的当前语法树节点。保留原有文本解码、常量、稳定局部绑定、内建名字和导入名解析。只接受当前源快照中可确认的文本原值。局部初始化和简单拷贝沿声明逆向追踪，切片叠加到各自原值上。拼接要求完整、未做大小写变换的文本片段，避免混淆不同来源的部分选段。

| 语言 | 可以取证的操作 | 计量 |
| --- | --- | --- |
| Python | 字符串 `==`、连续切片、`startswith`、`endswith`、双方相同的 `lower`、`upper` 或 `casefold` | `unicode-scalars` |
| Java | `equals`、`equalsIgnoreCase`、`substring`、`startsWith`、`endsWith`、`regionMatches` | `utf16-units` |
| Go | 字符串 `==`、普通切片、标准库 `strings.HasPrefix`、`HasSuffix`、`EqualFold`，含可证导入别名 | `utf8-bytes` |

区间上下界可来自十进制常量、稳定局部拷贝、已知字符串长度和有界加减。Python 的普通切片使用裁剪与反向索引规则，步长只支持缺省或 1。前后缀窗口起点越界、Java 不可确认的区间、Go 不确定宽度的显式整数索引、不能排除包遮蔽的调用均保守未决。标准库方法名相同不能证明接收者类型。

快照文件最多 131,072 字节、4,096 个语法节点。选中表达式最多 4,096 字节、256 个节点。单个文本原值及拼接结果最多 256 个 Unicode 标量。递归深度最多 16，访问预算 192。支持普通有效源码和比较实际到达时的值，不判定可达性，不假定未知参数具有特定值。证据里的 `byteOffset` 是源文件位置，`left.start/end`、`right.start/end` 是文本原值内的区间。`source` 保留逆向追踪到的原值表达式位置。结果不包含标题文本。

## 首测与独立边界复核

旧版在 128 个完整表达式上取得 8 个布尔结果。文本单位查询在完整比较上均未决，左右操作数分别完整 56 和 78 个，其中 55 个两侧都完整。未由这些结果推断全文契约满足情况。

候选首轮匹配 99 项，29 项按预期回退，未见错误确定或选区错位。按语言计，Python 33 项吻合、11 项回退，Java 34 项吻合、9 项回退，Go 32 项吻合、9 项回退。60 项无全文相等却有部分匹配，3 项全文相等却未匹配。另 36 项与全文比较一致，包含 23 个覆盖全文、10 个只比较部分且未匹配、3 个部分匹配且全文也相等。

首测后独立添加了三类边界检查。Go 窄整数加法可能在索引前回绕，首版按数学整数解释导致错误确定。Go 类型参数和泛型接收者还可以遮蔽标准包，使方法表达式看起来像包函数。Python 下标的尾逗号会构造元组索引，单看命名子节点不足以识别。复核版分别核对声明位宽、泛型头和下标标点，无法确认时回到未知。补充检查还覆盖步长 1、整段拼接长度和错快照契约。Java Unicode 转义输入在快照层即被拒绝，单测首次错误地继续取节点，现分别检查拒绝与空选区回退。最终 [10 组单测](../../tests/test_text_comparison.py)通过，补充输入没有加入原分母。

| 测量 | 独立建树并首次查询，毫秒 | 同快照重查，毫秒 |
| --- | ---: | ---: |
| 旧版原序 | 109.431 | 12.701 |
| 旧版逆序 | 104.022 | 11.862 |
| 候选首轮 | 70.085 | 10.734 |
| 复核版原序 | 78.660 | 11.628 |
| 复核版逆序 | 74.328 | 12.285 |

每行均为 128 项的累计时间，单 CPU 串行。旧版每轮有四次公开查询，候选每轮新建分析上下文并调用两次 `describe`，一次观察、一次验证显式契约。首次计时包括首次导入。两条路径承担的工作不同，时间仅描述本次运行。

| 封存项 | SHA-256 |
| --- | --- |
| 预登记部分及命令，截止基线命令说明之前 | `3ef3310bda64ef6009cbb63926e700542af49936b81f332baffbc3cdcd789641` |
| 评测脚本 | `5969bc9dd3368904d891c095685e735a3c2a861e1b5cbca581e7e4e260dc773a` |
| 旧版两次分类记录 | `3c5021011a12291c7b48b42da2f2f28998c878657edd1c285de55938b9cc6953` |
| 首版独立模块 | `cddf24a96cd707c28dbafba620a3dc2da2f8539389dab9685b8bf2bbefa80fba` |
| 复核版独立模块 | `a842c201fa786031af481aaec3c35d9f9eac004794099451bbbcee0936429e09` |
| 首轮及复核版正逆序的全部候选记录 | `96b5cdfb19d67bffb470d9bf6a0ee5d46fb0bc344886bcd05d38766af01d565e` |
