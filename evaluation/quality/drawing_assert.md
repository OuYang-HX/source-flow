# 有哪些输入会使断言失败

在 [condition_state](tone_condition.md) 中将 `property` 设为 `can-fail`。假设断言已启用。`present` 表示至少一个到达输入的条件为假。若所有到达输入都令断言为真，则为 `absent`。没有到达输入、存在消息参数或无法确认目标时保留复核。

| 语法 | 精确选区 |
|---|---|
| Java | `assert x > 0;` 整句 |
| Python | `assert x > 0` 整句 |
| C、C++ | `assert(x > 0)` 整个调用 |
| Rust | `assert!(x > 0)` 整个宏调用 |

```python
from jstring import Inspector, Request
src = b"def show(x):\n    if x < 0:\n        return\n    assert x > 0\n"
term = b"assert x > 0"
start = src.index(term)
q = Request("panel.py",start,start+len(term),"condition_state",
            dict(property="can-fail",minParameter=-12,maxParameter=15))
f = Inspector({"panel.py":src}).decide(q).answer["facts"]["condition_state"]
assert f["falseCount"] == 1 and f["firstFalse"] == {"input":0}
```

对普通局部整数，支持[本地调用](range_callers.md)、早退和[值函数](range_helpers.md)。C 与 C++ 以无预处理指令的教学文件和给定的断言语义为限。Rust 限定为单个带括号的 [`assert!`](https://doc.rust-lang.org/std/macro.assert.html)，用 Tree-sitter 将参数按条件重解析，保留原始操作数的行号和字节位置。不会编译文件、加载宏或推断实际构建选项。已有 Java、Python [断言开关模型](assertion_plan.md)仍独立使用。

## 练习与限制

[冻结计划](drawing_assert_plan.md) · [采集](results/drawing_assert/checks.json) · [各语法层](results/drawing_assert/layer.json) · [回归](../../tests/test_condition_assertions.py)

20 个结构模板对应 5 种语法。每个拆分中 20 个可失败、20 个不可失败的标签均吻合，10 个未解释的保护样例全部保留。Linux 与 Windows 评分摘要相同。包含 8 个额外未标注命中后，复核队列为 108 条中的 68 条。C、C++、Rust 三格增加了条件事实。Java 和 Python 保留原证据。这里只检验 [CWE-617](https://cwe.mitre.org/data/definitions/617.html) 涉及的局部可失败条件，不推断外部触发能力或影响范围。
