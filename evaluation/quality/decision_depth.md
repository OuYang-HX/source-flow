# 源码布尔表达式深度登记

按 [公开协议](boolean_expression.md)，根深度为零。连续 d 次逻辑非后，唯一形参位于深度 d。Python、JavaScript、TypeScript 的顶层函数及 Java 顶层类的静态方法各取 0、1、23、24、25、31、63、64、65、66、100、101。24 只是普通采样点。每段源码只含一个绘图函数，单条 return 选择区间按 UTF-8 字节左闭右开。最长表达式共 102 个逻辑节点，其他规模限制留有余量。

32 项深度不超过 64，预期 solved。唯一输入 visible 依次取假、真，偶数次取反保持输入，奇数次交换结果。两种输出各一次，均有唯一见证，索引 0 必要。测试对两种输入逐次取反复算。另有 16 项超过 64，预期 exhausted。Java 非静态方法只取预算内的 8 个深度，单独检查 unsupported。

登记在 results/decision_depth/register.jsonl。每行包含源码、请求参数、深度、是否超限与预期。generate(path) 在新目录生成登记。collect(Inspector, Request, path) 校验登记，逐行独立请求并独占新建 observed.jsonl，随后返回 score(path) 的复算结果。再次采集使用新目录，保留首次记录。评分检查原因及完整性、判定、计数、首见证和必要输入，不评额外证据。异常或差异逐项保留，记录缺失、重复或错序则拒绝评分。登记本身不代表引擎实测。
