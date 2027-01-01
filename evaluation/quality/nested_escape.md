# 内层调用的异常能否离开指定入口

```python
def ink(p):
    if p != 0:
        raise ValueError()

def mix(p):
    ink(p)

def service(p):
    try:
        mix(p)
    except ValueError:
        raise ValueError()
```

只选 `mix` 里的 `ink(p)`。用 `--match --facts call_contexts --queue call-contexts` 配合下面的契约。

```json
{"model":"exception-escape","branches":"zero-tests","entry":"service"}
```

不指定入口时只问异常能否离开 `mix`，答案为 `present`。指定 `service` 后，原来的异常已经被捕获。尽管服务也以同一类型的异常退出，那是另一次创建的异常。第 1 行非零输入出现在 `propagated` 和 `exceptional` 中，`matching` 仍为空，答案为 `absent`。将最后一句改为裸 `raise` 就能追到原异常。

## 多次调用

按零与非零输入组合分析显式调用与捕获。第一个形参为高位，从零开始编号。对每种入口输入，`visits` 给出选中位置的访问次数，2 代表至少两次。`reached`、`propagated`、`exceptional`、`matching` 分别记录访问过、至少一次向外层传出异常、入口异常结束，以及入口最后传出的异常确实经过选点的输入行。

按子过程在前、调用者在后的顺序遍历已有摘要。给每次调用保留局部序号，即使实际参数相同，也可以区分两个调用传出的异常。每个子摘要只需汇总一次，用父级退出路径里的调用序号核对异常来源。不会为同一个子摘要的多次访问展开所有调用树。负结论入队前重放事件、退出和访问计数。

范围为同文件普通直接调用，最多 4 个零测试参数、6 层调用、128 个摘要、1536 个事件。Java 实例入口需要 [`receiver=exact`](exact_receiver.md)。缺失目标、递归、未访问所选位置或超限保留未知。只判断显式异常。重新创建的异常仍可能需要独立复核。

## [固定实验](nested_escape_plan.md)

7 种语法，校准和留出各 28 正、28 负、14 保护。Linux 和 Windows 均定位 140 条，112 条常规题的访问次数和异常身份都正确，28 个保护全部未知。按全送审计，误报 56 → 0，漏报 0 → 0。未标注 254 个位置全保留，候选 394 → 338，非空上下文 99142 → 68055 字节。单次求解约 168 和 503 毫秒，处理上下文队列约 16 和 50 毫秒，不含定位。另有两端 `entry_use` 和 `escape` 的 408 条旧答复及评分一致。

Java 的 20 道题明确假设 `service` 是给定的 Servlet 服务边界，只对应 CWE-600 的一个条件事实。其他 6 种语法补充 CWE-248 的跨层来源证据。不从方法名推断框架角色，也没有测量实际部署的异常行为。
