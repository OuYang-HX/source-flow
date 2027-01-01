# 沿显式源码快照追踪整数辅助函数

在 `guarded_range` 或 `condition_state` 的契约中加入 `"helpers":"snapshot"`。把命中文件和引用的辅助文件都放进两个版本的输入。查询仅使用传入的源码，遇到未提供的模块会保留未知。默认不启用跨文件求解，`"helpers":"locals"` 仍按[原有同文件规则](../evaluation/quality/range_helpers.md)工作。

例如规则在 `emit(Hue.gain(x))` 中捕获 `Hue.gain(x)`。PR 保持调用行不动，只把 `gain` 返回值从 `n+1` 改成 `n+2`。

```python
from jstring import Inspector, Request
path = "art/Panel.java"
code = "package art; import tones.Hue; class Panel { static void draw(int x) { emit(Hue.gain(x)); } }"
helper = "package tones; public class Hue { public static int gain(int n) { return n+1; } }"
site = "Hue.gain(x)"
start = code.encode().index(site.encode())
options = dict(selection="capture", helpers="snapshot",
               minParameter=0, maxParameter=4, minAllowed=0, maxAllowed=5)
query = Request(path,start,start+len(site.encode()),"guarded_range",options)
old = Inspector({path:code,"tones/Hue.java":helper})
new = old.updated({path:code,"tones/Hue.java":helper.replace("n+1","n+2")})
for view in (old,new):
    fact = view.decide(query).answer["facts"]["guarded_range"]
    print(fact["minimum"],fact["maximum"],fact["above"])
```

两版得到 `1 5 0` 与 `2 6 1`。输入 4 的输出首次超出上界。若关心所有值的变化，[range-change](integer-change.zh.md) 还会报告最小输入 0 的结果从 1 变为 2。`calls` 中的每一条都有 `sourceFile`、`site`、`targetFile` 和 `target`。提供给模型的 `helperSites` 摘要最多展示八条边。

## 可确认的直接调用

| 语法 | 支持的形式 |
| --- | --- |
| [Java](../tests/test_range_java_links.py) | 同类或显式类名的简单静态方法。同包或显式导入，核对可见性与遮蔽，每个文件一个仅含方法的普通类。 |
| [Python](../tests/test_range_python_links.py) | 同目录单项 `from hue import gain`、`import hue` 和别名。假定同目录为解析根，拒绝包、存根竞争和动态绑定。 |
| [Go](../tests/test_range_go_links.py) | 同目录同包的普通函数。构建条件、测试文件、同名竞争或不明确的包成员会保留复核。 |
| [JavaScript、TypeScript、TSX、ArkTS](../tests/test_range_ecma_links.py) | 同语法相邻模块的单项具名导入、别名和直接函数导出。需要唯一目标，不推测打包器配置、路径别名或重导出。 |
| [C、C++](../tests/test_range_c_links.py) | 同目录同语言的 .c 或 .cpp 文件。调用前需有一致的整数原型或定义，也可用同目录、只含普通声明的双引号头文件。拒绝条件编译、宏、重载和跨文件静态函数。 |
| [Rust](../tests/test_range_rust_links.py) | 从 main.rs 或 lib.rs 到明确声明的文件模块，可用模块限定名或单项 use 别名。跨模块只访问公开函数。 |

每个返回值在独立局部环境中计算，嵌套引用按定义文件解析。契约假定给定的声明快照完整且加载无额外副作用，使用仓库相对路径。初始入口仍为单个整数参数。需要同时向上追溯时，两种方向都选[快照范围](integer-callers.zh.md)。最多六层、24 次静态展开，沿用整数求解的状态、工作量与语法预算。递归、未解析依赖、不能确认的间接调用、超限或有未解释的执行效果时不据此过滤。

[同一组 PR 回归](../tests/test_range_snapshot_review.py)覆盖十种语法。只改辅助函数的写法且输出不变时可从变化队列移出。删去定义文件后转为未知。对于 C 和 C++，假设提供的同目录源文件为本次选定的完整链接单元，未运行预处理器或链接器。
