# 调用实参和返回值是否共享同一块存储

## 直接核对两个实参

用 ast-grep 匹配整次调用 `emit($BRUSH, $BACKUP, $CANVAS)`，计划里填 `"match": true`，问题选 `object_sharing`。给出下面的契约即可比较第一个与第三个实参，局部变量名由程序决定。

```json
{"selection":"argument","originArgument":0,"argument":2}
```

序号从 0 起，两个位置必须不同。`originArgument` 和 `origin` 只能使用一个。调用中最多 8 个位置，任何实参中有无法解释的副作用时都保留复核。两个实参都来自同一对象时返回 `same`。外层不同但存在共享子对象时返回 `nested`。`separate` 需要两侧可达对象完全分离。C 和 C++ 比较底层数组，允许不同的有效元素偏移。

安装 ast-grep 后运行 [Java 绘图示例](../examples/brush_roles.py)，会读取[一条规则](../examples/brush_roles.yml)并按[两份契约](../examples/brush_roles.json)分别检视 PR。只执行定位工具和分析器，无需构建 Java 项目。

```sh
uv run --no-sync python -m examples.brush_roles
```

```text
0 1 needs review 0
0 2 needs review 1
```

示例里备用色带一直是独立数组，画布在新版本改成和画笔共享。序号组合 `0,2` 单独进入复核队列。完整报告保留两个表达式的范围，精简上下文记录序号、来源行和共享对象行号。

遇到条件改绑、提前返回或分支中的调用时，可用[分支分析](../evaluation/quality/storage_branches.md)逐一核对可达输入。

## 指定局部对象

给一条完整调用指定从零开始的实参序号，或直接选择完整 return 声明。下例中两份外层列表不同，手工复制的一行仍可从两侧访问。

```python
from jstring import Inspector, Request

src = b"def draw():\n    base = [[1], [2]]\n    other = [base[0], [2]]\n    return other\n"
start = src.index(b"return")
item = Request("scene.py", start, start + len(b"return other"),
               "object_sharing", dict(origin="base", selection="return"))
answer = Inspector({"scene.py": src}).decide(item).to_dict()
print(answer["answer"]["facts"]["object_sharing"]["relation"])  # nested
```

现有 ast-grep 记录用于整条直接调用时，在 review 命令增加 `--match --facts object_sharing --contract '{"origin":"base","selection":"argument","argument":0}' --queue object-sharing --format context`。每个契约针对同一局部名和同一位置角色。无角色的位置保留。选择的是传出当时的绑定，变量重绑后可能与其第一次分配的对象不同。

[Rust 与 Go 固定数组](../evaluation/quality/fixed_handoff.md)支持按局部或实参角色比较复制与借用关系。Go 的固定数组模式要求首条语句是固定数组短声明。

[C 和 C++ 整数数组](../evaluation/quality/native_sharing.md)支持局部指针改绑、数组内偏移以及静态存储返回。

支持 Java 显式数组、Go 非空切片字面量、Python 列表、JS / TS / TSX / ArkTS 的普通数组。要求过程体的直线前缀、普通内置赋值和下标语义，观察前无外部别名或隐藏写入。调用仅作观察点。保护的局部和交出的值都须能追溯到显式局部分配。动态下标、切片操作、展开、含未知调用的前缀、分支、无法定位的同名绑定等保留待审。

最多 128 条前缀语句，64 个对象、128 个元素位置、24 层表达式，超过预算报告 exhausted。复用别名状态，对单个已知对象上的已知元素做强更新。先验证每个元素，再算两个根的可达集合。返回同一根 same、内部共享 nested、完全分离 separate。完整报告包含位置、序号和引用边，不含数组内容。标量槽记为 null。队列重放两边的图并校验可达性，只推迟具有完整分离证据的结果。调用方可信性和是否实际修改对象需要另行判断。

[手标题卡与计分](../evaluation/quality/shared_paints.md)
