# 跨调用文字组成的固定比较

[140 个手标输入](text_origin_cases.py)按七种语法、校准和留出两部分生成，每组 10 个。每段程序只标一个 `draw` 的完整实参。共用 `$F($X)` 选择器，实际命中里其余位置单列，不赋予正负标签。控制条件、运行时行为、外部信任不在这里判定。

对[同一组匹配](text_origin_study.py)，固定 `argument_sources`、`boundary=snapshot`、`selection=argument`、`resolution=direct-names`、`callerIndex=by-name` 和 `agreement=expressions`。仅替换 `returns=locals` 为 `returns=text`。比较既有 `argument-agreement` 队列，轮换先后顺序。给出单次源码分析、简报生成耗时和有内容的简报字节，构造输入和核验不计时。

常规输入同时核对来源分类和表达式一致性，分为一致、错误、未知、未定位。手标为 `uniform` 可移出队列，其余应保留。按实际送审计 TP、FP、TN、FN，未定位按未送审计。保护题单列，必须未知且保留。另记失去的已知答案和丢掉的必送项，不以总数抵消。只按源文字面拼写和有序表达式树比较，不能证明运行时值或可控性。没有新增 CWE 检出声明。
