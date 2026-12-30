# 绘画课 SQLite 字面量与证据位置

首次对 .33 的独立测量中，15 条单记录 INSERT 的 42 个字面量判定全部通过，6 个超出范围的请求均保留未知。每个请求使用两个新 Inspector 实例，48 对完整响应逐字段同型相等。这个稳定性结果限于同一进程。题目为人工选例，同一语句中的判定共享上下文，不能据此估算其他语法的表现。

题目和逻辑存储类由人工预设。普通表成功写入，无主键、触发器或改写。INTEGER 和 NUMERIC 将题内十进制数字串转成整数，REAL 将数字转为实数，TEXT 将整数转成文本，BLOB 保留原类。NULL 保持不变。允许集合只用于比较。未运行 SQL 或编译样题。

按生成顺序从零编号，cases.json 保存源码、契约和预期。每次选择完整字面量，按 UTF-8 字节半开区间定位。正例要求文件、语言、位置、完整性、空原因、折叠后的表列名、从一开始的列序、亲和性、输入及存储类和比较结论相符。三种证据角色各出现一次，核对文件、从一开始的行号和字节区间。负例覆盖多记录、函数、多语句、SELECT 和运算，要求顶层定位正确、未完成、有非空原因、比较未知且无存储类声明。未检查负例的证据内容。

先用伪响应和篡改对照测试，再将脚本、测试与题目摘要保存到 frozen.sha256。之后才加载被测接口。responses.json 依序保留两次原始响应，score.json 记录每项错误，measured.sha256 固定这两份结果。未用结果调整题目或评分，也未用于训练。

在交付根目录使用 Python 3.13 标准库离线复核。collect 仅用于首次采集，拒绝覆盖已有结果。

```sh
d=evaluation/quality/results/sql_range_exercises
sha256sum -c "$d/frozen.sha256"
sha256sum -c "$d/measured.sha256"
python3 -B -m unittest discover -s tests -p test_sql_range_exercises.py
python3 -B evaluation/quality/sql_range_exercises.py replay
```
