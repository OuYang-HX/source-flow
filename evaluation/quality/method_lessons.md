# Java 方法结构与已登记教学问题

在 [原有教学组](lesson_results.md) 上，已知提问类别时，结构证据覆盖 254 个正例，误收 30 个负例。**把所有观察项直接当成告警会误收 516 / 518 个负例**。类别来自离线评分，实际接入时需要调用方提出具体问题。这次没有自动推断类别，亦没有扩大既有七个完整评分编号的口径。

## 查询方式

```python
from jstring import Inspector, Request

method = b"void paint(int n) { if (n > 0) dab(); }"
prefix = b"class Sheet { "
path = "Sheet.java"
source = Inspector({path: prefix + method + b" }"})
start = len(prefix)
request = Request(path, start, start + len(method), "routine_profile", {"group": "control"})
decision = source.decide(request).to_dict()
if decision["reason"] == "solved":
    events = decision["answer"]["facts"]["routine_profile"]["events"]
    # condition 和 unbraced 都带有位置，条件可以继续通过 state,value 查询
```

选中整个有方法体的 Java 方法或构造器，用 `control`、`exceptions`、`switches`、`comparisons`、`calls` 或 `all` 限定问题。跳过嵌套类型和 lambda。返回位置、辅助位置和计数。检视上下文展示前八个观察及省略数。选区、语言或预算不满足时没有可用的部分答案。单方法最多 8,192 个语法节点、256 KiB、64 层和 256 个观察。

`discardedCall` 只表示某条表达式语句直接调用方法，仍可能为 void。`textIdentity` 只涉及字符串字面量或已见的声明拼写。`switchFallthrough` 只描述传统分组正常完成的可能性。缺少类型、条件或控制结构证据时，相应观察可以是未知。不会仅凭形状推断实际可达、作者意图或缺陷。语义背景见 Java 规范的[正常完成](https://docs.oracle.com/javase/specs/jls/se21/html/jls-14.html#jls-14.22)、[引用比较](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.21.3)和[异常检查](https://docs.oracle.com/javase/specs/jls/se21/html/jls-11.html#jls-11.2.3)。

## 首次回放

[预登记](method_lessons_plan.md) 与 [评分实现](method_lessons.py) 在求解器改动前冻结。使用 [NIST SARD #111](https://samate.nist.gov/SARD/test-suites/111) 的 395 份原文件，1,897 处方法全部产生结构结果，含 9,493 个观察和 2,524 个布尔条件。15 组内 828 个有标方法参与评分，另有 654 个无标方法，其中 620 个有任意已登记事件。组外 415 个方法只计规模。沿用旧分区，此前看过的留出组不能当作新盲测。

| 分区与判定 | TP | FP | FN | TN |
| --- | ---: | ---: | ---: | ---: |
| 全部，原同号匹配 | 38 | 0 | 272 | 518 |
| 全部，指定类别的证据 | 254 | 30 | 56 | 488 |
| 全部，原匹配或指定证据 | 254 | 30 | 56 | 488 |
| 全部，再纳入该类别未知 | 276 | 62 | 34 | 456 |
| 全部，任意类别证据 | 310 | 516 | 0 | 2 |
| 全部，任意证据或原匹配或任意未知 | 310 | 516 | 0 | 2 |
| 校准，原匹配 | 10 | 0 | 70 | 144 |
| 校准，指定证据 | 70 | 9 | 10 | 135 |
| 校准，再纳入未知 | 70 | 9 | 10 | 135 |
| 留出，原匹配 | 28 | 0 | 202 | 374 |
| 留出，指定证据 | 184 | 21 | 46 | 353 |
| 留出，再纳入未知 | 206 | 53 | 24 | 321 |

54 个对应类别未知全在留出组。把它们纳入待审多保留 22 个正例和 32 个负例。所有 30 个直接误报都来自宽泛的调用语句观察。56 个未被证据命中的正例中，异常处理、控制臂各 17 个，真假条件各 11 个。原 38 个命中全部保留。未知和误报都计入 [原始分项](results/method_lessons/checks.json)。

Linux 单次输入校验与准备 1,584.83 ms，初始化、解析及方法结构查询 392.89 ms，条件检查 1,736.37 ms。只计该次运行，无速度对照。复算用 `python -m evaluation.quality.method_lessons`，新采集另加 `--archive <原压缩包> --capture <新目录>`。只解析源码，留存字节位置、类别与三值结果，不存教学源码。
