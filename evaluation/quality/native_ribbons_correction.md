# C 单实参定位勘误

[第一次回放](results/native_ribbons/checks.json)用已冻结的题目和定位式，C 为 0/120，C++、Rust 各为 120/120。C 的 40 个正例全部漏掉，另有 40 个普通负例和 40 个未知保护问题未到达。三种语言原本共 320 个候选，80 个无标。该结果保持可回放。

在无关小例 `void plot(int a) { mark(a); }` 上，ast-grep 0.51.4 用 `run --lang c --debug-query=ast -p '$F($X)' --stdin` 把模式读成 `ERROR / macro_type_specifier`。同样文本在 C++ 被读成 `call_expression`。给 C 模式加语句上下文后，必须只选 `call_expression`，以免转换成整条语句的范围。以下独立例子应当命中 `stamp`、`blend`、`tone`、`adjust`，排除零实参和双实参，且保持嵌套位置的完整表达式。

```c
int canvas(int width) {
    stamp(width);
    int part = blend(width+1);
    mix(2, 3);
    blank();
    return tone(adjust(part));
}
```

[第二次采集](native_ribbons_fixed_study.py)只替换 C 的定位模式，并沿用原引擎、原题目、原分母和原始计分函数。C++、Rust 复用首次回答，离线核对所有字段相等。计时只列 C 新采集部分。新增定位收益与求解器收益分开统计。
