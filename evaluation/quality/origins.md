# 0.20 声明访问、返回值来源、形实参绑定与对象大小

[冻结登记和成绩](results/origins/summary.json) · [旧版 0.18](results/origins/baseline-0.18/summary.json) · [旧版 0.19](results/origins/baseline-0.19/summary.json) · [首轮应答索引](results/origins/first.json) · [检视覆盖矩阵](results/origins/overview.csv)

保留原 ast-grep 选择器和 16 项标准查询。三个新增查询按需加载，默认不执行。只读取给定源码，按 UTF-8 半开字节区间定位。所有带假设的结果都保留送审。教学题里的可解数量与安全缺陷准确率分开统计。

## 从一次调用查到哪一个入口参数

```python
from jstring import Inspector

file = "Panel.java"
before = "class Panel {static int size(int left,int right){return "
expr = "Scale.pick(right,left)"
code = before + expr + ";}}"
helper = "class Scale {static int pick(int a,int b){return a;}}"
view = Inspector({file: code, "Scale.java": helper})
args = file, len(before.encode()), len((before + expr).encode())

def query(snapshot):
    return snapshot.at(*args, facts="return_origins")["facts"]["return_origins"]

assert query(view)["origin"]["byteOffset"]["start"] == code.index("right")
new = view.updated({file: code, "Scale.java": helper.replace("return a", "return b")})
assert query(new)["origin"]["byteOffset"]["start"] == code.index("left")
assert query(view)["origin"]["byteOffset"]["start"] == code.index("right")
```

静态调用在每个调用点单独代入形参。沿普通赋值和返回路径保留声明身份。分支汇合后有多个不同来源，返回候选集合并将 `complete` 设为假。即使两个常量文本一样，也不合并不同位置。计算、开放调用、递归和超预算均保留未知。它不能决定入口形参的外部可控性。

