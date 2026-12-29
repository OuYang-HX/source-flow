# ECMAScript 函数内不可达语句对照

## 固定输入与清单

使用 [ESLint v9.39.1](https://github.com/eslint/eslint/releases/tag/v9.39.1) 的完整
[no-unreachable 测试文件](https://github.com/eslint/eslint/blob/e2772811a8595d161870835ff04822b25a2cdf45/tests/lib/rules/no-unreachable.js)。
上游采用 [MIT 许可](https://github.com/eslint/eslint/blob/e2772811a8595d161870835ff04822b25a2cdf45/LICENSE)。
测试文件另行读取。只用 Tree-sitter 解析文本，不需要 Node、ESLint，也不编译、导入或执行测试文件和其中的 JavaScript 片段。

| 首次分析前固定的材料 | SHA-256 |
|---|---|
| 上游原始字节 | `862b0177bcfcd149bbc15f7dd4545e7ed5ea27b9cbf560e0347714555f36884b` |
| `--inventory` 清单 JSON，LF 换行 | `2e143d4570a4f6bc846940cd47914527a97d0d9fa36325ed7487833ecf29b654` |

按 [RuleTester](https://eslint.org/docs/latest/integrate/nodejs-api#ruletesterrun) 两个数组的原始顺序逐项读取。
全部 67 个用例都有静态字符串或无插值模板，67 个片段均可提取并解析，无法提取与解析失败各 0 个。
总计 43 个预期诊断，20 个只给出消息类型，12 个给出完整行列范围，11 个只给出列。

| 上游分组 | 总数 | 纳入的函数用例 | 范围外的顶层脚本 | 范围外的类用例 |
|---|---:|---:|---:|---:|
| `valid`，预期静默 | 31 | 16 | 10 | 5 |
| `invalid`，预期告警 | 36 | 22 | 6 | 8 |

选取有函数、生成器或箭头函数且不含类的片段。不把脚本包装成函数。
[上游规则](https://eslint.org/docs/latest/rules/no-unreachable) 还检查派生类的字段初始化，本实验不评价这一语义。
范围外的 29 个用例和 17 个诊断均保留为 `unscored`，不计入未知或静默。

## 查询与计分

1. 清单保留上游分组、组内序号、测试文件行号、每段源码的哈希、简单语句的 UTF-8 字节范围及上游诊断。独立枚举函数内的表达式语句、有初始化值的变量声明、返回、抛出、跳出和继续语句。共 108 个位置，静默组 42 个，告警组 66 个。
2. 把片段内注释逐字节替换为空格，保留换行，避免把提示性注释传给引擎。每个片段使用独立的 `Inspector`，按完整语句字节范围查询 `facts="reachability"`。分析完整时 `mayReach=false` 表示不可达，`true` 表示仍有可能可达。不完整记 `unknown`，查询失败或格式异常记 `error`。
3. 用例级问题是有没有至少一条候选语句被确认不可达。查询出错优先计错误。否则只要存在一条不可达就记 `unreachable`，余下有未知则记未知，全部保留路径才记 `may-reach`。静默仅表示 ESLint 不预期发出告警，不能证明所有路径可行。
4. 22 个正例中，14 个仅有消息类型，记 `case-only`，不推断位置。另外 8 个有 12 个完整诊断区间。行列从 1 开始，按 UTF-16 列换算为 UTF-8 字节，右端不含。在每个区间内，对被完整包含的候选语句再问一次是否至少有一条不可达。区间没有候选时记 `unscored`。区间可以合并多条语句，命中区间不代表精确复现诊断边界或全部语句。

## 首次基线

Source Flow `934f109` 在 Linux、Python 3.13.18 上测试。上游给出完整区间的 12 个诊断中，每个区间都至少有一个候选被判不可达。

| 函数用例 | 数量 | 存在不可达 | 可能可达 | 未知 | 错误 |
|---|---:|---:|---:|---:|---:|
| 预期告警，仅用例级 | 14 | 10 | 0 | 4 | 0 |
| 预期告警，有区间 | 8 | 8 | 0 | 0 | 0 |
| 预期静默 | 16 | 0 | 13 | 3 | 0 |

108 条语句中，28 条不可达，67 条可能可达，13 条未知，0 条错误。4 个未知正例涉及非局部或未绑定变量写入，3 个未知静默用例涉及嵌套声明或 `yield`。这些统计只适用于这一组教学片段。

**位置校验。** 初测发现自动分号插入使一条语句的原始范围包含行尾注释。遮掉注释后，原范围无法匹配节点。脚本现在对全部片段重解析并校验语句数量、顺序与起点。终点只允许去除尾部空白。原始范围仍在 `sites`，查询范围在 `observations`。清单没有变化，只有一条语句从未知变为不可达，用例与诊断区间的结论全部保持不变。

| 复核材料（JSON，LF 换行） | SHA-256 |
|---|---|
| 初测结果，保留原范围时的记录 | `4baaaed50a88f5002afa181b29a42f3f8577a8c2621427e5421a8082ef606b7b` |
| 按 67 个用例原序排列的实际查询范围 | `ca0876a5292121b4ec1615bb415656c10e4e5eaf1f9bb1d0ea8f43559a7d8692` |
| 校验后的基线结果 | `be51f9c1218d502453c228c2a6c3a0f733df897bcd44e6c928bdcc735b0fed48` |

## 复现

在项目根目录使用已有依赖。脚本不联网。先读取锁定清单，换引擎时保持输入、脚本与清单一致。

```sh
fixtures=$(mktemp -d)
url=https://raw.githubusercontent.com/eslint/eslint/e2772811a8595d161870835ff04822b25a2cdf45/tests/lib/rules/no-unreachable.js
curl -fsSL "$url" -o "$fixtures/no-unreachable.js" || exit 1
uv run --no-sync python -B -m evaluation.quality.ecma_corpus "$fixtures/no-unreachable.js" --inventory
uv run --no-sync python -B -m evaluation.quality.ecma_corpus "$fixtures/no-unreachable.js"
uv run --no-sync python -B -m unittest tests.test_quality_ecma_corpus
```

输入、原始清单或实际查询范围的校验失败时退出码为 2，不计分。单次查询错误会保留其他查询结果，退出码为 1。
