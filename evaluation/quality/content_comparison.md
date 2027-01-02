# 比较的是对象身份还是内容

原有 ast-grep 规则命中整个比较表达式时，用 `object_comparison` 明确想比较的语义。输入仍是源码，求解器不会执行函数。

```java
class Board {
    static boolean matches() {
        int[][] a = {{1}, {2}};
        int[][] b = a.clone();
        return a == b;
    }
}
```

```json
{"expect":"contents","helpers":"locals"}
```

上例应命中 `a == b`。两个根对象不同，内部行共享。实际返回 `false`，按内容比较会得到 `true`，所以 `comparison` 为 `present`。如果在返回前将 `b[1]` 换成 `new int[]{3}`，两种比较都会得到 `false`。此时 `firstDifference.path` 为 `[1,0]`，指向第二行的第一个元素。

- `expect` 可选 `contents` 或 `identity`。实际语义取决于语言和操作符。Java 数组的 `==`、`!=`，JS 系列数组间的 `==`、`!=`、`===`、`!==` 以及 Python 列表的 `is`、`is not` 比较身份。Python 列表的 `==`、`!=` 按内容比较。
- `identityEqual`、`contentsEqual` 始终表示相等性。实际结果 `actual` 和期望结果 `expected` 已应用不等号的取反规则。内容比较要求顺序和嵌套结构一致，忽略相同行是否复用了引用。首个差异可来自长度、形状或数值。
- 选择完整返回表达式或完整 `if` 条件。支持[局部和快照辅助函数](../../docs/object-sharing.zh.md#经过辅助函数的对象)。限普通内置无环数组或列表，数值和加减中间量为 0 到 127。完整证据中保留参与比较或下标推导的这些小整数。精简上下文给出结论及差异路径。未知输入、循环引用和重载语义保留复核。
- `object-comparison` 队列在报告两侧重新计算两个结果。改变操作符、缺失证据或任一侧不符合约定时保留。一次观察得到同样答案不能证明其他输入下也一致。

## 受控题卡

[预先锁定的题卡](content_comparison_plan.md)覆盖 Java、Python、JavaScript、TypeScript、TSX、ArkTS 中 CWE-595 的显式内容比较约定。这个约定是题卡给出的，工具不推断业务意图。

| 集合 | 结果不同 | 结果相同 | 未知留队 | 已判定中错误 |
| --- | ---: | ---: | ---: | ---: |
| 校准 | 24 | 24 | 12 | 0 |
| 留出 | 24 | 24 | 12 | 0 |

共命中 120 个位置。排除 48 个已证明结果相同的候选，保留 48 个结果不一致和 24 个未知。Linux 与 Windows 的评分一致。数字仅适用于这些教学样例。

[原始证据和评分](results/content_comparison/) · [手标与登记](content_comparison_study.py) · [复核测试](../../tests/test_object_comparison.py)
