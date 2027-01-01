# 当前还有哪些牌应该收回

把 `handle_state` 的 `model` 设为 `views`，在原有[派生视图](view_frames.md)上增加两种检查。观察点 `use` 要指向原画或其别名。

```python
policy = dict(model="views", check="prior-views", acquire="issue", derive="crop",
              use="color", release="retire", refresh="refresh", withdraw="erase",
              mark="stamp", branches="zero-tests")
```

- `live-views` 去掉 `mark` 属性。检查同一原画还有没有有效牌。
- `prior-views` 要求同一原画有换印记的证据。只检查最后一次换印前发出的牌。换印本身不撤回任何牌。
- `erase(v)` 撤回牌 v 和指向它的所有别名。用 v 另外裁出的独立牌仍然有效。`refresh(x)` 撤回原画 x 已发的所有牌。覆盖变量不等于撤回。
- `release` 结束原画。缺少必要标记、继续操作失效牌、对错误的对象撤回、超限或不明调用都保留人工判断。只依据约定的显式事件。

每条路径在选定调用处给出 `liveViews` 有效集合、`pendingViews` 应收回的子集、适用时的 `markEvent` 和第一张待撤回牌的签发位置。复用[直接调用摘要](view_helpers.md)和原有分支上限。每张牌记录其原画、签发序号和世代，撤回单牌时记录身份。查询在有界前缀上处理一次，再筛选至多 32 个身份。排除前队列重放每条路径的证据。

## [预先登记](view_obligations_plan.md)的课堂结果

十种过程式语法的 24 个场景合计 240 个检查点。校准和留出各有 40 个阳性、40 个阴性与 40 个保护题，两组均完整命中并符合手标。常规题的送审误报合计从 80 降到 0，漏报仍为 0。保护题 80 个均未排除。独立按集合保存快照，核对所有路径的身份和首个见证。对应两个编号的 20 格仅有条件事实证据。

原有定位规则共命中 1,470 个调用。1,230 个未标注位置全部保留，完整队列仍有 1,390 个。Linux 单轮定位 130.4 ms，求解指定检查点 287.5 ms，队列及其上下文 26.2 ms。这里只给出本次测量，不能据此推算真实仓库的准确率和延迟。可运行 `python -m evaluation.quality.view_obligations_study` 离线复核[保存结果](results/view_obligations/checks.json)。
