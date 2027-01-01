# 复用所有视图调用的原始命中

直接读取[七百二十题](results/view_frames/checks.json)和[两百四十题](results/view_obligations/checks.json)已保存的 3,380 和 1,470 个调用命中。同一输入交替运行原 `handle-state` 和显式 `classify="markers"` 的 `handle-observations`，记录单轮接口耗时与输出字节。要求 960 个原观察点的完整回答和队列处置逐一不变。所有减少的调用都要能核对声明与调用的字节、契约角色、检查类型和辅助证据。其他位置保留原答案。按角色单列，绝不计入标注误报或新增 CWE 证据。
