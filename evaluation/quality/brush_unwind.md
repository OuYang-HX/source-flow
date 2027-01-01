# 释放义务能否通过异常路径

在[普通退出](pencil_exit.md)合同上显式增加 `"exits":"explicit"`。`--match --facts handle_state --queue handle-state` 仍然选中一处取得调用。

```json
{"model":"release-exit","branches":"zero-tests","acquire":"issue",
 "release":"retire","use":"color","exits":"explicit"}
```

```python
def paint(p):
    x = issue(1)
    z = x
    try:
        if p == 0:
            return
        raise ValueError()
    finally:
        retire(z)
```

`return` 和抛出都会进入清理块。两个分支都由别名 `z` 释放最初的画笔。若把释放移到整个 `try` 之后，两种退出都会绕过该调用。仅查文件中是否出现对应函数会漏掉这个区别。

- 按形参零或非零划分路径，最多 4 个形参，路径上最多 16 次条件判断、48 次控制转移和 96 个对象事件，嵌套最多 8 层。共享 8192 步预算。按需复用同一快照、过程和合同的结果。
- `termination` 说明最终正常到达末尾、返回或抛出。`jumps` 记录控制转移在源码中的位置以及已经发生的判断数、事件数。清理正常结束会恢复原来的退出。清理中再次返回或抛出会覆盖原退出。队列独立检查路径分区、保存与恢复顺序、对象身份和释放情况。
- Java 和 Python 复用已有的有限标准异常层级，支持顺序选择处理器；JavaScript、TypeScript、TSX、ArkTS 支持普通捕获和简单的抛出表达式；C++ 限小整数抛出和 `catch (...)`。假定源码在目标环境有效，内置对象未被替换，显式操作和受支持的直接助手按合同正常返回。复杂解构、间接效果、未知异常类型等保留。缺省合同仍限普通退出。
- 语义依据包括 [JLS 14.20](https://docs.oracle.com/javase/specs/jls/se25/html/jls-14.html#jls-14.20)、[Python try](https://docs.python.org/3.12/reference/compound_stmts.html#the-try-statement)、[ECMAScript TryStatement](https://tc39.es/ecma262/multipage/ecmascript-language-statements-and-declarations.html#sec-try-statement)、[C++ 异常匹配](https://eel.is/c++draft/except.handle)。结果不涵盖隐式抛出、跨栈展开、析构、异步中断或库的真实资源行为。

## [预登记练习](brush_unwind_plan.md)

普通退出合同对 312 个选点全部未知并保留。新合同在校准、留出各 156 个选点上分别获得 65 个保留、65 个排除和 26 个未知保护。260 个常规项及其退出轨迹均与独立解释一致，52 个保护项全部留队。在这些题上，队列误报从 130 个降到 0 个，漏报保持 0 个。加上 1151 个未标注调用，宽规则 1463 → 1333。选点非空上下文 212351 → 146841 字节。

Linux 复用已核验的定位后，复核和入队约 245、29 ms。Windows 独立定位约 4270 ms，复核和入队约 704、89 ms。两端评分一致。可用 `python -m evaluation.quality.brush_unwind_study --capture NEW` 重建，`ordinary()` 复核普通退出合同。

[CWE-460 分语法结果](results/brush_unwind/layer.json)中，原始目录已有 Java、Python 的条件证据。初次导出将这两格原状态默认为 `open`，合并前已更正为 `fact`。两次导出的题目、选择器、原始回答及评分摘要均一致。新增 5 格，未增加编号。
