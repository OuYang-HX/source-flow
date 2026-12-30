# Java 基本类型调用的证据与回归

此次 QA 为代码审查后的定向测试。先读调用和数值分析的四个模块差异，再写独立课堂表达式，在首次查询前锁定[题面、精确选区及预期](dispatch_review.json)。只把 Java 画板函数作为 UTF-8 文本提交给公开 Inspector，没有运行、编译、导入或连接任何样例。各语义维度来自同一组简短函数的变形，不能据此估计普通工程总体准确率。

## 预登记与判定

- **340 个快照**各有一个手工预期的主表达式。276 项有单一正常数值，64 项要求退让，包括签名不适用、声明不足、不合法字面量和无正常值的控制项。原清单用 valid 区分这两组，不等同于程序通过完整 Java 编译检查。
- **527 个查询位置**包括上述 340 项和 187 个嵌套位置。187 项仅做缓存顺序对照。没有给它们补作语义标签。每个快照先后查询各位置的 inferred_constraints，再用相反次序回查。另取主表达式的 integer_state、state。逆序轮同时反转快照和选区顺序，在首次查询前也取这两个辅助事实。
- **按值记分**检查下界、上界和可选有限值集合。精确时边界与标签相同，若有集合亦须相同。比真值宽且包含全部结果记 broad，遗漏实际值记 wrong。预期有值但未确认记 miss。保护项拒答记 withheld，错误确定记 bad。第一个选区单独计分，异常也保留。
- **按位置记分**另核对 11 个带不同层数括号的返回操作数，包括零层对照。要求 role=return 在原始字节串中精确覆盖整个返回表达式，并核对文件。静态类型缺失和辅助事实独立记录，不改变原值分母。

依据 [JLS 5.3](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.3)、[严格调用适用性](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2.2) 与 [JLS 15.25](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.25)，用手写的八种基本类型恒等和拓宽关系、常量可表示范围及各重载返回标号生成预期。浮点比较样例还区分整数拓宽为浮点后不能精确表示的值。所有标题、值和表达式均由本组独立构造。

## 首轮观察

|引擎|精确 / 276|较宽|错误值|有值未决|保护按约退让 / 64|保护误断|返回位置精确 / 11|
|---|---:|---:|---:|---:|---:|---:|---:|
|pathsrelease|170|9|0|97|3|61|0|
|split28|191|9|0|76|54|10|11|
|leaf28|191|9|0|76|54|10|11|

从 pathsrelease 到 split28，35 个原未决主位置恢复精确值，51 个原错误确定的保护项恢复退让。另有 14 个原精确值变为未决，10 个原错误保护项仍被判为确定。未发现新增错误值或新增错误确定。九个浮点比较分支均给出较宽的两值集合。13 个同名类、接收者遮蔽和相近名称对照中有 3 个精确、10 个保持未决，两版一致。新版有一个确定值缺少静态类型，count-24 的数值为 24，storageType 为空。

两个方向上，split28 和 leaf28 的全部 527 个主辅位置应答及两个辅助事实逐字段相同。各版自身正反序应答相同，复查 changes 均为空。这一结论限于已登记的选区及访问顺序。入口优化是否加速需要独立的重复性能试验。

### 四个短退步与嵌套边界

表中是从清单摘取的实参，各重载函数只返回自己的固定标号。全部场景的原始字节偏移见清单 queries 的第一项。

|编号|唯一形参|实参|理由|
|---|---|---|---|
|solo-flt-negative|float|`-0x1p-1f`|合法的十六进制浮点字面量及一元负号|
|solo-ternary-small|byte|`true ? (byte)2 : (true ? 1 : 2)`|内层是值 1 的 int 常量表达式，可由 byte 表示|
|solo-ternary-not-small|int|`true ? (byte)1 : (false ? 1 : 128)`|内层 int 常量值 128 超出 byte 范围，外层为 int|
|solo-constant-negzero|byte|`true ? (byte)1 : (int)-0.0`|转换后的 int 常量值为 0|

另 10 个退步来自 depth-solo 和 depth-mixed 家族各 20、23、24、25、31 层的恒等调用。嵌套过深可以保守退让，建议把证明深度耗尽与签名不适用分开报告。不能将有效实参的类型归结为某条已选执行路径的数值。

