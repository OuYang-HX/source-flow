# 同文件整数辅助函数

已有 [guarded_range](shade_guard.md) 请求可以在调用实参模式下显式增加 `"helpers": "locals"`。只读当前文件，识别直接调用、多个整数实参、嵌套调用和提前返回。默认仍不展开辅助函数。SQL 过滤模式不接受这个选项。

```java
class Palette {
    static int clamp(int tone) {
        if (tone < 0) return 0;
        if (tone > 7) return 7;
        return tone;
    }
    static void draw(int x) { emit(clamp(x)); }
}
```

选中完整的 `emit(clamp(x))`，契约为

```json
{"selection":"argument","argument":0,"helpers":"locals",
 "minParameter":-20,"maxParameter":30,"minAllowed":0,"maxAllowed":7}
```

51 个整数输入都可到达，得到的最小值和最大值分别为 0 和 7。将上方第二个条件改为 `tone > 8` 后，有 1 个输入超过上界。计数单位始终是入口参数值。给定的入口范围、原始整数类型和局部绑定都是判断前提。

每次调用从独立的参数槽开始。形参都沿用同一个入口变量的分段仿射表达式，因此 `offset(x,5) - offset(x,1)` 可以保留两次调用间的相关性。短路条件中的调用只在到达对应子表达式时计算。一个可达分支没有返回整数、存在不明副作用、调用递归或签名不唯一时，保留复核。

`program` 保存匿名的参数传递和返回指令。`calls` 给出静态展开的调用处、定义处、参数个数和深度，包含并非所有输入都执行的调用。队列重放每个子程序并校验子区间恰好覆盖其入口。简报仅展示调用数及最多八个调用行号。

此模式限于单文件内的普通函数或同一 Java 类的静态方法。入口只有一个整数参数，辅助函数允许 1 到 8 个。文件最多 256 KiB、8192 个语法节点，最多 6 层辅助调用、24 次静态展开、128 条程序指令。超出范围返回未知。见[跨语言用例](../../tests/test_range_helper_languages.py)及[分支与证据回归](../../tests/test_range_helpers.py)。
