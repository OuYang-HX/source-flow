# 课堂色卡调用次数预登记

按单次完整函数调用分别核算两个独立子组。客户端的 readSwatch 每次经数据管理器逐笔读取一次色卡，服务端的 readTile 每次逐笔读取一个拼图片块。每组 104 个独立文件，十种语法各 10 例，Java 和 Python 各加 2 例。两组的函数、目标名和数值配置分开，控制结构有共用模板，不能据此推断样本统计独立性。片段供语法解析，外部声明由课堂环境提供，不运行或编译。

每次指定直接调用贡献一，指定集合完整，其他调用贡献零。假定回调正常返回、无副作用，无别名、间接读取、重入、额外读取、批量、缓存或重试。两个布尔形参独立且在调用内不变，range 指内置函数。限额仅针对这一次调用。这些前提需要另行审计。无条件复核队列保留全部条目，任何条件判断均不删项。范围外包括跨函数数据流、实际后台访问量、异常路径及资源或时延估算。

## 真值与定位

从分支计划独立枚举四种布尔赋值，同名条件复用同值，提前返回截断执行，固定重复体乘三。取最小与最大次数，最大值不超过限额为 within-limit，最小值超过为 over-limit，其余为 crosses-limit。无界重复专测拒绝，要求 complete 为 false、unknown 以及非空 reasons。其余必须完整返回精确十进制字符串和分类。生成器在写出文本时独立记下完整函数和所有目标表达式的 UTF-8 半开字节范围。

规则只接收语法和源文本。ast-grep 按函数节点种类选入口，Tree-sitter 仅在入口范围完全一致时提取同名直接调用。适用域限于这些无嵌套函数、无接收者和名称遮蔽的课堂片段。selection.jsonl 保存所有入口、命中、漏选、多选及精确比较。任一定位差异记失败。完整结果逐项核对 call 证据的文件、起始行和范围，顺序不限。缺项、重复、错误和拒绝均留在总分母。summary.json 仅报告预登记和定位，不含候选表现。

## 复现

在包含 evaluation 与 tests 的目录，使用装有十种 Tree-sitter 语法的 Python，PANEL_TOOLS 指向含 node_modules 的工具目录，PANEL_GRAMMARS 指向受信任的 grammars.py，CWE_GRAMMARS 指向已固定的语法压缩包目录。以下命令中 MODULE 是导出 Inspector 的模块名。冻结重复执行仅核对已有文件。采集写入新文件，复算无需候选实现。

```sh
python -B -m unittest discover -s tests -p test_call_budget_panel.py
python -B -m evaluation.quality.call_budget_panel freeze
sha256sum -c evaluation/quality/results/call_budget_panel/SHA256SUMS
D=evaluation/quality/results/call_budget_panel
python -B -m evaluation.quality.call_budget_panel collect MODULE "$D/raw.jsonl"
python -B -m evaluation.quality.call_budget_panel score "$D/raw.jsonl" > "$D/score.json"
```
