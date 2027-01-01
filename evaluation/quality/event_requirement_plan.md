# 从观察点回推所需状态

冻结 [课堂协议](event_requirement_study.py)、[画台与交接题](palette_route_cards.py)、[画面顺序题](palette_stage_cards.py)、[身份与承诺题](palette_proof_cards.py)。[独立四行枚举](../../tests/test_palette_requirements.py)在实现前逐一核对常规题手标。每个模型两组各 2 题有违反、2 题没有、2 题保护。校准与留出按事先标注的前后半组隔离。所有题面与标签已经可见，留出只做固定回归，不推断独立泛化能力。

调用方显式声明目标 `show`、初态、允许态与动作转移表。无参数动作对应一个数组，有布尔参数则分别给假、真数组。用 `x,y` 的四行输入，对可达观察点的每一行求状态。缺少动作契约、布尔值含未知效果或证据不充分时保留整题。目标是检查点，按观察前的事实判定。动作和转移均为抽象约定，只有调用方能确认它们是否适用于项目。

| 条件映射 | 限定观察 |
| --- | --- |
| [270](https://cwe.mitre.org/data/definitions/270.html) | 切换工作台时，当前角色是否仍与工作台匹配 |
| [271](https://cwe.mitre.org/data/definitions/271.html) | 交接时是否已收窄可用画笔集合 |
| [273](https://cwe.mitre.org/data/definitions/273.html) | 这一次收窄请求是否单独取得肯定回复 |
| [274](https://cwe.mitre.org/data/definitions/274.html) | 遇到能力不足时是否降级或取消承诺 |
| [288](https://cwe.mitre.org/data/definitions/288.html) | 转到备用入口后是否也取得对应通行确认 |
| [551](https://cwe.mitre.org/data/definitions/551.html) | 盖章是否在最终稿解析和规范化之后，旧章是否已作废 |
| [620](https://cwe.mitre.org/data/definitions/620.html) | 改动个人标记前是否有独立身份确认 |
| [698](https://cwe.mitre.org/data/definitions/698.html) | 发布换页指示后是否仍在旧页画线。只针对约定的动作 |
| [1469](https://cwe.mitre.org/data/definitions/1469.html) | 是否核对当前画牌有效期，是否出现过显式过期事件 |

这组只测有限状态和条件依赖。未推断真实权限、时钟、业务意图、平台语义或方法实现。没有 SQL 题。108 个场景各渲染为 10 种过程式语法，1,080 个检查点中的 720 个常规、360 个保护。复用原有 [ast-grep 调用规则](call_observations.py) 与 [整节点计分](site_panel.py)，额外命中全部留审。有任一到达行违反即送审，只有明确不存在违反才过滤。核对所有到达行、违反行与重放的最终状态，保护题单独统计。保存首次结果和单轮耗时。
