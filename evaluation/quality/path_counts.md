# 语句级无环结构路径数

[目录 #1120](https://cwe.mitre.org/data/definitions/1120.html) 要求用明确的定量指标评估复杂度。这里选择函数入口到出口的**带标签边序列数**，只在调用者指定上限时比较。路径数本身不说明有质量问题，也不能推出运行耗时、所需测试数或可行输入个数。

`jstring.path_counts.describe(flow, file, node, unit)` 选择完整的 Java 方法、Python 函数、JavaScript / TypeScript / TSX 普通函数声明或块方法。函数体有两条通向同一后继的真假边时计两条路径。连续两个同条件的空分支得到 4 条，前一个判断为真便返回、否则再判断一次得到 3 条。即使条件恒定或彼此相关，计数也保留两臂。仅按图可达性去掉直接返回后的孤立语句。表达式是原子步骤，短路运算不另加判断，参数绑定、调用内部路径和隐式异常均不计。

- 结果的 `count`、`returns`、`fallthrough` 是十进制字符串，按直接返回和走到末尾拆分总数。`byteOffset` 定位整个声明。报告不含源码、名字和阈值。
- 传入 `contract=PathContract(file, node, maximum)` 才有 `comparison`。上限可为非负整数或无前导零的十进制 ASCII 字符串，最多 78 位，允许零。等于上限为 `within-limit`，大于为 `over-limit`。错误快照、错位或非法上限返回 `complete=false`，比较为 `unknown`。
- 循环一律不展开，即使循环体立即退出。显式异常、跳转、三元、选择语句、嵌套声明、生成器、异步函数、不完整图和预算外查询均保留未知。检查范围包括不可达区域。未知不给部分数值。

复用 [ControlFlow](../../jstring/control.py) 的块和边，在拓扑序上沿每条边传播入口前缀数，孤立起点权重为 0。每个语法节点、块和边处理常数次，不枚举路径。声明最多 262144 字节、8192 个语法节点，还受既有 CFG 嵌套限制。最多 256 块、512 边，扣除入口和出口后最多 254 个二分判断，因而结果至多为 2 的 254 次方。

## 预登记和实测

先独立写下 [生成器及计分程序](path_counts.py)，再冻结源码、UTF-8 位置、手算的两类出口数和阈值，采集原 CFG 基线后才加入计数实现。大数取重复二分的闭式乘积。每个已知位置测试计数减一、相等、加一三个上限，未知位置比较零与 78 位最大值。没有运行、导入或编译教学片段。

| 范围 | 位置 | 符合预登记 |
|---|---:|---:|
| 可精确计量 | 112 | 112 |
| 预期未知，含 10 个预算控制 | 60 | 60 |
| 过限比较 | 112 | 112 |
| 限内比较 | 224 | 224 |
| 未知比较 | 120 | 120 |

位置共 172 个，另有 456 次派生比较，两组不相加。五种语法共享题型，不能当成独立真实项目。原 CFG 在 142 个位置完整，其中 47 个可计量位置的旧 `complexity` 与本次路径数不同。两者度量不同，差异不计旧版错误。两轮新查询与旧版图的摘要相同，查询前后逐图复核无变化。Linux 同机两轮在已有 CFG 上累计计量 13.55、13.94 毫秒，456 次带契约重新计量累计 34.53、35.15 毫秒。时间只描述本次微例，不含公共查询集成。

- 输入与上限摘要为 `8981b253227aff9e9d5e3195b6664b1371d9e4a3ac3a71c1e52aaa714590e0a7`。
- 含标签的规范化摘要为 `127aceb423d7da3212ef5d670496e7722eec975b8d76b8c08631a68cc6653413`。
- 各 CFG 摘要组成的列表摘要为 `e23a6e036847254109ee0625b55baaab40e25ca34b87495e88decb31a3ef7672`。

在已安装依赖的独立环境中复现。输出文件须尚不存在。

```sh
python -B -m evaluation.quality.path_counts --mode freeze --cases paths.json
python -B -m evaluation.quality.path_counts --mode baseline --cases paths.json --out original.json
python -B -m evaluation.quality.path_counts --mode measure --cases paths.json --out measured.json
python -B -m unittest discover -s tests -p 'test_path_counts.py' -v
```
