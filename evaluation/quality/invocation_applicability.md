# Java 单个候选声明的调用适用性

## 首轮前约定

完整输入和标签均独立手写，使用无副作用的尺寸、画布与计数表达式。快照由 1 到 2 个 Java 文本组成，查询 1 个完整的调用表达式。不存在真实服务、系统接口、内存行为或实际类路径。部分保护项刻意只给出不完整的声明或不可适用的调用。所有分析都是显式文本上的静态查询。题目不编译、不导入、不执行。

按 [JLS 21 §5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3) 和 [§15.12.2.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2.2)，固定参数数目的非泛型候选需要逐位置核对实参。仅有一个同名声明不能保证可调用。实参与形参均为基本类型时，本组只接受恒等与[拓宽转换](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.1.2)。赋值时可能允许的整数常量隐式窄化不能移入方法调用。boolean 与整数没有这一关系。实参声明类型、数值提升和显式转换逐例手标，独立转换表核对每个位置。题面含浮点形参时仅考察基本类型转换和返回的整型常量，不从任意浮点计算推导精确整数。

[§15.25](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.25) 要求先使用两个结果臂确定数值条件表达式的静态类型。byte 与 short 的组合得到 short。较窄基本整型与可在其范围表示的 int [常量表达式](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.29) 形成选择时可保留窄类型。分支是否会被选中不改变这一检查。普通局部的已知整数值与编译期常量分开。方法结果的静态类型来自适用声明，不能用推导出的单次返回值代替。

手工按正常求值求出选定调用的整数集合。布尔值允许两种赋值，重复读取同一变量保持关联。未知整数仅用于能手工确定结果集合的比较和全域未知对照。无法唯一证明输入的完整适用性时不允许给出确定结果。

## 固定分母

共 82 个独立快照、82 个调用点。固定清单为 UTF-8 排序键紧凑 JSON，无尾换行，SHA-256 为 `1950344acfdc11c3dc4482fc9150c80962def25ecd1261508a9f1e441cbc6e2d`。所有题统一封存。题目是有意构造的语法对照，不代表任意工程中的分布。

|类别|调用点|要求|
|---|---:|---|
|有确定整数域|41|数值、储存类型、选区、目标和返回位置均可核对|
|不适用|31|不允许声称有已绑定的外层目标、返回点或确定值|
|证据不足|8|区分内层错误、未提供的声明与方法体未封闭|
|整型全域|2|合法静态绑定可以保留，无额外收窄时必须拒答值域|

有确定整数域组含 41 个外层调用与声明、43 个外层返回表达式、12 个数据依赖内层调用、10 个去重内层声明和 10 个去重内层返回表达式。按文件名、从 1 起的行号、UTF-8 字节半开区间和角色逐项比较。返回点指 return 后面的整个表达式，不含关键字和分号。角色相同且位置完全相同才可合并。重复读取同一声明不合并不同调用点。

## 评分

唯一查询为 `Inspector(sources).at(file,start,end,facts="inferred_constraints")`。逐个快照新建 Inspector，立即复查同一点。逆序另开进程，按题号还原答案。首答、异常类别、同点复查变化和时间均留档。冷测包含构建和首次查询。时间与评分无关。原始回答按题号排序计算摘要。

* 只将 complete 为真、无理由、整型储存类型正确且返回值集合和区间精确、无未决调用、全部必要证据齐备的有解题计作严格通过。有限集合允许非连续值。单纯的连续区间需要与真值集合逐值相等。保守多值、遗漏值、拒答、元数据缺失分开记录。
* 使用 required 标出主调用、完整目标与直接返回位置，inner 标出对值有贡献的内部调用。decision 表示只参与分支选择，optional 表示仅求值、合法部分证据或边界上的书面调用点。这两类可以报告，不能抵消必需位置缺失。位置超出许可集合为错误。证据是一组位置，不声称携带动态上下文中的逐边值。
* 对保护项要求未完成、有理由、无残留数值，且没有未获许可的目标或返回位置。已知合法的内层声明、语法上的调用地点和单独类型提示可以保留。声明缺失和参数本身不适用单列。拒答不会给已有明确解的调用加分。所有未对齐、错误、未决及多报都保留在分母中。

## 重放

独立评分模块、清单与模拟单测只依赖 Python 标准库。测量需使用预先登记的引擎，脚本核对内容摘要后才会查询。旧侧 return28 的引擎为 `ab35c7b7e50c314df2f9615d58861b728e7332d64bb8757a2ccf87ee14562af8`。归档重算接受 JSON 或 gzip 压缩的相同字节。

```sh
python -B -m evaluation.quality.invocation_applicability
python -B -m unittest discover -s tests -p test_invocation_applicability.py
python -B -m evaluation.quality.invocation_applicability --engine "$DIGEST" --out forward.json
python -B -m evaluation.quality.invocation_applicability --engine "$DIGEST" --reverse --out reverse.json
python -B -m evaluation.quality.invocation_applicability --rescore forward.json
```
