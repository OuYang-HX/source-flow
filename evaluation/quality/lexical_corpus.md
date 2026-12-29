# Ruff F823 课堂夹具留出

选取 [Ruff 0.11.13](https://github.com/astral-sh/ruff/tree/5faf72a4d9b50c6e330165685e57fae14ca68b73) 的 [F823 官方课堂夹具](https://github.com/astral-sh/ruff/blob/5faf72a4d9b50c6e330165685e57fae14ca68b73/crates/ruff_linter/resources/test/fixtures/pyflakes/F823.py)及[配套诊断快照](https://github.com/astral-sh/ruff/blob/5faf72a4d9b50c6e330165685e57fae14ca68b73/crates/ruff_linter/src/rules/pyflakes/snapshots/ruff_linter__rules__pyflakes__tests__F823_F823.py.snap)。版本标签和固定提交的三个文件均已核对。该提交的 Pyflakes 夹具目录与快照目录各有一份 F823 文件，两份完整使用。只读取 UTF-8 原文与 Tree-sitter 语法树，不安装或运行 Ruff，不编译、导入、执行夹具，不加载其中提到的依赖。

Ruff 使用 MIT 许可，[原始 LICENSE](https://github.com/astral-sh/ruff/blob/5faf72a4d9b50c6e330165685e57fae14ca68b73/LICENSE)同时收录了上游组件声明。夹具、快照和完整许可放在仓库外的同一目录。该规则[源自 Pyflakes](https://docs.astral.sh/ruff/rules/undefined-local/)，不能把 Pyflakes 的同源用例视作独立确认。此次来源不同于已有的 Pylint 夹具，没有据此认定其代码片段与其他语料完全去重。

## 冻结输入和位置

[评测器](lexical_corpus.py)在首次测量前固定三个文件的字节摘要、语法候选、快照标签和计分策略 `F823-function-body-reads-v1`。清单 SHA-256 为 `fa47a10e4a893831f7fadd5639fd907e3599fa28db86dcd636c9c24cc7a4cc5a`。文件内容或坐标改变时拒绝评分。

| 原文件 | SHA-256 |
|---|---|
| `F823.py` | `a67da255b78afdffebf32e24242d5ae025a3004e619b2a220d47edd20357990b` |
| F823 诊断快照 | `5f10cf7a73cd459c783700d966d27d9f118cf403be07ab14afd55fcfab6b5311` |
| `LICENSE` | `3209c0b7fb7257c05b16433728c1e974bac40000fef171b8e9e89f095623c954` |

先独立枚举 64 个标识符。保留函数与方法正文中 20 个直接读取，包括增量赋值的旧值读取、调用目标和下标基名。不按名字排除内建、自由变量或导入来源。其余 44 处按语法位置分为头部与装饰器 17、声明 13、普通写入 7、属性名或关键字标签 5、其余函数体外 2。再将快照的 1 起始行列和名称映射成 UTF-8 半开字节区间，要求全部 5 个诊断各自精确匹配一个候选，且无重复坐标。

11 个函数或方法有 10 份不同的函数节点原始文本。5 个告警位置来自 4 份不同函数文本，去除首尾空白的告警行只有 3 种。每个原位置保留一次，重复文本不额外作为独立样本计算。剩余 15 个位置仅标为快照静默，缺少逐位置的反向真值。

## 独立判定

每项事实对同一文件、同一标识符字节区间单独请求 `Inspector.at`。预测完成后再与快照逐点关联。只接受完整且原因列表为空的证据。缺少精确读点或不完整时保留未知。坐标错位、调用异常和复查不一致计错误。

- `reaching` 要求所有选中读取都精确匹配位置。存在 `mayBeUnassigned=true` 时记为留意，全部为假且各有到达定义时记已绑定。
- `initialization` 以同样的选中读取范围检查 `definitelyInitialized`。有假值记为留意，全部为真记已绑定。
- `binding` 再校验事实本身的区间，`missing` 和 `mixed` 记为留意，`assigned` 记已绑定。未开启特殊模块或内建环境假设。

三项结果相互独立，不投票、不合并、不把未知当作静默或已绑定。首次运行后保留完整输入、标签和判定口径。今后若根据这些结果调整实现，后续同一夹具只算回归数据。

| 上游位置 | 查询 | 留意 | 已绑定 | 未知 | 错误 |
|---|---|---:|---:|---:|---:|
| 告警 5 | `reaching` | 3 | 0 | 2 | 0 |
| 告警 5 | `initialization` | 3 | 0 | 2 | 0 |
| 告警 5 | `binding` | 5 | 0 | 0 | 0 |
| 静默 15 | `reaching` | 0 | 2 | 13 | 0 |
| 静默 15 | `initialization` | 0 | 2 | 13 | 0 |
| 静默 15 | `binding` | 0 | 2 | 13 | 0 |

首轮 `binding` 的 5 个告警均为 `missing`。静默位置的大量未知仍需保留。这组结果只能说明一份小型工具夹具上的位置覆盖，不能推断真阴性率或通用准确率。

Linux x86-64、Python 3.13.5 首轮运行，每项事实 20 次首查均新建快照，随即复查同一位置。总耗时包含首次构造和公开查询，排除夹具读取、清单生成和计分。实测首次 / 复查共计毫秒，`reaching` 为 37.76 / 1.16，`initialization` 为 37.52 / 1.01，`binding` 为 14.66 / 1.24。样本很小，不作为性能排序依据。

## 离线复现

从以上固定提交保存三个原始文件到同一目录，沿用上游文件名 `F823.py`、`ruff_linter__rules__pyflakes__tests__F823_F823.py.snap`、`LICENSE`。跨机复制时保留原始换行。命令中的目录参数指向这份副本。[离线单测](../../tests/test_quality_lexical_corpus.py)仅用自写微例，不需要上游文件。

```sh
python -B -m unittest tests.test_quality_lexical_corpus
python -B -m evaluation.quality.lexical_corpus /path/to/ruff-0.11.13 --manifest-only
python -B -m evaluation.quality.lexical_corpus /path/to/ruff-0.11.13 > lexical-results.json
```
