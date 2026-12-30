# Java 调用接收者与方法选择的独立迁移验收

本组在访问待测引擎前预登记。题面是独立手写的纸张尺寸和图形轮廓计算。只把 UTF-8 源文件作为文本交给 Inspector，不执行、编译或导入目标代码，未采用外部项目、样本或已有题面的答案。原始场景与坐标见[清单](receiver_transfer.json)，其 SHA-256 为 `32ecd5d70c3f5e5470fd9e8f4fbb6093c80f54868b0839d11ee829ddc46fddd5`。脚本只在采集时依赖引擎，复算和模拟单测只需标准库。

## 语言模型

以 Java SE 21 的标准基本类型、普通顶层类和明确给出的包及导入为前提。给定的是选中调用正常返回时的整数事实，不声称所有接收者都非空。显式置空且没有正常实例调用结果时要求退让。方法返回值由手写算式或常量给定，未调用 Java 来获得标签。

- 根据 [JLS 6.3–6.5](https://docs.oracle.com/javase/specs/jls/se21/html/jls-6.html#jls-6.5.2)，先区分作用域内的表达式名与类型名。显式接收者的绑定在调用处判断。相同拼写可能对应不同声明，已结束的块和相邻方法不能为当前调用引入局部名称。
- 依据 [JLS 15.12.1–15.12.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.1) 及 [JLS 5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3)，从静态接收者类型查找可访问的方法，按调用转换和最具体签名选择。变量名、实参运行时的小数值均不能替代类型证明。
- 依据 [JLS 15.12.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4)，表达式限定的静态调用仍会求值接收者，但并不通过这个值动态派发。实例调用则需区分编译期声明和实际选择的实现。参照 [JLS 8.4.3.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.3.3) 判断不可覆写的范围。不把显式快照当成所有可能子类的全集。

## 登记分母

167 个快照中有 163 个多文件快照。186 个查询均选完整调用，含 19 个同一快照的附加位置。若干变形共享数学关系和类声明，不能当作独立抽样。每个位置给出文件、从 1 开始的行号和 UTF-8 半开字节区间。

|类别|位置|要求|
|---|---:|---|
|direct|118|普通声明可确定单一目标、值和返回位置|
|extended|29|语言语义可确定，跨继承或其他扩展形态，作为单独的精度边界|
|open|8|不能确认唯一运行时目标，禁止无依据的单一值断言。非单例区间另计人工复核|
|missing|7|缺少必要声明、签名类型或实际快照信息，保持未决|
|ill-formed|22|声明、访问、调用或绑定不合法，保持未决|
|no-normal|2|显式空接收者上的实例调用没有正常值，保持未决|

一条 open 控制为可枚举的两个不同实例分支，原始两个返回值分别为 9 和 12。即使两个目标都在快照中，也不能证明唯一目标。返回值集合应覆盖两者。其余开放分派不假设已经列出所有具体实现。第三方库、本地编译环境及真实调用者不在输入内。

## 评分和复查

1. 入口为 `Inspector(files).at(file, start, end, facts="inferred_constraints")`。每个快照新建视图，正序按清单快照、规范键序文件和登记调用顺序查询。反序同时反转快照、文件和调用顺序。每个快照初查后反向复查全部位置，核对返回容器和同一输入的结果是否改变。首次记录原样保留，异常只记类型。
2. strict 要求外层文件、选区及作用域尾部的类和方法、complete 和 reasons 一致。确切值须同时给出单例区间和等值有限集。证据包含所选调用点、唯一 callee 的完整声明及唯一 return 的完整表达式，逐文件逐字节核对。相同值不能替代声明身份。各子项另计。多给值与排除实际值分开。
3. 未决要求无区间和有限值残留，并给出理由。可证而未确认记 miss。保护组的保守未知记 withheld，误给确定值记 overclaim。open 的非单例结果记 reviewUnion，须另行说明能否覆盖所有目标。入口异常、错位、缺证、格式异常及复查变化均保留。
4. 接收者使用位置和所绑定名称位置由手工标记生成。181 处有指定的名称锚点。对重复声明等不合法代码，锚点只记录相关词法位置，不声称能调用目标。分别报告证据是否精确定位这些位置和命中角色。方法选对不等于直接给出了接收者绑定证据。此项与 storageType 另列，不参与 strict。
5. 记录新快照第一次调用（含构造）、同快照其他位置首查和复查的纳秒计时，按最近秩报告 p50、p95。反向复查和输入排列仅用于稳定性，不扩大语义分母。所有指标保留原始首轮。

## 复验

```sh
python -B -m unittest discover -s tests -p test_receiver_transfer.py
python -B -m evaluation.quality.receiver_transfer
python -B -m evaluation.quality.receiver_transfer --engine "$DIGEST" --out forward.json
python -B -m evaluation.quality.receiver_transfer --engine "$DIGEST" --reverse --out reverse.json
python -B -m evaluation.quality.receiver_transfer --rescore forward.json
```

重采校验引擎摘要并独占创建新文件。离线复核支持原始 JSON 和无损 gzip。
