# 循环中每次到达调用的参数

对传入整数的画图函数，假设 `emit` 每次都能正常返回且没有副作用。普通检视不会自行作这个假设。已有 ast-grep 命中若选中 `emit(y)`，可给 `guarded_range` 传入以下契约。

```json
{"selection":"argument","argument":0,"observer":"emit","arithmetic":"finite",
 "minParameter":-2,"maxParameter":4,"minAllowed":0,"maxAllowed":3}
```

```java
class Palette {
    static void draw(int x) {
        int y = 0;
        for (int i = 0; i < x; i++) {
            y += i;
            emit(y);
        }
    }
}
```

* 七个输入中四个会到达这个位置，`reached=4`。四个序列依次为 `[0]`、`[0,1]`、`[0,1,3]`、`[0,1,3,6]`，合计 `observations=10`。
* `below` 和 `above` 按次数计。仅一次超上限，`firstViolation` 给出 `{"input":4,"visit":4,"value":6}`。首先按原始输入排序，再按实际到达的先后从 1 计数。中间被跳过的轮次不计入。
* `pieces` 中相邻且序列完全相同的输入合并为一段。未到达的输入留空，不写入段。若选择 ast-grep 捕获的完整实参，改用 `"selection":"capture"` 并移除 `argument`。
* `range-change` 逐输入比较整个序列，计数和极值碰巧相等时仍可定位换序。给模型的 `integerChange.first` 仅提供首个差异值与序号，一侧没有对应到达时为 `null`。

支持[计数循环](range_counted.md)与条件循环，可嵌套、提前返回、跳出或跳过。会分析所选循环在调用之后的语句，后续写入可改变下一轮的值。仅处理一个直接命名的观察位置，可启用 `helpers="locals"`。不展开调用方。没有一次到达、名字不匹配、其他效果不明、参数求值有问题或超出有限域、循环及总计 4096 次观察等预算时，保留待复核。对可能改变状态或终止的实际调用，请勿套用该契约。

[十种语法与边界测试](../../tests/test_range_visits.py) · [顺序变化与证据回放](../../tests/test_visit_change.py)
