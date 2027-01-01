# 沿分支追踪调用前的数组变化

同一局部变量先后出现两次条件判断时，两次判断的输入必须一致。`object_sharing` 和 `sequence_boundary` 在 `selection="argument"` 下可以加 `branches`。不提供这个选项时沿用原来的直线分析。

```python
from jstring import Inspector, Request

source = b"""def paint(flag, side):
    a = [1]
    b = [2]
    if flag == 0:
        b = a
    if side != 0:
        emit(a,b)
"""
term = b"emit(a,b)"
i = source.index(term)
contract = dict(selection="argument",originArgument=0,argument=1,branches="zero-tests")
q = Request("paint.py",i,i+len(term),"object_sharing",contract)
f = Inspector({"paint.py":source}).decide(q).answer["facts"]["object_sharing"]
print(f["inputCount"],f["reachedRows"],f["matchingRows"])  # 4 [2, 3] [2]
```

行号是输入组合的二进制编码，第一个形参占最低位。`zero-tests` 模式仅接受与 0 的相等或不等比较。0 位表示参数为零，1 位表示非零。上例只有 `side` 非零时执行调用，其中 `flag` 为零的那一行共享数组。把第二个测试也写成 `flag != 0`，则调用只会在未共享的路径上发生。

`booleans` 模式接受布尔形参及纯布尔表达式，包括与、或、取反、相等与不等。0 位表示假，1 位表示真。JS 和无类型 Python 形参依赖调用方的输入类型约定。使用 [PR 多问题计划](review_questions.md)时，完整调用可检查两个数组，指定的数组捕获可以另查[标记与长度](sequence_argument.md)。下面给出后一种计划。

```json
{
  "strip": {
    "capture": "STRIP",
    "fact": "sequence_boundary",
    "contract": {
      "branches": "booleans", "selection": "argument",
      "model": "counted", "marker": 0, "start": 1, "countArgument": 1
    },
    "queue": "sequence-boundary"
  }
}
```

## 证据和限制

- 只处理普通无返回值过程中的条件前缀，支持块状 if / else、部分提前返回和分支内选点。索引、别名、显式借用和局部辅助调用仍受各自事实的限制。输入参数不得在此前缀中改写。循环、未知副作用或不支持的可达分支会保留未知。
- 最多 4 个独立形参、16 个测试、8 层嵌套、16 处提前返回。最多 128 个前缀步骤，步骤数乘输入组合数不超过 1024。这个预算之外保留 `exhausted`。
- `reachedRows` 仅列出会走到选点的输入组合。`matchingRows` 表示共享或标记边界不符的行。没有任何组合到达时保留未知。报告的 `cases` 中每行保留其来源证据。精简上下文只显示行号、判定和少量位置。
- 队列重新计算条件表，检查每个提前返回、分支臂和到达行，逐行核对已有的分离或边界对齐证据。只有全部到达行都符合契约才暂缓。未提供的调用上下文可能进一步限制参数组合。
- [十种语法的功能用例](../../tests/test_storage_paths.py)和[跨语句关联用例](../../tests/test_storage_branches.py)只计回归，不增加 CWE 数量。
