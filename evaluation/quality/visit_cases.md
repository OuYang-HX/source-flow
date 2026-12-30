# 绘画课堂断言访问练习

调用 visit_cases.py 的 frozen() 取得独立的新列表。每条包含 id、file、source、start、end、group、arity 和 outcomes。源文本只供静态检查。start 与 end 是 UTF-8 半开字节区间，包含指定断言的分号。

每个 bits 的第 i 个低位表示第 i 个布尔形参。enabled 和 disabled 分别记录首次到达结果 first、指定语句到达总数 visits 和指定断言是否曾失败 failed。首次通过或失败分别记 pass、fail，禁用时到达记 skip。未到达时按其他断言失败、提前返回或自然结束分别记 prior、return、bypass。任一启用断言失败立即终止。禁用后仍计到达次数。四个范围外对照的 outcomes 为 null。

参考模型按循环索引直接计算事件，与文本渲染分开。单测用逐步更新独立核对全部输入。常规题最多两层循环，最多十次内层迭代，整数绝对值不超过十。对照题整数绝对值最多为 28。按单个表达式、语句和控制流测试计步，内层每轮至多 18 步，外围初始化及循环调度少于 40 步。对照包含超出五轮的循环和增强 for。登记内容按递归键排序、紧凑分隔符、无 ASCII 转义的 UTF-8 JSON 列表计算 SHA-256。

在项目根目录可单独运行 `python -B -m unittest discover -s tests -p test_visit_cases.py`。独立逐步核对在登记前发现内层 break 前的更新会影响下一轮外层迭代。冻结的参考结果包含这次未访问目标的更新。
