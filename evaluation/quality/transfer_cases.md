# 课堂绘画颜色号传递登记

独立手写来源、调用顺序及分类，按模板标记展开为 UTF-8 文件内的零基半开字节区间和一基行号。登记文件 results/transfer_cases/registration.json 的 SHA-256 为
`139473636d1f3d658040f4dc4bba105d4f04b1b17e44f361cd3648497dcb6405`。
登记后不可按实测改变题目、真值或计分。源文本仅作数据，禁止编译、导入或运行。每项单独给 Inspector 一个虚拟文件，文件之间互不关联。Java 用同类静态方法，其余用文件顶层函数，Go 为普通包。按语言源码片段理解，无需主程序，忽略未用参数、变量覆盖等 lint 提示。

课堂约定入口参数都是 0 至 255 的整数，允许中间计算到 510，所有语言均按精确整数理解。两个参数数值偶合不改变来源。按语法上的直接位置调用向上追到指定入口，枚举文件中全部对应路径，无需运行时次数或终止性分析。只允许原值复制，括号不改变来源。计算、递归保护项要求明确未决。覆盖赋值保护项允许明确未决或精确核验覆盖后的来源。仅比较原始形参、常量、调用表达式本身，调用不含分号，从接收方至入口完整排列，包括常量来源以上的各层。路由集合按多重集匹配，额外字段忽略。

## 复现和验收

在 public 根目录运行 `python3 -B -m unittest discover -s tests -p test_transfer_cases.py`。离线模拟只在内存中写入响应。首次模拟的文件替身同时截获了登记读取，已隔离登记读取并复验。正式采集由协调者在独立副本中传入公开类。

```python
from evaluation.quality.transfer_cases import collect, score
path = collect(Inspector, Request, 'results/transfer_cases/raw.json')
report = score(path)
```

采集独占创建新文件并保留完整返回或异常栈。评分校验登记摘要及题号集合，返回每语法和总计的 score、guard 分组计数以及逐题结果。无 answer 的返回按 invalid 计并另列 reason 和 diagnostics。exception 是异常，invalid 含结构不合、无理由未决或标志矛盾，unresolved 须 complete 为假、comparison 为 unknown 且 reasons 非空。确定结论须 reasons 为空，分类、来源关系或条数错计 wrong_definite，其余调用顺序、位置或关联错计 location_error。correct 要求全部匹配。assumptions 只核对列表结构，解释内容留在原始记录。每种语法 12 项计分均需 correct，另 4 项保护只接受上述明确未决或登记允许的精确答案。全部 120 项计分和 40 项保护同时通过才算成功。
