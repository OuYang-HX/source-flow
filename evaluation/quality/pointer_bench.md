# PointerBench 局部对象别名对照

使用 [PointerBench 原版微型测试](https://github.com/secure-software-engineering/PointerBench/tree/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01/src)。
[研究项目介绍](https://blogs.uni-paderborn.de/sse/tools/pointerbench/)和[配套论文材料](https://drops.dagstuhl.de/entities/document/10.4230/DARTS.2.1.12)
说明了这套教学程序的用途。只从上游固定提交读取源码，仓库不含第三方源码副本。
不编译、加载或运行这些 Java 文件，不查询真实应用。

## 分析前固定的输入

按[提交 4541c31](https://github.com/secure-software-engineering/PointerBench/commit/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01)
的目录列出全部 45 份 Java 源文件。36 个用例来自 basic、collections、cornerCases 和 generalJava，另有 9 份辅助定义。
每次只向引擎提供一个用例和同一组辅助定义。不同用例不互相补充符号。

| 材料，JSON 使用 LF 换行 | SHA-256 |
|---|---|
| 相对文件名到原始字节 SHA-256 的映射 | `12761ce79c90427e1b42c8c1b94bd2e7132f4498f6ce0022a4e77eb271b4899d` |
| 含输入摘要、脱去注释和答案后的摘要、调用位置、断言与适用性的清单 | `0c92d7a6fd6883dcddff6705af61dee8f7a92cd98451c3c13ac759078d852809` |

原始文件里有一个非 UTF-8 字节，位于作者注释。先按原字节校验，再用 Tree-sitter 定位全部注释与 `Benchmark.test` 两个参数中的字符串内容，逐字节替换为空格并保留换行。传给引擎的文本均为 ASCII。调用语法、字节坐标和原程序的其他字符串保持不变。

## 断言与判定

按[上游别名评测说明](https://github.com/secure-software-engineering/PointerBench/blob/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01/README.md#alias-analysis)，只问两个引用是否**可能**指向同一对象。
每个调用点先对所有分配点的 `mayAlias` 取并集，再从 `notMayAlias` 的并集扣除这些名称。不给未列出的变量补阴性，也不把 `notMustAlias` 当成互斥。对上游 `mustAlias` 与去重后的 `notMayAlias` 冲突的关系不计分。

36 个调用点共有 120 条去重关系。33 个调用点的 74 对局部引用或形参进入比较，26 对预期可能别名，48 对预期不同。其余 46 条按下列顺序标记为不适用，每条只归一类。

| 原因 | 数量 |
|---|---:|
| 与自身比较 | 35 |
| `NULLALLOC`，无可比较的对象分配 | 3 |
| 上游必然别名与不可能别名冲突 | 2 |
| 字段访问路径 | 3 |
| 基本类型变量 | 3 |

在 [空实现的测试标记方法](https://github.com/secure-software-engineering/PointerBench/blob/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01/src/benchmark/internal/Benchmark.java)
调用处查询 `Inspector.at(..., facts="aliases")`。只比较该语句后的快照。分析不完整、对象未知、非对象值混入或缺少明确对象时保留未知。找不到唯一可见的同名变量时记为未配对。
完整快照中 `pairs` 的 `may` 与 `must` 都满足可能别名。仅当两个对象集合已知、非空、互不相交并且没有显式别名关系时才判不同。查询失败单独计错。

## 首次基线

Source Flow `934f109` 在 Linux、Python 3.13.18 上查询了 33 个有适用关系的调用点。另 3 个调用点只含不适用关系。

| 上游预期 | 关系数 | 判为可能别名 | 判为不同 | 未知 | 未配对 | 错误 |
|---|---:|---:|---:|---:|---:|---:|
| 可能别名 | 26 | 11 | 0 | 15 | 0 | 0 |
| 不同 | 48 | 0 | 7 | 41 | 0 | 0 |

74 对中有 18 对给出明确结论，11 个别名结果含 7 个 `must` 和 4 个 `may`。其余 56 对未知。
其中 24 对涉及字段解析，18 对涉及对象初始化，15 对涉及可覆写方法，同一对可以有多个原因。
只对照这批上游标注。结果不能推算真实程序准确率，也没有验证运行时路径是否可行。
基线 JSON（LF 换行）的 SHA-256 为 `97041e5213529785e10cf135b6bbe03d512b2771919421d9760b0e4d3c3809b5`。

## 复现

在项目根目录使用已有依赖。将上游文件写到仓库外，评测脚本自身只读本地文件。先核对清单，更换引擎时沿用同一输入与脚本。

```sh
fixtures=$(mktemp -d)
base=https://raw.githubusercontent.com/secure-software-engineering/PointerBench/4541c31ae2c5406c9cd4eba0caa9ecd05cf0ae01
uv run --no-sync python -B -c 'from evaluation.quality.pointer_bench import FILES; print(*FILES, sep="\n")' > "$fixtures/files"
while IFS= read -r file
do
    mkdir -p "$fixtures/$(dirname "$file")"
    curl -fsSL --retry 2 "$base/$file" -o "$fixtures/$file" || exit 1
done < "$fixtures/files"
uv run --no-sync python -B -m evaluation.quality.pointer_bench "$fixtures" --inventory
uv run --no-sync python -B -m evaluation.quality.pointer_bench "$fixtures"
uv run --no-sync python -B -m unittest tests.test_quality_pointer_bench
```

`--inventory` 的 `sha256` 给出原始文件名与摘要映射。基线 `counts` 按预期类别分别计数，`inapplicable` 保留不适用原因，`cases` 可按文件名、调用位置及变量名回查。输入或清单校验不通过时不计分，退出码为 2。查询错误仍会保留其他结果，退出码为 1。
