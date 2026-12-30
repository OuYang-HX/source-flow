# Tiles 课堂练习

调用 `tiles_cases.frozen()` 得到固定顺序的记录列表。十种过程语法中 Go 数组和切片分开，另有 SQL，共 12 套，每套 24 道普通题和 3 道保护题。所有源码均作静态文本。过程题的 UTF-8 半开字节区间指向返回处的下标表达式，核对其所属序列的最终全部元素。Go 数组和 Rust 数组按值复制，其余按共享存储处理。SQL 区间覆盖去掉分号的单条 SELECT，按投影顺序取值。

按 width 顺序分行，rows 只用于计算元素数的不足或超出。completeRows 包含超额完整行，trailing 只计不满一行的尾部元素。每个完整行逐对核对 equal，行列从零开始，misses 按行号和列对升序记录不等项。保护题的 truth 为 null。保护语法涉及计算下标写入、条件写入、计算下标读取，SQL 涉及别名、文本和算术表达式。

`registration()` 绑定生成器文件字节、render 函数 UTF-8 源文本、去除 truth 的完整输入和仅保留 id 与 truth 的标签。两组记录数组用排序键、无多余空格、不转义非 ASCII 的 UTF-8 JSON 取 SHA-256，无结束换行。注册文件位于 `results/tiles_cases/registration.json`。测试只检查数据、抽象赋值与注册一致性，不验证编译器或分析器行为。
