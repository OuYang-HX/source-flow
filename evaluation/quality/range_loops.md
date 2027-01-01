# 循环之后的值

对启用 [`arithmetic="finite"`](range_finite.md) 的整数过程，支持在选区之前执行普通 `while` 的抽象状态转移。Go 使用只有条件的 `for`。可以组合[返回值](range_helpers.md)、[调用方](range_callers.md)、[下标](tile_index.md)和[条件判定](tone_condition.md)。

```python
from jstring import Inspector, Request

src = b"""def paint(x):
    y = x
    while y < 4:
        y += 1
        if y <= 0:
            continue
        break
    emit(y)
"""
term = b"emit(y)"
start = src.index(term)
policy = dict(selection="argument",argument=0,arithmetic="finite",
              minParameter=-4,maxParameter=4,minAllowed=4,maxAllowed=4)
f = Inspector({"p.py":src}).decide(Request("p.py",start,start+len(term),"guarded_range",policy))
assert f.answer["facts"]["guarded_range"]["below"] == 7
```

每个入口整数都独立保留自己的局部值。条件为假的状态进入后续语句，`break` 离开当前循环，`continue` 回到条件，过程中的提前返回不再抵达选区。辅助函数的临时返回槽在新一轮求值前清空，循环携带的普通局部变量继续保留。

每层单次循环最多 64 趟，最多嵌套四层，仍受共享工作预算限制。某个输入超过上限时整次请求保留复核，不能当作不终止的证明。带标签的转移、Python 的循环 `else` 和重复求值的循环内部观察点仍需复核。见[跨语法与重放测试](../../tests/test_range_loops.py)。
