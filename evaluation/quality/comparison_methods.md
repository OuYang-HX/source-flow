# Java 持久化类的比较方法声明契约

## 边界

[MITRE CWE-1097](https://cwe.mitre.org/data/definitions/1097.html) 以 Java 持久化类为例，
提出需要同时定义 `equals` 与 `hashCode`。本对照限定为使用者明确要求该类自行声明
[Object 的两个方法](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Object.html)
的情形。方法签名与重载依据
[Java 21 语言规范第 8.4 节](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.4.2)。
只认公开实例方法 `boolean equals(Object)` 和 `int hashCode()` 的直接声明。
只检查声明，不能证明方法体满足相等性、哈希一致性或其他运行时要求。

须由外部提供 `ComparisonContract(file, declaration, persistent=True)`，
其中 `declaration` 是同一快照的精确类名节点。传给
`describe(flow, file, node, unit, contract=contract)`。缺少或错配契约时保留未知。
不从类名、接口、注解或数据库推断持久性。与[默认字段图](serial_fields.md)的证据独立。

单个 Java 教学单元，单一顶层终类，无显式父类、接口、导入、包、泛型、嵌套类型或构造器。
支持普通标量字段、简单方法、常见简单形参、可选的直接 `Override` 标记。
无法确认类型身份、签名冲突、非法修饰、变长参数、数组或未覆盖语法时不给缺失结论。
预算为 16 KiB、4096 个语法节点、48 个直接成员、32 个方法、每方法 8 个形参。
只作语法与签名核对，不加载类，不运行、编译、持久化或反序列化任何输入。

## 首版冻结

[清单程序](comparison_methods.py)先独立固定 80 种源文本、90 个不同查询。
8 行等值声明与 6 列哈希声明交叉。包含无声明、大小写近似名、重载、普通声明、
全限定类型或注解、重载与正确声明共存。类名和声明顺序由固定摘要决定。
是否齐备由行列组合直接给定，各候选的角色、参数个数和匹配状态由手写标记指定。
逐项核对文件、行号、UTF-8 半开范围、顺序及缺失项。

| 期望 | 数量 |
|---|---:|
| 两项齐备 | 9 |
| 仅缺 `equals` | 15 |
| 仅缺 `hashCode` | 9 |
| 两项都缺 | 15 |
| 声明 / 类型 / 契约 / 选点 / 预算控制 | 17 / 10 / 8 / 4 / 3 |
| 类位置 / 匹配方法 / 同名重载 | 48 / 42 / 40 |

实现前锁定输入、标签和计分。禁止根据题名、标签、特定位置或计分表现调整判定。
实现时仅用另写的小例检查语法。无标签查询先封存回答，再单独读取标签评分。
完整回答要求证据逐字段匹配，未知不得给部分结论。没有精确节点时另列，错序漏答拒绝评分。
作者知道组合方式，分离的是查询和判分，不能视作独立第三方语料。

| 对象 | SHA-256 |
|---|---|
| 输入 | `5f8ae2f5550db15a012aa4d1f36728f5b7d51460d0d25bc148d0f371c4d057b8` |
| 标签 | `291581ef448b66b0199a5fd30fe4c6f464d545963c60d1dad474eca271505d5f` |
| 分母摘要 | `06f93bd57d830c2bcd29cf1317a804bc0da994fe840308e5dd573f2b2dd51315` |
| 评测程序 | `25bd02b969b8badc47308b723e1f4f592bc36d2f95035467f975248cae3e73e8` |

在项目根目录执行，写入新目录。

~~~sh
out="$(mktemp -d)"
python -B -m evaluation.quality.comparison_methods freeze --inputs "$out/inputs.json" \
  --labels "$out/labels.json" > "$out/summary.json"
python -B -m evaluation.quality.comparison_methods predict --inputs "$out/inputs.json" \
  --predictions "$out/answers.json"
python -B -m evaluation.quality.comparison_methods score --labels "$out/labels.json" \
  --predictions "$out/answers.json" --out "$out/score.json"
python -B -m unittest -q tests.test_comparison_methods
~~~

## 首次封存结果

[实现](../../jstring/comparison_methods.py)只在调用时检查既有语法树的直接成员。
简单的 `Object`、`String` 与其 `java.lang` 全限定写法各自归一。参数名不参与签名，
同名同参的重复方法保留未知。证据按源码次序先列指定类，再列两个方法名下的直接声明。
`matches` 表示签名和修饰符是否符合，`arity` 保留形参个数。
`missing` 只给出契约中缺少的方法名。字段名、调用表达式、大小写近似名均不代替所需声明。
比较方法的实现逻辑和方法体内局部声明不用于判断。只处理单个教学类的简单声明，
不能推断框架需求、继承层次或业务行为。

Linux、Python 3.13.18、Tree-sitter 0.25.2、Java 语法包 0.23.5。
先核对另写的小例，封存完整查询结果后再读标签。未根据首轮结果更改实现、输入、标签或评分。

| 分组 | 查询 | 完整匹配 | 有原因的未知 | 无精确节点 |
|---|---:|---:|---:|---:|
| 缺少至少一个声明 | 39 | 39 | 0 | 0 |
| 两个声明齐备 | 9 | 9 | 0 | 0 |
| 声明控制 | 17 | 0 | 17 | 0 |
| 类型控制 | 10 | 0 | 10 | 0 |
| 契约控制 | 8 | 0 | 8 | 0 |
| 选点控制 | 4 | 0 | 3 | 1 |
| 预算控制 | 3 | 0 | 3 | 0 |

全部 48 个类位置及 82 个候选方法位置逐项吻合。
选区只覆盖类名的一部分时没有精确节点，保留在分母中。
90 项查询循环首次耗时 85.36 毫秒，独立重放 77.47 毫秒，含首次导入、建快照和可编码性检查。
两次回答逐字节相同。[8 项单测](../../tests/test_comparison_methods.py)均通过。

| 封存对象 | SHA-256 |
|---|---|
| 首版登记页 | `9970f7ccd305f96bd46ae9d1982a9bb8f373c82cb65b0897b6db35eb1af1eceb` |
| 模块 | `c0b3966b36c933f379c392c715341eef6fa185015c531ebb8b44cac579f1c0cb` |
| 单测 | `9f065145a053314d6624eff9a5224d81d2b687f30ffb3392bf7c0461b3416f1d` |
| 逐项回答 | `7d751cf6804437c25a774b58292bd729b30cd62627017f2e08442ee164a01469` |
| 逐项评分 | `784aef05282e770918b3b5c53a2d5a027f39cb2f69d9ea9e5ae0df16142b1a29` |
