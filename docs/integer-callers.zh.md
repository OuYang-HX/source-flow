# 从 ast-grep 命中跨文件回到调用方

需求是核对某个实参在实际传入的整数范围内能否超界。在 `guarded_range` 或 `condition_state` 中使用 `"callers":"snapshot"`。如还要计算辅助函数的返回值，可以同时启用 `"helpers":"snapshot"`。只需提供相关源码和命中位置，入口从声明和调用关系反向定位。

## 三个文件的一次 PR

运行以下命令需要可执行的 ast-grep。可以用 `AST_GREP` 指定路径。

```sh
uv run --no-sync python -m examples.linked_shade
```

[示例](../examples/linked_shade.py)用[原有规则](../examples/shade_capture.yml)在 `Palette.java` 里选中 `emit(2, Ink.shift(x))` 的第二个实参。因为命中文件逐字节相同，两侧复用同一条匹配记录。传入两版源码时，`Ink.java` 提供加一操作，只有 `Board.java` 的入口判断由 `tone > 6` 改为 `tone > 7`。

| 观察 | 修改前 | 修改后 |
| --- | ---: | ---: |
| 通过入口条件的输入 | 8 | 9 |
| 超出 0 到 7 的输入 | 0 | 1 |
| 输入 7 的第二个实参 | 未到达 | 8 |

[规则计划](../examples/linked_shade.json)使用 `range-change`。模型摘要里的 `integerChange.first` 会指出新增到达的输入 7。常规队列 `guarded-range` 则关注有无超界或未知。两个队列都要求先回放证据。

## 怎么阅读路径

* 从被选中的函数向上查找直接调用。入口可无参或有一个有界整数形参，中间过程可有一到八个位置参数。遇到 `paint(x,2*x)`，两个值一起进入下一帧，共享同一个原始 `x`。同一个过程的不同调用不会被交叉组合。
* `routes` 按从入口到观察位置的方向列出调用。每帧有 `sourceFile`、`sourceName`、`targetFile`、`targetName`、调用位置与传参程序。`reachedByRoute` 分开统计各路径上的输入数。`reached` 统计路径与输入的组合。两条路径都能传入 3 时会分别计数。
* [辅助函数](integer-helpers.zh.md)按声明所在的文件绑定。模型摘要 `callerSites` 列出每条路径的调用文件和行号，`helperSites` 单列求值所用的返回函数。
* 当前快照是显式约定的分析范围。Java 支持纯方法类和显式导入，Go 按同目录同包，C 与 C++ 要求可见原型或定义，Python 和四种 ECMAScript 语法按相邻模块，Rust 需唯一的 `main.rs` 或 `lib.rs` 及其直接文件模块。多态派发、间接调用和外部入口未枚举。
* 上限为八条路径、每条六层、128 个候选函数，另有文件与求解预算。没有确认到直接调用、存在不能解释的同名使用、递归、跨出支持范围或超预算时保留复核。结论只适用于提供的源码与指定输入域。不能由此推断整个部署的来源是否可控。

[Java 调用链与 PR](../tests/test_range_reverse_java.py) · [Python 与 ECMAScript 导入](../tests/test_range_reverse_modules.py) · [Go、Rust、C 与 C++](../tests/test_range_reverse_native.py)

## 无参入口和跨版对齐

假设 `draw()` 调用 `view(2)`，另一个入口 `shade(x)` 调用 `view(x-10)`。当 x 取 10 到 12 时，合计四种输入情况，第一条路径占一种，第二条占三种。`inputCountByRoute` 和 `reachedByRoute` 分别说明每条路径有多少初始情况、多少抵达。无参入口的输入、区间首尾在 JSON 中均为 `null`。要求拿入口整数作参考的契约遇到无参入口会保留未知。

`callers="snapshot"` 下，若每条路径的调用文件、声明名、目标文件、目标声明名和参数个数逐层唯一对应，`range-change` 和 `condition-change` 会按路径比较。同一源文件的方法调整顺序不影响结果。各路径的计数保留在 `integerChange.routePairs`，首个差异附带从零开始的 `beforeRoute` 和 `afterRoute`。两条调用链上的变化不会互相抵消。

重名路径、只有一侧存在的入口和不能确定的绑定继续保留。普通顺序调用前面还有一次不能确认效果的调用时，后续到达也不能自行假设。旧的同文件模式仍不按源码顺序强行配对。

[十种语法的无参入口](../tests/test_range_constant_roots.py) · [多路径配对与回放](../tests/test_range_route_changes.py)

## 规则匹配的是具名方法

假设命中的是 `canvas.emit(3, tone+1)`，并且规则或检视人可以确认取出 `canvas.emit` 本身不会跳过调用、抛出异常或改变输入。在 `guarded_range` 中对第二个实参使用如下契约。

```json
{"selection":"capture","receiver":"qualified","minParameter":0,"maxParameter":6,"minAllowed":0,"maxAllowed":7}
```

对 0 到 6 的七个入口值，第二个实参取 1 到 7。`integer_contract` 和 [整数输入影响](input-influence.zh.md) 也可加 `"receiver":"qualified"`。十种过程语法支持一个简单名称加点和成员名，C++ 与 Rust 还可选 `Canvas::emit`。这项声明只用于选中调用，助手、调用方仍按原有规则解析。默认继续要求直接调用。

输出 `receiverSite` 包含接收者、成员的源码位置，以及由两者名字和运算符计算的标识。若 PR 换了接收者或方法，不能因参数相同而按相同调用暂放。此处只观察调用前的实参，无法推断运行期分派。不接受多级属性、可选链、局部同名绑定、下标取成员、函数结果充当接收者或循环多次观测。

## 选中调用本身也有返回值时

从 0.277 起，`guarded_range` 的参数选区、`integer_contract` 和 `input_influence` 的整数模式可直接处理 `return emit(x)`、`int v = emit(x)`、简单局部赋值和 Rust 函数末项。无需附加契约。相同规则适用于上游调用路径，例如下面三行来自三个已提供的过程。

```java
int shade = Band.mix(x);
return Panel.show(t + 2);
return canvas.emit(3, t + 1);
```

如果中间过程在 `t < 1` 时提前返回，从入口 `x ∈ [-1,3]` 到达最后一行的只有 1、2、3，第二个实参为 4、5、6。每帧用 `host` 记录所在语句。求解止于实参求值，不需要分析 `emit` 的实现，不会推断它返回了什么。调用必须占满返回表达式或局部右值。作为另一个调用的子表达式、赋给对象成员、参与短路或混入其他运算的调用继续保留复核。
