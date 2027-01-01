# 用清单选择 review 文件

在 Windows 上，路径太多可能超过命令行长度限制。把路径保存到 UTF-8（无 BOM）的 `paths.json`，例如

```json
["src/main.py", "工具/绘图 [1].py"]
```

在仓库根目录运行以下命令，比较 HEAD 与其第一父提交中的函数。

```sh
source-flow review --units --base HEAD~1 --head HEAD --files-from paths.json
```

清单必须是非空 JSON 字符串数组，最多 2 MiB，与命中记录、收据和契约共用 `--input-bytes` 配额。清单文件路径相对当前工作目录解析。路径按输入顺序读取，以仓库根目录为起点，用 `/` 分隔。`[1]`、`*` 等字符按字面匹配。重复路径、空字符串、绝对路径和含 `..` 路径段的条目都会导致整份清单被拒绝。

文件数默认最多 256 个，可用 `--max-files` 调整。`--files-from` 不能与位置参数 `FILE` 混用，也不能用 `-` 从标准输入读取清单。
