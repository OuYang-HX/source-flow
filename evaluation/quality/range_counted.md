# 计数循环后的整数状态

在 `guarded_range` 和 `condition_state` 的契约中显式指定 `"arithmetic":"finite"`。输入是一个有上下界的整数参数。求解器只读语法树，对每个初始值维护局部变量和控制流，不调用目标项目。

例如在 `emit(y)` 上询问 `selection="argument"`、`argument=0` 的值是否落在 0 到 3 之间。

```java
class Palette {
    static void draw(int x) {
        int y = 0;
        for (int i = 0; i < x; i++) { y += i; }
        emit(y);
    }
}
```

当 `minParameter=-2`、`maxParameter=4` 时，七个输入依次得到 0、0、0、0、1、3、6。最小值为 0，最大值为 6，仅 `x=4` 超过上限。十种写法使用[同一组预期](../../tests/test_range_counted.py)。

## 转移语义与边界

* Java、C、C++、JavaScript、TypeScript、TSX、ArkTS 取新声明的可写计数器。Go 支持带 `:=` 的[三段式循环](https://go.dev/ref/spec#For_statements)。条件每轮重读，正常走完或 `continue` 后更新，`break` 和提前返回不执行更新。
* [Python 的 for](https://docs.python.org/3/reference/compound_stmts.html#the-for-statement) 接受可确认的内建 `range` 一到三个实参，包括固定非零负步长。区间端点只求一次，迭代变量与内部游标分离。空区间不会凭空产生局部变量的值。
* [Rust 整数区间](https://doc.rust-lang.org/reference/expressions/loop-expr.html#iterator-loops) 支持 `start..stop` 和 `start..=stop`，循环内绑定只读。除 Python 外，退出后不能继续读取循环声明的绑定。

沿用[有限域](range_finite.md)与[条件循环](range_loops.md)的限制。初始域最多 256 个整数，每层最多进入循环体 64 次，最多嵌套四层，另有共享工作量上限。无法确认的遮蔽、未知迭代器、溢出或预算用尽均保留待复核。普通调用观察仍要求在循环外。以上是功能回归，未增加独立 CWE 计分。
