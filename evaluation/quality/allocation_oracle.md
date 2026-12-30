# Java 新建对象和调用链的独立测量

在手写的绘图算术练习里，给定若干显式 Java 源文件，问同一个读点从不同无参入口到达时取什么值。只做源码查询。评测不构建项目，不装载、编译或执行 Java，也不假定入口真的会被调用。所有跨文件关系均限于该题的内存快照。

## 语义和边界

* 按 [JLS 15.9.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.9.4) 和 [15.12.4.4](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.4.4)，普通无类体的 `new Tile()` 正常完成后给出确切的运行时类，动态查找从这个类开始。类和方法都可以没有 `final`。显式匿名类、改写接收者和不同声明不能据同名绑定。
* 普通顶层类只有隐式 [默认构造器](https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.8.9)。对明确初始化后没有写入的[局部变量](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.12.4)可沿复制链保留对象身份。按 [JLS 15.12.2](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2) 区分形参数量、类型和更具体的方法。确有唯一解的重载保留精确数学标签，工具也可以拒答。
* 每条路径都以调用无参入口为条件。仅考虑普通局部正常流、显式调用和小整数或布尔实参。不会推导真实调用次数、编译成功或潜在外部调用。只有明确给出的目标、根和整组参数能支持完整回答。祖先源码缺失时不补齐类型图。缺文件控制是刻意不闭合的片段。
* 生成器用声明式标记擦除后的位置，零起 UTF-8 半开字节和行号从 1 开始。手写的参数对换、线性算术和分支公式给出每条调用链的结果。没有基于待测工具的分类、解析器标签或实际运行。两处形参直接读取与完整表达式分别询问，不能把不同调用的实参拼起来。

## 预登记

15 个层各有 6 族，每族两组常量，每个快照 3 个读点。总计 90 族、180 个快照、540 个请求。分层包括普通新建、括号、不变局部别名、多入边、转发、算术传递、守卫、布尔、声明所属者、可判重载、静态对照、开放输入、其他目标、混合证据和预算压力。静态对照单独报告。全体已知链的观察次数为 1,344，包括 45 次跳过和 756 次压力观察。同一链在三个读点分别计数。

先在新目录写全部题目、标签和脚本哈希，再用独立随机种子在各层按族等分。每组 270 个请求，三个选点与两组常量始终同行。相似的开放和混合形状绑定到同一半，压力层两半都必须包含宽度和深度。随机顺序若把两种压力形状完全分开，只交换中间两个位置。签封期间种子和全部题目保密。重放时传入原始 `draw.json`，新抽签不能替代原分组。

| 模式 | 每组请求数 | 如何读分数 |
|---|---:|---|
| closed | 198 | 每条已知链和值都应精确，允许保守未决 |
| open | 36 | 没有完整可绑定的链，拒答须有原因 |
| mixed | 18 | 保留已知链且明确整体不完整 |
| pressure | 18 | 保留超深或超宽的全部已知真值，限额拒答单列 |

## 判定和复现

使用 `Inspector(sources).at(file,start,end,facts=...)`。两版只换键名。选区元数据、完成状态、原因及调用链均按首答核对。链内顺序由内至外，每个调用点为完整方法调用的文件、行和字节范围。链之间顺序无关。同一行的不同调用、同值不同来源均单独计数。跳过要求 `mayReach=false` 且没有值，未闭合行要求空的 `mayReach` 和非空原因。布尔与整数严格区分。

按模式和按层分别统计。精确、保留已知子集、保守无解、明确限额、仅有部分已知、丢失已知链、错值、额外链、重复链、错误闭合、位置或格式错误和异常都有独立结果。用 `chains` 查看匹配、遗漏、错值和额外行。未闭合行不作证据。压力项如确实给出完整真值也可得精确。含 limit、budget 或 exceed 的拒答另记为 capped，避免把所有未知都归结为限额。形参与实参的 evidence 位置只作独立诊断，不参与主评分。未进入的调用不要求参数证据。

```sh
python -B -m unittest discover -s tests -p test_allocation_oracle.py
python -B -m evaluation.quality.allocation_oracle freeze --root panel --draw draw.json
for part in development holdout
do
  for key in contexts allocation_contexts
  do
    name="$part-$key"
    python -B -m evaluation.quality.allocation_oracle run --facts "$key" \
      --questions "panel/$part/questions.json" --out "$name.json" > "$name-time.json"
    python -B -m evaluation.quality.allocation_oracle run --facts "$key" --reverse \
      --questions "panel/$part/questions.json" --out "$name-reverse.json" > "$name-reverse-time.json"
    python -B -m evaluation.quality.allocation_oracle score --labels "panel/$part/labels.json" \
      --responses "$name.json" --out "$name-score.json"
    cmp "$name.json" "$name-reverse.json"
  done
done
```

初次登记省略 `--draw`。两次 run 要各用新进程，旧键用已锁定的旧引擎，新键用独立候选。每个快照使用一个 Inspector，首次和重复应答全部留存。逆序同时反转快照、选点和源文件输入顺序。即便正文顺序不同也保留两份原始记录，独立评分并检查语义差异。耗时分开报告查询和总用时，时间不进入回答哈希。任何输出文件都要求新建。
