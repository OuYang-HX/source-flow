# 从赋值和返回处提问

`guarded_range` 的 `selection="value"` 接受普通调用实参、局部初始化式、简单赋值的完整右值和完整返回表达式，也接受 Rust 函数体末尾的隐式返回表达式。按原方式给出 `minParameter`、`maxParameter`、`minAllowed` 和 `maxAllowed`。仅接受调用实参时仍可用 `selection="capture"`。

```java
class Palette {
    static int shade(int x) {
        int tone = x + 2;
        if (tone < 0) return 0;
        if (tone > 6) return 7;
        tone = tone + 1;
        return tone;
    }
}
```

在输入 −20 到 30、允许区间 0 到 7 的契约下，选择 `x + 2` 会看到 51 个输入，值域 −18 到 32。选择 `tone + 1` 或末尾返回的 `tone` 则只有 7 个输入，值域 1 到 7。早退分支的返回值只属于各自的返回点。

[下标](tile_index.md)和[除数](scale_divisor.md)同样可用于这些位置，仍然只需传入输入边界。选中完整的 `colors[i]` 或 `12 / (i - 3)`，无需选择包围它的声明语句。无法确认的写入目标、表达式片段、非局部写入和有未解释副作用的前缀留给复核。`context`、`statementSite` 记录非调用选区的归属，队列会核对选中表达式的位置。见[测试](../../tests/test_range_locations.py)。
