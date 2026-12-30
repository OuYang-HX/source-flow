# Pylint 普通调用夹具的外部对照

预登记 [Pylint 的功能测试目录](https://github.com/pylint-dev/pylint/tree/8b8a4f5cda0a09198d0e72c084a2246ebea992d2/tests/functional)及该提交的 [LICENSE](https://github.com/pylint-dev/pylint/blob/8b8a4f5cda0a09198d0e72c084a2246ebea992d2/LICENSE)。文件名和 Git blob 指纹在 [public_call_binding.py](public_call_binding.py) 中。仅限官方语言质量微例。源码与标签为私有目录的只读文本，不随评测发布，不编译、不导入、不运行。按目录元数据固定五对完整文件，核对指纹后冻结全部位置和分母。首版实现锁定之前不查看这些文件内容或公开结果。

| 功能测试基本名 | 对应诊断 | 主要对照 |
| --- | --- | --- |
| unexpected_keyword_arg | [E1123](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/unexpected-keyword-arg.html) | 不支持的关键字 |
| repeated_keyword | [E1132](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/repeated-keyword.html) | 重复关键字 |
| missing_kwoa | [E1125](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/missing-kwoa.html) | 必需的关键字专用参数未填 |
| positional_only_arguments_expected | [E3102](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/positional-only-arguments-expected.html) | 仅位置参数被关键字指定 |
| too_many_function_args | [E1121](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/too-many-function-args.html) | 位置实参超额 |

同时预登记同文件内 [E1120](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/no-value-for-parameter.html) 的普通必需槽缺失和 [E1124](https://pylint.readthedocs.io/en/latest/user_guide/messages/error/redundant-keyword-arg.html) 的同一槽被位置和关键字重复填入。其余诊断单列。Pylint 的消息类别不提供每个形参的来源证据。手算向量在[独立课堂协议](call_binding.md)另测。

## 预先固定的选择和计分

1. 每个文件用独立的 tree-sitter-python 列出全部 `call`，含嵌套、类、属性调用、装饰器、恢复语法和域外调用。保留每份文件、调用形式、原始半开字节区间和语法恢复标记。无名称筛选。
2. 每条非空期望诊断单列。只以一基行和零基 UTF-8 字节列的起止四元组与唯一调用对齐。位置缺失、歧义、无法对应调用的标签计为未对齐，不能借最近行补全。不利用注释生成标签。
3. 对每份原文单独构造 Inspector，同一调用清单分别请求 `arity` 和 `call_binding`。按原诊断行计类别相符、带前提相符、粗粒度缺失、其他拒绝、反向、未知、未对齐及非目标规则。另按唯一调用点分标有目标诊断与未标，报告相容、不相容、未知。无目标诊断的位置只表示未标注，额外拒绝需要复核，不能当作误报。外部语料与手算题不合并。
4. 使用 [Python 调用语义](https://docs.python.org/3.13/reference/expressions.html#calls) 的条件性投影。Pylint 可能有跨模块、方法或运行环境假设。无法证明目标时保留未知。一次拒绝可能对应多类形状，类别匹配不证明诊断顺序。

```sh
python -B -m evaluation.quality.public_call_binding freeze INPUT index.json
python -B -m evaluation.quality.public_call_binding arity INPUT before.json --manifest index.json
python -B -m evaluation.quality.public_call_binding call_binding INPUT after.json --manifest index.json
```

INPUT 仅需提交中上述 LICENSE 和 tests/functional 下固定的五对文件。输出仅含位置、摘要、分类及无源码的诊断证据。

## 首轮外验和开发回放

该提交的 LICENSE 文件含 GNU GPL 第 2 版正文，SHA-256 为 `f97b14080de8b8490d60eb3d620ebc419943e0779466d1dd0d5d6f68fe195dcd`。以文件、位置、源文和标签内容摘要组成的清单经紧凑 JSON 排序后 SHA-256 为 `0f333c08b916deeed7d7b4875f377c0b33cdf0425c64e723ac9930f70c166278`。五份均无解析恢复，全 27 条诊断唯一对齐，其中 1 条为其他规则。首轮通过独立适配器调用与调度入口同签名的求解器。首版锁定后才读取原始文本和期望诊断。

| 原始文件基本名 | 全调用 | 相关诊断 | 条件相符 | 未知 |
| --- | ---: | ---: | ---: | ---: |
| missing_kwoa | 27 | 7 | 5 | 2 |
| positional_only_arguments_expected | 12 | 4 | 0 | 4 |
| repeated_keyword | 3 | 1 | 1 | 0 |
| too_many_function_args | 7 | 3 | 0 | 3 |
| unexpected_keyword_arg | 61 | 11 | 0 | 11 |
| 合计 | 110 | 26 | 6 | 20 |

旧 `arity` 对 110 个位置均未决。首版在 24 个有相关标注的调用上取得 4 个条件性拒绝和 20 个未决。对应的 6 条诊断只证明同一调用、同类形状问题存在，包含同一位置同类的两行，不能据此主张具体缺失形参名称也已逐一对齐。26 条中无反向判断或仅报另一类拒绝。剩余 86 个未标调用中有 10 个条件性相容、76 个未知，没有额外拒绝，不能估算真实负例率。

首轮的 20 个未决标注位置中，11 个涉及装饰定义，1 个涉及类，3 个没有直接声明，4 个为属性访问，1 个为动态位置展开。经上述观察再扩展目标能力后，原外部夹具仅作已知开发回放。复测分布相同，14 个完整答案逐字段一致，96 个未决中 65 个原因字段有变化。没有为外验的姓名、语句、文件或标签增加特例。保留全部文件及位置，接受覆盖有限的结果。
