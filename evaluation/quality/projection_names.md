# PostgreSQL 局部投影名称

## 先验约定

[PostgreSQL 18 的 SELECT 列表](https://www.postgresql.org/docs/18/queries-select-lists.html)可以给表达式指定输出名。普通列引用没有指定别名时沿用列名。依据[标识符规则](https://www.postgresql.org/docs/18/sql-syntax-lexical.html#SQL-SYNTAX-IDENTIFIERS)和 [PostgreSQL 的标识符处理](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/parser/scansup.c)，假设服务端 UTF-8 和默认 63 字节上限。未加引号的名称只将 ASCII 大写字母转为小写。双引号中的大小写保留，双写的引号计一个字符。截断保留不超过 63 字节的最长完整字符前缀。名称按结果字节分组，无 Unicode 归一化。

`projection_names` 只回答某个 SELECT 的语法输出项中哪些标签相同。重复标签可以合法。无须连接数据库、查表或运行 SQL。调用者单独判断是否要求名称唯一。局部事实不保证语句有效、列可访问、两项指向同一列或两项值相等。子查询和 CTE 内部的投影与外层各自计算，外部列改名列表不改变内部视域。

在 `Inspector.at` 选中 `SELECT` 关键字的完整 UTF-8 半开范围。接入前可用 `projection_names.describe(flow, file, node, unit)` 查询同一节点。所有命中都检查事实种类、选中行和范围、前提、完整性与原因。

- `items` 按直接语法项从 1 编号。每项 `projection`、`value`、`label` 各给出文件、行、字节范围。名称的 `via` 区分 `alias`、`column`、`unknown`，`quoted`、`truncated` 表示是否带引号和是否发生截断。未知名称的后三项证据（名称位置和两个标志）留空。星号可能展开零列或多列，所以编号不能当成数据库结果序号。
- `groups` 只含已知的同名组，按首次出现排序，`ordinals` 为同名项，`aliases` 为其中有别名的项，`sameExpressionBytes` 只比较值节点原始字节。`expressionGroups` 单独列出所有重复值节点的字节相等组。表达式相同且别名不同的项也在后一列表。
- `status=duplicate` 需有同名证据。`unique` 要求全部名称可确认且无同名。`unknown` 覆盖其余情形。缺少星号展开结果或未显式命名的运算与函数等生成名时，保留其他可证明的组并置 `complete=false`。不支持的语法、错误选区、超预算则清空全部项和组。上限为文件 32 KiB、4,096 个语法节点、深度 64、128 个投影项。

## 冻结分母

[离线评测](projection_names.py)先手写表达式、标签分组编号、截断标志和名称来源，再用拼接字节计算位置。没有使用解析器或引擎构造真值。64 个位置中完整同名 29 个、完整唯一 17 个、部分可知 8 个（其中 2 个已证同名）、整体保护 10 个。覆盖省略 AS、同名不同引用、重复表达式、限定列、嵌套作用域、多语句、引号、UTF-8 截断、星号、未知生成名、错位、方言和预算。锁定清单 SHA-256 为 `fb1d08f497b972ccd6bf81f01f0773b05a112a5146158fc4c10070413bd097d8`。

另用 SQLFluff 3.4.2 的 [AL08.yml](https://github.com/sqlfluff/sqlfluff/blob/5f6d8626c8c13537866ec476e82bb9781afb32ac/test/fixtures/rules/std_rule_cases/AL08.yml) 和 [MIT 许可](https://github.com/sqlfluff/sqlfluff/blob/5f6d8626c8c13537866ec476e82bb9781afb32ac/LICENSE.md)。两文件按原始字节核对 SHA-256，分别为 `0c1a85eac5dfce74d524196afee4f67b85665da4e0821d22fbc25d18e00c794e` 和 `74be6306100baa19b0bada4ee1f61156223a2424cb690a5e3ea1d7301043bc64`。仓库不附原文。原始 92 行的所有 8 个标签与对应字面文本均入清单。只去掉共同缩进，不解析任意 YAML。文件第 23–28 行末尾逗号不适合此 PostgreSQL 子集，保留整例和上游三处警告涉及的重复组，跳过查询。第 66–68 行按 Snowflake 配置，亦保留并排除。其余 5 条警告和 1 条静默单列，以完整位置、重复组和标签核对诊断一致性。上游有省略来源的表达式片段，仅比较标签。辅助清单 SHA-256 为 `6a1568c550e7861919c7c0153e58584adf992639cd423a8f6864a14b2237b32e`。

旧引擎 `891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b` 在同一位置查询 `syntax,sql_projection`。前者提供简单拼写上下文，单列可读取全部项名称及原拼写重复的选区数。这种观察没有验证名称的折叠、截断、别名覆盖和准确位置。后者查询分组或排序引用。两者均不作同名事实得分。

每个样例独立建快照，同位置重复、正逆序分开。精确核对完整项、组序号与值节点字节组。保留错位、未知、过度断言、解析器拒绝、异常和不稳定。被拒绝的输入即使是保护例也不计成功。清单与答案摘要对按键排序的紧凑 JSON 计算，答案摘要不含时间。命令拒绝覆盖已有输出。

```sh
python -B -m evaluation.quality.projection_names freeze --fixture fixture --out inventory.json
python -B -m evaluation.quality.projection_names baseline --fixture fixture --out baseline.json
python -B -m evaluation.quality.projection_names candidate --fixture fixture --out first.json
python -B -m evaluation.quality.projection_names candidate --fixture fixture --reverse --out reverse.json
python -B -m unittest discover -s tests -p test_projection_names.py
```

省略 `--fixture` 只运行自写组。基线和候选分别在相应引擎目录运行。

## 首轮与复核

Tree-sitter 0.25.2 和 tree-sitter-sql 0.3.13，单核串行。旧版走公开查询，候选在相同快照上直接调用模块，未使用公共调度缓存。初次总耗时含创建快照及加载模块。表内时间是每轮 64 个选区的累计毫秒。由于入口与事实数量不同，时间仅供估算成本。

| 轮次 | 完整同名 | 完整唯一 | 部分同名 / 部分未知 | 整体保护 | 证据偏差 | 加载拒绝 | 初次 / 重查 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 首轮 | 26 | 17 | 2 / 6 | 8 | 1 | 4 | 56.009 / 3.184 |
| 复核 | 27 | 17 | 2 / 6 | 8 | 0 | 4 | 51.601 / 3.595 |
| 复核逆序 | 27 | 17 | 2 / 6 | 8 | 0 | 4 | 61.005 / 3.766 |

旧版 `syntax` 在 60 个可查位置中有 58 个完整上下文。32 个位置可为每项读取一个简单名称，13 个含原拼写重复。旧版 `sql_projection` 同位置完整答案为零。两项合查初次 53.069 ms，重查 3.470 ms。补充的 AL08 共 6 个可查位置，旧版可读全部简单名称，4 个有原拼写重复。

首轮把 `SELECT ALL` 的修饰符算进了第一项。Tree-sitter 将其表示为最左操作数上的一元操作。名称分组正确，值区间、投影区间和重复表达式组不符，计为证据偏差。修复限定在列表首部，后续还补充对语法树可能误作函数的 `DISTINCT ON`、重复修饰符和异方言标识符的保护。首轮和复核只有上述一个自写位置的响应发生变化。另一项解析边界是合法的双写引号及部分无引号多字节名称可能被解析器拒绝。两个可判同名样例因此未答。方括号别名和尾逗号两个保护样例也没有合法选区。四项均留在分母中。

AL08 两轮候选均对齐 5 条警告和 1 条静默。另 2 条排除原因保持不变。旧版和复核答案各自正逆序逐字段相同，同快照复查无变化。独立的[九组单测](../../tests/test_projection_names.py)还覆盖修饰符加注释换行、四字节边界、答复隔离、跨快照拒绝和预算边界，不另加到样本数。

| 轮次 | 引擎 SHA-256 | 课堂响应 SHA-256 |
| --- | --- | --- |
| 旧版 | `891416c0da4a4f4f472b075a941159838776bed5d409a50f730457a8bc908a6b` | `7ffeb870809c61378fe5d7730d7c7d5884c46c81ded3aa396f2994a2aaa281c6` |
| 首轮 | `480d03e3349f889602aecb933c0c1588355af59710a2db5efa29ce1384d78b34` | `1b9c618155cb1c75287a28f6d28c836a0935473c6e6e33ed668eb0fdf170619a` |
| 复核 | `612ec29bd183a8847439bfb9194f5c64560996634a78071911d7a22a3d097c11` | `2f79f345b27f4fce68b404120c1ff58046fe97bac7ed66447cebf54c7df4e50a` |

AL08 响应摘要旧版为 `e9541bab790a6ac18267bb3ed37f22cc2f0a836eacaddfe01c55873ca9799a23`，首轮与复核均为 `d3899cf423d3e707ce51a680c2f8be13ea41b3d2e3ddde0a0fb95c0d63a4e604`。
