# Python 赋值前读取对照

## 先固定语料

取 [Pylint v3.3.8](https://github.com/pylint-dev/pylint/releases/tag/v3.3.8)
[功能测试目录](https://github.com/pylint-dev/pylint/tree/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/used)
中以 `used_before_assignment` 开头的全部 44 个文件。包括 24 个 Python 教学夹具、18 个预期输出与 2 个版本配置。
只读上游文件，不在仓库内保存第三方源码。全程使用 Tree-sitter，不编译、导入或执行样例，不运行 Pylint。

| 首次测量前锁定的材料，JSON 使用 LF 换行 | SHA-256 |
|---|---|
| 文件名到原始文件 SHA-256 的映射 | `2be5f821b04b118b7c6209c90582d65304bccb08d77e70b646fc90e2deffaeaa` |
| 输入摘要、遮掉注释后的摘要、候选位置、标签 | `b989eb45b965359be9c998b85fb5b39d283f8da9929166a17a7c684bc65a6d51` |

依据 [Pylint 测试读取逻辑](https://github.com/pylint-dev/pylint/blob/98942ba4126a6fe1657bad77027bcc11016d16da/pylint/testutils/lint_module_test.py#L189-L210)，
6 个没有同名 `.txt` 的文件按空输出处理，同时检查源码内的告警行标注。
102 条上游消息里有 82 条 [E0601](https://pylint.readthedocs.io/en/stable/user_guide/messages/error/used-before-assignment.html)
和 8 条 [E0606](https://pylint.readthedocs.io/en/stable/user_guide/messages/error/possibly-used-before-assignment.html)。
这 90 条全部与源码行号、列范围、变量名和行内标注一致，包含函数外与注解中的使用。12 条其他规则消息不作为这两类告警。

另外在各函数内独立枚举 127 个预期静默对照点。只取本函数中有简单名称赋值、增量赋值、赋值表达式、循环或 `as` 绑定的同名读取候选。
排除纯写目标、属性名、关键字参数名、全局与非局部声明。枚举不进入内层作用域、推导式、导入、类型或解构模式。内层函数单独枚举。
所有上游告警位置始终保留，静默仅指该位置没有这两类上游预期告警。上游可能只标注同名变量的首次使用，不能把静默视为已经证明安全读取。

共 217 个位置，涉及 21 份源码。其余 3 份没有候选位置，仍保留在输入清单里。

## 共同计分口径

1. 每份源码单独建立 `Inspector`。全部注释逐字节换成空格，保留换行。用相同的标识符范围调用 `Inspector.at`。行号从 1 开始，列和文件内 UTF-8 字节偏移从 0 开始，右端不含。
2. 仅取 `selectedUses` 指定的记录，逐项校验 ID 和字节范围。若同一位置有多份控制流副本，所有副本都要匹配。整体或任一读取的 `complete=false` 优先记未知。完整但没有唯一对应的记录集合记未配对。JSON 的 `paired` 字段独立保留是否配对成功，查询异常单列错误。
3. 旧版在至少一条相关读取的 `mayBeUnassigned=true` 时告警。新版在至少一条已知读取的 `definitelyInitialized=false` 时告警，保留 `definitelyAssigned`、`states`、`status` 与每个读取的编号。缺失确定结论时保留未知。
4. 两种分析只回答是否存在未初始化的路径，不推断 Pylint 的诊断等级。E0601 和 E0606 分别统计。对上游有告警的位置，明确告警计命中，明确不告警计漏报。静默点的明确告警计额外告警。未知、未配对、错误都保留在分母。

## 首次对照

在 Linux、Python 3.13.18 上，旧版为 `934f109` 的 `reaching`。新版在同一快照中只覆盖 `jstring/inspection.py` 和 `jstring/initialization.py`，使用 `initialization`。
两个副本生成的清单与分析前独立枚举的清单逐字节一致。

**217 个位置中，明确判断从 86 个降为 9 个。** 双方均给出明确判断的 9 个位置结论相同。余下 77 个原有判断均变为未知，其中包括 28 个原命中、1 个原漏报、16 个原额外告警和 32 个原静默。额外告警数量减少没有带来明确纠错。

| 预期 | 分析 | 告警 | 明确不告警 | 未知 | 完整但未配对 | 错误 |
|---|---|---:|---:|---:|---:|---:|
| E0601，82 个 | reaching | 32 | 1 | 34 | 15 | 0 |
| E0601，82 个 | initialization | 4 | 0 | 78 | 0 | 0 |
| E0606，8 个 | reaching | 1 | 0 | 4 | 3 | 0 |
| E0606，8 个 | initialization | 1 | 0 | 7 | 0 | 0 |
| 静默，127 个 | reaching | 17 | 35 | 69 | 6 | 0 |
| 静默，127 个 | initialization | 1 | 3 | 123 | 0 | 0 |

旧版有 131 个位置没有配上读取，其中 107 个分析不完整，24 个完整但未配对。新版有 133 个位置没有配上读取，均报告分析不完整。新版另有 75 个位置虽然配上读取但无法判断，其中 59 个涉及条件读取或不支持的读取，16 个涉及尚未建模的路径。28 个原命中转为未知，其中 26 个涉及条件读取或不支持的读取，2 个在支持的函数作用域外。

| 复核材料 | SHA-256 |
|---|---|
| 新版 inspection.py | `d17c4849ced1b244ddb840ef0c8100afdc8cb3c6b26063465075c36af0f1f639` |
| 新版 initialization.py | `470a8d68e96f0716c7ecb74c881c36b82420c06abe7aee79953366b193531ca8` |
| reaching 结果 JSON | `738ae7b53c1a60967acbdcc757cee9acdfb5f31391f5f08a41ea54bc5322289e` |
| initialization 结果 JSON | `fb54df92e13c5c5d33033f41b69c0ed6a812d21130627c87b982287077dee274` |

## 复现

在项目根目录使用已有依赖。脚本自身不联网。先把 44 个固定文件读取到仓库外，再在两个独立目录运行同一份脚本。如果当前开发文件的摘要与表中不同，得到的是该开发版的新对照。

```sh
set -eu
work=$(mktemp -d)
py=$(uv run --no-sync python -B -c 'import sys; print(sys.executable)')
base=https://raw.githubusercontent.com/pylint-dev/pylint/98942ba4126a6fe1657bad77027bcc11016d16da/tests/functional/u/used
mkdir "$work/upstream"
"$py" -B -c 'from evaluation.quality.unbound_corpus import FILES; print(*FILES, sep="\n")' > "$work/files"
while IFS= read -r file
do
    curl -fsSL --retry 2 "$base/$file" -o "$work/upstream/$file"
done < "$work/files"
for fact in reaching initialization
do
    mkdir -p "$work/$fact/evaluation/quality"
    git archive 934f109 jstring | tar -xf - -C "$work/$fact"
    cp evaluation/quality/unbound_corpus.py "$work/$fact/evaluation/quality/"
done
cp jstring/inspection.py jstring/initialization.py "$work/initialization/jstring/"
for fact in reaching initialization
do
    (cd "$work/$fact" && "$py" -B -m evaluation.quality.unbound_corpus ../upstream --inventory) > "$work/$fact.inventory.json"
done
cmp "$work/reaching.inventory.json" "$work/initialization.inventory.json"
for fact in reaching initialization
do
    (cd "$work/$fact" && "$py" -B -m evaluation.quality.unbound_corpus ../upstream --fact "$fact") > "$work/$fact.json"
done
"$py" -B -m unittest tests.test_quality_unbound_corpus
```

两个结果的 `rows` 顺序对应清单的 `sites`。按文件名、行号和字节范围核对后可以逐行比较 `outcome`、`selectedUses` 和 `uses`。输入或清单校验失败退出码为 2，单点查询错误保留其他结果并以 1 退出。
