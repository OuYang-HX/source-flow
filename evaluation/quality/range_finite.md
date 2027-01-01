# 在小整数域检查非线性表达式

给 `guarded_range` 或 `condition_state` 的整数过程契约增加 `"arithmetic":"finite"`。也可以用于整数 SQL 公式投影。入口区间最多包含 256 个整数，每个都参与计算。超出范围或总工作预算不足时返回 `exhausted`。SQL 的 `WHERE` 继续使用键区间求解。

```python
from jstring import Inspector, Request

src = b"def draw(x):\n    emit(x*x)\n"
expr = b"emit(x*x)"
a = src.index(expr)
policy = dict(selection="argument",argument=0,arithmetic="finite",
              minParameter=-4,maxParameter=4,minAllowed=0,maxAllowed=7)
q = Request("drawing.py",a,a+len(expr),"guarded_range",policy)
f = Inspector({"drawing.py":src}).decide(q).answer["facts"]["guarded_range"]
assert (f["reached"],f["below"],f["above"]) == (9,0,4)
```

默认的[区间模式](shade_guard.md)保留一次式和整段输入。有限模式在入口将所有整数分别绑定为常量，之后复用同样的定义、分支、局部调用和返回值分析。任意一个可达输入的中间值超出有符号 32 位，或遇到无法解释的操作，都不会给出完整证明。

- 对 [Python](https://docs.python.org/3/reference/expressions.html#binary-arithmetic-operations) 的 `//` 和 `%` 按向下取整计算。浮点 `/` 留待复核。
- [Go](https://go.dev/ref/spec#Integer_operators)、[Rust](https://doc.rust-lang.org/reference/expressions/operator-expr.html#arithmetic-and-logical-binary-operators)、[Java](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.17.2)、C、C++ 和 PostgreSQL 整数采用向零截断。最小值除以 −1 等超出共同整数模型的情况保留。
- [JavaScript](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Remainder)、TypeScript、TSX、ArkTS 只解释在当前模型内保持整值的 Number 计算。余数采用向零截断，不区分正负零。
- 对计算依赖中的零除数不继续求商。若目标就是判断这个除数能否为零，可选择[除数模式](scale_divisor.md)。

[各语法用例](../../tests/test_range_finite_languages.py)和[边界及重放用例](../../tests/test_range_finite.py)覆盖不同符号的输入、短路条件、相关实参、SQL 投影、全域约束和证据变化。
