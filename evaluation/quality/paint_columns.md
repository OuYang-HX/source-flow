# 单行绘图课堂练习

`cases()` 每次生成按 id 排序的 64 对 Sheet.sql。校准集和留出集各有 4 个互不重叠的结构族。每族 3 对值改变、3 对值相同、2 对保护题。合计分别为 24、24、16 对。

普通题假设 SQLite 无表常量 SELECT 产生一行，最多 16 列。列可带显式 AS 别名。独立行注释不计入列。每对只替换标记处的完整二元算式，别名留在选择范围外。start 和 end 为 UTF-8 字节半开区间，ordinal 从 1 开始。

算式使用小整数和 NULL。整数商向零截断，余数为被除数减去商乘以除数。除数为零时除法和求余都得到 NULL，任一操作数为 NULL 时结果也为 NULL。比较绘图值时两个 NULL 视为相同。保护题含外部名称、参数或表依赖，即使依赖在其他列也保留 unknown，两侧 value 均填 None。

`registration()` 返回 count、inputs_sha256 和 labels_sha256。输入包含 id、文件、语言、分区、结构族及两侧除 value 外的字段。标签包含 id、group、expected 和以 before、after 为键的值。两个数组均按题目顺序以键排序的紧凑 JSON 编码，保留 Unicode 字符，对 UTF-8 字节取 SHA-256。
