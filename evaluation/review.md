# 把 Source Flow 接到 PR 检视流程

0.12.0 的按需数据流、类型、扩展控制流和函数复用见[数据流与增量检视指南](dataflow.md)。

使用 `interproc`、`parameters` 或 `aliases` 比较跨过程证据时，见[0.8.0 增量检视示例](interproc.md#接入增量检视)。

从 0.7.0 起可以直接用 `review --units` 比较函数，无需 ast-grep 记录。也可以用 `--facts` 为既有记录选择程序分析项。详见[函数、符号、控制流与值查询](analysis.md)。以下示例和默认字段描述沿用 0.6.0 的字符串检视模式。

假设一个 PR 只改了标题定义，显示标题的代码没变。如果先把命中记录限制到 Git 新增的行，调用处就会被漏掉。这里把“本轮需要检视哪些位置”和“这些位置的值、依据有没有变化”分开处理。

1. 用现有规则或缓存提供本轮关心的 ast-grep 记录，包含希望重查的未改动位置。
2. 显式列出这些记录的文件及必要的声明、导入文件。工具只读取清单中的 Git 对象，源码中的路径和命中记录都不能扩大读取范围。
3. 比较选定位置的事实。保留完整本地报告，或按字节预算把待复核项交给后续检视环节。

## 选择版本和输入

下面假定已安装命令行入口。直接使用源码时，把 `source-flow` 换成在工具根目录执行的 `uv run --no-sync python -m jstring`。只用本地 Git 提交，可以在目标仓库之外执行。目标代码无需编译、导入或运行。

```sh
repo=/path/to/ui
head=$(git -C "$repo" rev-parse HEAD)
base=$(git -C "$repo" merge-base origin/main "$head")
source-flow review --repo "$repo" --base "$base" --head "$head" \
  --after head.ndjson --capture TITLE --format context-pages \
  -- ui/panel.py ui/labels.py > review.ndjson
```

`--base` 严格使用传入的版本。示例为 PR 选取共同祖先，直接比较两个指定提交时可以传入各自的 SHA。两端对象需要已在本地。工作区改动、Git 的换行转换和检出过滤器不参与读取。不要向程序传入不受信任的 Git 仓库配置。

| 使用场景 | 额外输入 | 输出 mode 与边界 |
|---|---|---|
| 日常 PR，只有新版记录 | `--base BASE --after head.ndjson` | `mapped` 将可确认字节一致的新版位置映射到旧版并重新求值。不能证明旧版规则也命中该位置，不能报告消失的记录 |
| 两版规则结果都在 | 再加 `--before base.ndjson` | `paired` 先按位置配对，必要时用两侧唯一的同名作用域辅助比较。可以报告两组记录的增删 |
| 空基线 | 省略 `--base` 和 `--before` | `snapshot` 把全部输入视为新增。可以传入全仓的选定材料，仍受资源上限约束 |

`--head` 默认为 `HEAD`，`--after` 默认为标准输入。两版记录均支持 UTF-8 JSON 数组或 NDJSON，使用同一套规则。不同规则取不同变量时用 `--bindings rules.json` 替换 `--capture TITLE`，例如 `{"label":"TITLE","heading":"TEXT"}`。输入记录与映射表文件相对于命令执行目录。源码清单使用仓库根目录下以 `/` 分隔的相对路径。记录允许前导 `./`。文件须是普通文件，有增删时列出两侧路径的并集。

记录的 `text` 与 `range.byteOffset`、`metaVariables.single` 下捕获的原文和区间，都必须与对应提交逐字节一致，使用左闭右开区间。路径越界、捕获缺失、语言冲突或陈旧位置会让整个命令报错，退出码为 2，不输出部分报告。不要拿经过换行转换的工作区偏移直接套用到不同的 Git 字节上。

## 读取报告

默认的 `--format report` 输出单份 JSON，包括 `schemaVersion`、两端提交 SHA、选定清单内的 `changedFiles`、解析失败的 `sourceErrors`、超过位置映射限制的 `mappingLimited`、`summary` 和 `items`。每项保留规则、捕获、状态、`needsReview`、原因，以及已有版本上的行号、作用域、匹配与捕获字节区间、值类别和求值步骤。行号从 1 开始，字节偏移从 0 开始。只有显式指定 `--include-values` 时才附上候选字符串。

| status | 解释 |
|---|---|
| `unchanged` | 位置能精确对应，已知值、作用域指纹与求值证据一致。这是唯一不进入待复核清单的类别 |
| `impacted` | 匹配原文没变，但作用域、已知值或求值依据有变化。例如只改了被引用的常量 |
| `changed` | 位置无法原样映射，按文件、规则、捕获、唯一有名作用域辅助配对，始终保留复核 |
| `added` / `removed` | 新增或消失的输入记录。重命名按不同路径处理。记录消失并不能证明源码已删除 |
| `unpaired` | 两侧无法可靠配对，不按序号猜测。可能各保留一项 |
| `unresolved` | 对应位置存在未知、证据截断、作用域预算不足或所选源码解析错误等情况 |

同一个项目中，旧记录没有对应新版记录时，只有 `paired` 模式能看见这一侧。新增或变更项也可能是未知，读取每侧的 `kind` 和 `reason`。所有状态只描述选中位置的字符串事实。未变不代表程序行为等价，未知也不能据此判定输入来源或风险。

### 给后续检视环节

- `--format context-pages` 一次分析输出多行，每行一份完整 JSON。只包含待复核项。每页 `offset` 表示已输出的条数，`omitted` 为剩余条数，最后一页应为 0。
- `--format context` 只输出第一页。若 `omitted` 大于 0，请改用分页模式。单项或摘要装不下一页时命令报错。
- 每侧列出至多四个不同的证据位置，按距求值结果由近到远排列为 `[文件, 行号, 操作]`。`moreEvidence` 表示还有未列出的证据位置或求值过程已截断。可按提交和位置在本地取上下文。
- 两种精简格式均不复制命中原文、消息或候选值。路径、规则名、作用域与原因仍可能包含项目标识符。工具不会上传任何内容，也不会调用模型。

默认情况下命令行在内存中保留已编码的各页，确认最后一项也能放入一页后，逐页写出。没有整份字节串的第二次拼接。使用 `--format context-pages --spool-pages` 时，多页结果累计超过 256 KiB 可转入系统临时目录。文件可能包含路径、标识符、行号和原因。单页直接输出。需要可用的临时空间，结束时关闭文件。两种模式均在首次写出前完成序列化与页限制校验。写出过程中标准输出设备出错仍可能产生不完整的流。单页上限不限制完整分析报告的大小。

## 多次比较同一个基线

```python
from jstring.review import PreparedBase, review

before = {"layout.py": b"def width(x): return x + 1\n"}
baseline = PreparedBase(before)
for number in (2, 3, 4):
    head = {"layout.py": f"def width(x): return x + {number}\n".encode()}
    report = review(before, head, facts="parameters", prepared_base=baseline)
    assert report == review(before, head, facts="parameters")
```

同进程顺序调用时复用基线语法树和已完整登记的函数清单。调用者仍传入完整的 `before`，可换用内容相同的字典。文件集、任一文件字节或 `java_index`、`incremental_syntax` 不一致时按普通调用处理，不覆盖原基线。支持显式记录与函数比较。每次建立自己的求解状态，未保存任何后续版本或报告。释放对象即可释放基线引用。基线需要普通 str 路径和 bytes 内容，最多 512 份文件，连同 UTF-8 路径合计不超过 4 MiB。最多登记 4,096 个函数或类似单元，未完整登记的文件仍按原路径遍历。输入限额无法直接换算为语法树常驻内存。单个版本或经常更换基线时，直接调用更省事。[计时和回退开销](quality/prepared.md)包括对象的准备时间。

## 成本与限制

默认最多 256 条不同源码路径，双版本合计 8 MiB 源码、8 MiB JSON 输入、2,048 条输入记录。Git 读取阶段总计限时 10 秒，不含解析与求值。可用 `--max-files`、`--max-bytes`、`--input-bytes`、`--max-records`、`--git-timeout` 调整。单页默认 65,536 字节，`--context-bytes` 包含结尾换行。完整报告不受单页上限约束。

Git 批量读取并去重 blob。未变的语法树复用。按共享名字解析环境的语言分组，组内文件、语言和解析状态都相同时，两版查询合并求值。任一成员有变化就重新计算该组的选定查询。例如 JS、TS、TSX 与 ArkTS 共用一组。不会跨进程保存源码、查询或索引。

位置映射只为命中位置和证据涉及的文件建立，使用唯一行和锚点之间逐字节一致的区域。不同内容的文件任一侧超过 50,000 行就放弃该文件的映射。作用域指纹覆盖最近的有名函数体和可识别的外层声明头，无有名函数时回退到文件。空白或注释也可能导致额外复核。最多上溯 128 层，作用域内容摘要合计最多 32 MiB。各语言没有统一的类型和装饰器解析。当前不会自动扩展调用图、查找所有受变更影响的文件或证明完整语义等价。

Python 调用见[可运行示例](../examples/review.py)。`jstring.review.review` 接收两个以仓库相对路径为键、原始字节为值的映射和已解析记录，不要求安装 Git。内存调用者自行限制源文件和 JSON 大小，记录数仍受 `max_records` 约束。可以用 `jstring.review_context.context_pages` 将同一份报告分页，无需重新分析。

## 性能复现

```sh
uv run --no-sync python bench.py --review
uv run --no-sync python bench.py --review --linked
```

本机 Apple Silicon、CPython 3.12.14，预热一次再取七次中位数。两组都只改一份依赖，调用处不变。计时包含内存中两个快照、批量求值、事实对比和第一页上下文编码，排除 Git、ast-grep、进程启动、读取和输入生成。

| 合成工作量 | 稳定 | 受影响 | 未决 | 待复核 | 中位耗时 |
|---|---:|---:|---:|---:|---:|
| Java，202 个文件，2,000 条 | 1,990 | 10 | 0 | 10 | 443.8 ms |
| 多语言，900 个文件，800 条 | 549 | 1 | 250 | 251 | 128.8 ms |

多语言样例以 Python 接口直接传入内存文件，文件数超过 CLI 默认值。第一页容纳 107 条，另有 144 条可通过分页导出。这里的筛减比例由样例结构决定，无法据此推算真实项目误报率。
