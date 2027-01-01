# 两个独立回调的资源重合

```python
def ink(v):
    cover(3)
    mark(v)
    uncover(3)
def dye(v):
    cover(3)
    look(2)
    uncover(3)
def sketch():
    listen(7, ink)
    listen(9, dye)
```

选择完整的 `listen(7, ink)`，用 `--match --facts call_contexts --queue call-contexts`。角色由调用方明确给出。

```json
{"model":"callback-overlap","protection":"locks","branches":"zero-tests","register":"listen","read":"look","write":"mark","enter":"cover","leave":"uncover"}
```

即使第一个输入可以取 2，两次访问都持有锁 3，这个模型给出 `absent`。若将第一个回调的两次锁操作同时改用 4，匹配行是 2、3。输入位从所选注册开始，依次为 00、01、10、11，1 代表任意非零值，两个输入独立。`witnesses` 逐行给出按事件序号排序的首对，位置可回溯到助手调用。键只保留相等关系。`protection:"mask"` 将进入与离开解释为屏蔽和恢复指定频道，问另一频道能否在所选方访问时进入，反向选点可改变结论。

要求同一文件、两次无条件注册、稳定的直接函数引用、显式调用正常返回、独立输入、零测试与提前返回。锁从空集开始且所有路径配对，屏蔽幂等。动态保护键、不明调用和超预算留队。右边按资源、写入和持锁位置建位集，每次只保留同键且至少一方写的候选，再剔除共同锁或被屏蔽的频道。重放负例时核验两组完整路径和保护变化。`locks` 只给出访问时的锁集合条件，尚未判定两个位置可同时到达。

## [冻结输入](callback_overlap_plan.md) · [Linux 原始评分](results/callback_overlap/checks.json)

10 种语法 × 40 题，校准与留出各 80 正、80 负、40 保护。两区各 TP 80、TN 80、FP 0、FN 0，保护全部未知留队。合计 4,470 个语法位置中命中 400 个标注点，保留 240 个标注点和其余 4,070 个未标注位置，合计 4,310。Windows 与 Linux 评分一致。旧的两套回调共 480 个回答在两端无变化。

单批源码复核 Linux 374 ms、Windows 722 ms，另计队列 37 / 57 ms。Linux 复用同输入定位，Windows 新定位 4,116 ms。两端不按端到端速度排名。这里只登记六种有并发任务假设的语法中 CWE-366 的访问子问题，以及 C / C++ 下 CWE-432 的屏蔽子问题。结果以提供的角色为前提，不能据此声称发现实际竞争、证明线程安全或覆盖整个弱点。
