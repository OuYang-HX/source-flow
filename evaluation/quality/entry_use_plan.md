# 指定 Java 入口到类型操作的源码关系

使用 `expression_statement` 粗定位，在完整语句上提问。题目是独立生成、从未运行的 Java 教学源码。以使用方给定的 `service` 代表容器应用入口、`paintBean` 代表组件入口，给定动态类等于声明类。对每项只问指定 API 的源码引用以及是否存在当前对象直接调用路径。角色、部署、实际执行、依赖类型表和策略是否适用都需要外部确认。

固定八项关系。CWE-245 对应 `java.sql.DriverManager.getConnection`，246 对应直接构造 `java.net.Socket`，382 对应 `java.lang.System.exit`，383 对应构造 `java.lang.Thread`。575、576、577 分别对应组件入口内构造 `javax.swing.JPanel`、`java.io.StringReader`、`java.net.ServerSocket`，578 对应 `java.lang.ClassLoader.getSystemClassLoader`。不检查类库实现、不连接网络、不启动应用。

每项 6 校准与 6 留出，正、负、保护各两题。校准含直接调用和一步调用，留出含两步、三步与不连通的环。分离同简单名的显式不同导入、同一外部类型但入口不连通两个负类。通配、重载、延迟和其他接收者按未知保护。核对 96 个完整语句的字节位置、类型与操作匹配、入口连接性和最短距离。所有未标注位置保留。每项仅登记为新的 Java 条件事实，不作完整缺陷计分。
