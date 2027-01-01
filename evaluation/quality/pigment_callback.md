# 从一次注册检查回调中能到达的操作

选择完整的 `listen(7, ink)`，明确给出注册角色和操作角色。只要存在一条可行路径调用了指定操作，就保留这个注册点。

```sh
--match --facts call_contexts --queue call-contexts --contract \
'{"model":"callback-operation","register":"listen","operation":"stamp","branches":"zero-tests"}'
```

```python
def coat(v):
    stamp(v)

def ink(v):
    if v != 0:
        return
    coat(v)

def sketch():
    listen(7, ink)
```

先用声明位置确定 `ink`，再检查回调的两种输入。上例频道号为 7，回调收到的值仍然可以为零。第 0 行执行 `coat` 和 `stamp`，第 1 行直接返回。答案为 `present`，`matching=[0]`，第一条证据记录两层调用的位置。若改为在 `coat(v)` 之前再次要求 `v != 0`，复查路径可知两行都没有调用该操作。

适用于仅含一次直接注册的设置函数，回调为同文件单参数过程。假定声明稳定、直接调用正常返回。接受固定数值形参的零测试、提前返回和六层内的顺序助手。操作由调用方指定，接受一个数值参数。递归、其他外部操作、声明遮蔽、超限或无法还原的证据保留。共享[注册关系](ribbon_callback.md)的工作限额。不会推断真实调度、操作本身性质或并发重叠。

## [冻结的绘画课](pigment_callback_plan.md)

10 种过程语法共 240 个选点。校准和留出各 50 个匹配、50 个排除、20 个保护。两端每区常规题 100 个正确，保护全部留队，未出现误排、误留或路径证据差异。全部候选从 1470 到 1370，含 1230 个未标注位置。非空模型上下文从 172328 降到 126098 字节。

Linux 复用核验过的位置，单批复核约 171 ms，入队 15 ms。Windows 独立定位约 3233 ms，复核 466 ms，入队 36 ms。后者定位包含教学文件写出和工具启动。[CWE-479 的条件证据](results/pigment_callback/layer.json)依赖给定的回调和不可重入操作角色，不能据此推断库行为。
