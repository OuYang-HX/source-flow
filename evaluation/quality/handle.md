# 0.86 · 沿副本和辅助函数追踪句柄

[固定配方](handle_cases.md) · [定位规则](results/handle/calls.yml) · [评分](handle_study.py) · [原始观测及时间](results/handle/checks.json)

给 `handle_state` 一个完整的使用调用，显式说明哪三个函数分别代表获取、使用和释放。适合在检视教学样例时把资源协议与函数实现分开。下例只读取源码。约定 `issue` 每调用一次就产生全新的抽象句柄，即使请求数字相同也如此。三个占位函数的函数体仅约束语法形状。

```python
from jstring import Inspector, Request

src = """def issue(n): return n
def retire(n): pass
def color(n): pass
def close_copy(a):
    b = a
    retire(b)
def paint():
    x = issue(4)
    y = x
    close_copy(y)
    y = issue(4)
    color(x)
"""
start = src.encode().rindex(b"color(x)")
options = dict(model="released-use", acquire="issue", use="color", release="retire")
request = Request("panel.py", start, start + len(b"color(x)"), "handle_state", options)
reply = Inspector({"panel.py": src}).decide(request).to_dict()
```

上例 `released-use` 为 `present`，因为 `x` 仍指向被释放的第一份句柄。`lost-reference` 为 `absent`，因为给 `y` 赋新值没有覆盖掉未释放句柄的最后一个引用。后者只问到所选使用点为止是否有过这种覆盖，不考虑函数退出。

调用 `review` 时用 `--match --facts handle_state --contract '{"model":"released-use","acquire":"issue","use":"color","release":"retire"}'`。结果的 `events` 用编号表示身份和局部槽位。`sites` 记录从调用点到具体操作的行号与 UTF-8 半开字节区间。简报只给获取、关键操作和所选使用的位置，完整轨迹在原报告中。

## 边界

支持 Java 静态方法、JavaScript、TypeScript、TSX、ArkTS、Python、Go、C、C++ 和 Rust 的小型单文件直线函数。调用按值传递，假定绑定稳定、无外部别名、没有隐式释放且正常返回。辅助函数可以复制、按指定顺序调用其他函数、返回某个实参或其副本。每次查询用形参编号记录一次辅助函数的有序效果，再在各调用点代入实参身份。外层函数可获取及覆盖。遇到不支持的分支、计算实参、递归、同名歧义或间接调用，保留未知。SQL 未纳入。

最多读取 256 KiB、8192 个语法节点，每个函数最多 2048 节点、48 条语句、8 个形参。限制为 16 个辅助函数、6 层调用、32 次获取、96 个事件、256 个证据位置，另设 8192 个工作单位及原调用绑定上限。超限为 `exhausted`，不会输出截断的结论。

## 受控练习

在绘图例子中将抽象句柄假设为不能重复获取、不能隐式回收的文件句柄。分别练习 [CWE-910](https://cwe.mitre.org/data/definitions/910.html) 的关闭后使用关系和 [CWE-773](https://cwe.mitre.org/data/definitions/773.html) 的最后引用丢失关系。没有读写文件、运行目标或根据 API 拼写推断语义。实际描述符复用、系统调用失败、资源管理器和运行期所有权规则均需另查。

| 问题 | 标注 | 原定位 FP | 按问题保留 TP / FP / FN / TN | 保护题保持未知 |
| --- | ---: | ---: | ---: | ---: |
| 已释放后使用 | 120 | 40 | 40 / 0 / 0 / 40 | 40 / 40 |
| 最后引用被覆盖 | 120 | 40 | 40 / 0 / 0 / 40 | 40 / 40 |

每个问题、每个分区均有 20 个正例、20 个反例和 20 个保护题。十种语法复用同一组配方，不能视作独立项目样本。对照手算标签，并从保存的事件重放状态和核对源码位置。ast-grep 共定位 1310 个调用，全部 240 个标注位置均命中。另 1070 个位置没有标签，不参与准确率计算。在标注位置按 `present` 或未知保留的模拟队列为 160 项。Linux 单次批处理 240 题分别用时 177.1、118.3、119.8 ms，包括为每题创建 Inspector，未计定位、压缩和评分。可运行 `python -m evaluation.quality.handle_study` 离线核对。