跨文件解析统一执行 [Java 成员与类的访问约束](https://docs.oracle.com/javase/specs/jls/se25/html/jls-6.html#jls-6.6)。缓存签名前先校验当前访问者。分别处理顶层类和接口隐式公开成员。同一个包中的 protected 和缺省访问在支持范围内。跨包继承、模块导出等情形没有据此得到额外许可。当前快照有 Java 文件未解析时，跨文件声明退回未知。增删声明、访问权限改变、无关语法损坏和重载见[单测](../../tests/test_java_access.py)。

## 何时需要声明假设

- Python 的 [`call_binding`](call_binding.md) 按[调用规则](https://docs.python.org/3.13/reference/expressions.html#calls)分开处理语法、可确定的容器展开与形参绑定。返回实参的书写位置、绑定次序、形参槽、默认值与缺失等信息。针对[受限的身份装饰器与实例方法](call_binding_targets.md)另有目标声明和隐式接收者证据。不会导入目标模块。动态改写和不可判定的展开保持未知。
- C、C++ 的 [`size_measure`](size_measure.md) 接收完整的 `sizeof`。无契约时给出对象种类、声明、数组维数和指针层数。使用 `Inspector.assess` 提供 `{"models":["ILP32","LP64","LLP64"]}` 可得到明确模型下的字节数。另一个独立问题是 `{"required":"whole-array"}`，按实际对象种类判断是否在度量数组。即使指针与数组在某个模型下的宽度碰巧相等，二者仍有区别。参见 [C11 草案 6.5.3.4 与 6.7.6.3](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)、C++ 草案的[形参调整](https://eel.is/c++draft/dcl.fct)和 [sizeof](https://eel.is/c++draft/expr.sizeof)。

## 分母、失败和空白

| 面板 | 对照 | 本版 |
|---|---|---|
| [Java 声明可访问性](java_access.py) | 0.19 在 124 个合法项上全对，但 91 个保护项有 88 个给出过强结论 | 合法项 124/124，保护项 91/91 均未擅自解析。覆盖普通类、接口、静态导入、限定名与残缺快照 |
| [Java 返回来源](return_origins.md) | 0.18 可定位 60 条调用中的 56 条。无等价的来源集合查询 | 51 个快照中，26 个唯一、8 个候选集合、17 个未知保护分别匹配。另有 8 步历史，7 次更新均与冷启相同 |
| Python 本地调用 | 0.19 旧数量检查给出 19 个同方向粗判断，37 项未决，30 项保护 | 86 个位置有 56 个条件绑定结果，30 个未知保护。另 51 题有 19 个条件结论，32 个保护 |
| C、C++ 度量 | 0.19 在 186 个可比的多模型请求中答对 12 个，174 个未决 | 同组 186 个均符合预期。400 个总请求含 344 个完整结论和 56 个保护。其中 388 个经公开接口重查，12 个另测错误或失效的类型契约 |

[外部 Pylint 对照](public_call_binding.md)有 5 对功能夹具、110 个调用、27 条诊断，其中 26 条相关，涉及 24 个调用。0.19 无结论。现在 4 个调用上的 6 条诊断得到条件性同类证据，20 条未知。86 个未标注调用里 10 个条件相容，76 个未决，额外拒绝为 0。未标注不等同于负例。已查看的挑战和修复后的复测按开发集记账。修订没有增加这套外部样例的命中。65 处未知原因发生变化，诊断等级未变。普通组的 9 个变化也全部属于原来的未知保护组。

[原始试验](results/origins/first.json)单列早期响应。相同内容只存一次，重建时按索引恢复原引擎标识，去掉计时和遍历方向再核对摘要。校验时同时保留旧分数、原语法缺口及未决原因。新找到的边界只追加到独立测试中。旧七轮的 167 份[逐项对照](results/origins/unchanged20.json)保留原有响应，含引擎指纹的文件先验证其本身和派生摘要再比较。

[本轮覆盖](results/origins/coverage.json)只纳入明确要求整个数组、且有数组声明维数的 98 个不同位置，分别在 C 和 C++ 上对照 28 个数组形参和 21 个局部数组。它们支持 [CWE-467](https://cwe.mitre.org/data/definitions/467.html) 的一个条件事实。另 58 个无模型请求和 244 个模型或边界请求不在该分母中。没有根据语法猜测开发者意图，也没有用 Python 的参数个数证明 C 调用栈行为。累计 130/957 个现行编号有练习，其中 79 个限语法，45 个有专项事实，6 个有独立 Java 计分。827 个仍未覆盖。391 个明确点名的语言组合中 300 个待验证。

## 性能

[原始配对测量与分组](results/origins/latency.json)在同一 Linux 环境中交替启动两个版本。100 个函数中只改一个。状态与可达性各为 150 个文件、300 个位置。初始 48 对 PR 的中位数下降 3.23%，P95 却上升 16.09%。保留首轮后扩成 192 对，两个逻辑核各 96 对。单位为毫秒，P95 取排序后第 183 项。各组对照完整返回值摘要。

| 查询 | 0.19 中位 | 0.20 中位 | 0.19 P95 | 0.20 P95 |
|---|---:|---:|---:|---:|
| 增量 PR | 21.709 | 20.663 | 26.361 | 27.304 |
| 状态与约束冷查询 | 140.818 | 139.382 | 162.718 | 164.097 |
| 状态与约束复查 | 7.541 | 6.624 | 10.464 | 10.721 |
| 可达性冷查询 | 126.814 | 126.603 | 144.681 | 150.248 |
| 可达性复查 | 4.128 | 4.080 | 6.315 | 6.824 |

函数枚举仍检查每个节点的预算，省掉非函数输出。标准数据流查询按封闭的返回结构复制容器，其他形状保持递归复制。PR 中位下降 4.82%，状态复查中位下降 12.16%。PR P95 整体增加 3.58%，两组分别从 28.498 到 30.709、从 25.681 到 25.127。各项尾延迟仍需关注。

三台机器分别对 46,177 个源文件和冻结的 590,494 个捕获执行一次分析，再回放 28,881 次模拟改动。两台 Linux 的分析与 PR 回放分别用时 418.174 / 132.606 秒和 721.727 / 243.253 秒。Windows 为 1,189.578 / 517.439 秒。三份逐例账本及增量账本各自的摘要完全一致，沿用既有结果。硬件和后台负载不同，这组耗时不能用来推断操作系统的速度差异。

## 离线复现

在锁定依赖的仓库根目录操作。按照[外部输入说明](call_binding_targets.md)准备 `FIXTURES/official` 和 `FIXTURES/protocols/index.json`。使用源码快照，不编译或执行测试片段。外部源码由提供方分发。对照运行时在单独的空目录中并排放置本版的 `evaluation` 和指定旧版的 `jstring`，分别传 `--reference 0.18` 或 `--reference 0.19`，保持模块及评测协议摘要不变。

```sh
python -B -m evaluation.quality.origins --fixtures FIXTURES --out origins
python -B -m evaluation.quality.origin_evidence first advanced contextual lexical structural portable selected origins
python -B -m evaluation.quality.catalog 467 cpp
python -B -m evaluation.quality.benchmark ../previous .
```

前七个目录均应使用同一候选引擎按照[上一轮协议](selected.md)重放。新结果目录需为空。`state` PR 对照和独立语料详见[三平台记录](results/origins/verification20.json)。