### 十个未消除的保护误断

- 8 项给 tone(int) 的实参均是局部写入或更新，两版都得到 [4]。其中 bad-assign-narrow 是 int 接收 long，bad-assign-bool 是 int 接收 boolean，bad-compound-bool 是 int 加 boolean，bad-assign-unknown 缺少右侧调用声明，bad-assign-nested 的内层调用签名不适用，bad-assign-final 与 bad-increment 改写已初始化的 final 局部，bad-assignment-unread 对未赋值局部做后置更新。
- bad-float-over 以超出 float 字面量范围的 `1e999f` 调用 tone(float)，结果 [6]。bad-literal-char 用多字符 `'AB'` 调用 tone(char)，结果 [3]。
- 对于这些未完成或不满足 Java 静态语义的文本，误断指本次审查预期拒答却返回了确定值。它们没有符合题设的独立运行时整数真值。若约定输入已经编译器验证，应将这些项解释为残缺改动的保护问题。
- 通用改进方向是在类型查询中分开记录目标存储类型与实参表达式有效性。赋值还需证明右侧类型和赋值转换，更新需检查可写性和原值可读性。按需校验当前字面量的实际范围和字符数，证据不足时退让，保留类型推断与数值运算各自预算。

## 时间与边界

首轮同一单核下低优先级执行，单位为毫秒。每行含 527 次位置首查，普通组 266 个位置，深嵌套组 228 个位置，余下 33 个为调用栈和调用总数控制。首查不计 Inspector 构造及辅助事实时间。逆序预热了辅助事实，不能直接当作正序的独立冷测。

|引擎与顺序|首查 p50|首查 p95|首查总计|普通组 p95|深嵌套组 p95|
|---|---:|---:|---:|---:|---:|
|pathsrelease 正|0.347|2.089|355.76|0.577|3.048|
|pathsrelease 逆|0.266|1.888|279.96|0.456|3.418|
|split28 正|0.434|3.266|473.12|0.650|4.817|
|split28 逆|0.307|3.138|349.18|0.538|4.419|
|leaf28 正|0.375|3.401|546.85|0.546|6.967|
|leaf28 逆|0.249|3.174|399.87|0.418|6.015|

leaf28 的中位数和普通组 p95 较低，首次采集的深嵌套组耗时和总耗时较高。每个版本只登记一轮双向测量，保留启动和调度波动，不能单靠这张表归因。

## 复算与重采

[冻结清单](results/dispatch_review/registration/lock.sha256) SHA-256 为 `d62fca909342c5897af42e09ffb00d3aa5e8d494bac9be3dcddde93741adeeac`。[场景清单](dispatch_review.json) SHA-256 为 `c7a4b7085ad193288703156c78752a5053636172a5bf29216cb5f7bbbfe6af55`。生成脚本和原始采集器以只读文本归档。四份引擎差异文件只留登记摘要，不随数据发布。题面发生器在预登记前遇到没有合法目标的重载组合，该组合以退让标签保留。之后未改题和计数。

[六份原始记录及汇总](results/dispatch_review/history.json)包含每次采集的引擎摘要、原始及压缩文件摘要、按位置变化与时间。details 中的分类顺序依次为 pathsrelease、split28、leaf28。三版的首次响应均以无损 gzip 保存。离线复算使用标准库，在根目录执行以下命令。

```sh
python -B -m evaluation.quality.dispatch_review
python -B -m evaluation.quality.dispatch_review --rescore evaluation/quality/results/dispatch_review/leaf28-forward.json.gz
```

重采需配置对应冻结引擎及语法解析依赖。替换 arm 的值可重采另外两版。公开脚本沿用原始查询次序，若入口异常只保存异常类型。输出文件独占创建，按 answerDigest 和 changes 对照，不比较纳秒计时。

```sh
python -B -m evaluation.quality.dispatch_review --arm leaf28 --out leaf-new.json
python -B -m evaluation.quality.dispatch_review --arm leaf28 --reverse --out leaf-new-reverse.json
```
