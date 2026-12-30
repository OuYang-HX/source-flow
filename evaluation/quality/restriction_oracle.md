# Java 表达式整数像的独立复核

## 预登记范围

[问题与评分程序](restriction_oracle.py)只处理新编的纸张与色样教学算式。每个问题提供完整源码快照、一个选区和一个独立标签。源码不编译、不导入、不执行。标记删除后的目标范围是 UTF-8 半开字节区间。查询表达式的静态类型在外层返回或赋值转换之前确定。只考虑表达式能得到正常整数结果的情况。题设中省略定义的外部计算在正常返回时允许所有符合约定的整数。不存在用户输入来源、业务判定或真实运行环境假设。

依据 [Java 21 整数类型](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.2.1)、[常量变量](https://docs.oracle.com/javase/specs/jls/se21/html/jls-4.html#jls-4.12.4)、[数值提升](https://docs.oracle.com/javase/specs/jls/se21/html/jls-5.html#jls-5.6)、[方法选择](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.12.2)、[移位](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.19)和[条件表达式](https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html#jls-15.25)。整数除法向零取整。窄化和溢出显式计算模结果。对带符号右移和逻辑右移分别处理。操作数提升后的左侧为 int 时距离取低五位，为 long 时取低六位。局部重读和重复的纯方法实参保持关联。

手写的数学函数只接受整数或布尔输入。对有限域穷举完整笛卡尔积，排除不能到达或不能正常产生结果的赋值。已由显式守卫限定的整数只枚举该守卫许可的范围。宽域使用有推导说明的精确数学值域。真值记录为排序、不相交且互不相邻的闭整数段，连同静态类型和枚举次数存储。端点和基数用十进制字符串，避免损失真值精度。一个快照只计一道题，枚举步数、逆序和重复查询均不增加分母。

两组按语义家族分开，没有共享题目或相同源码快照。开发组 52 题，其中 36 个有可展示严格区间，2 个只有集合具有严格信息，8 个等于静态类型全集，4 个没有正常结果，2 个有效端点超出展示范围。留出组与开发组同时登记，冻结候选包后才可启封及测量。校验值见生成器 `LOCKS`，分别对应题目和标签文件按键排序、紧凑 JSON 的 SHA-256。未登记的变体不计分。

每组至多 96 个问题。每个问题至多 3 个文件、总计 1,024 字节、65,536 个输入组合、4,096 个离散整数段。每组总枚举上限 262,144 步。单核串行运行，各进程限 20 秒 CPU。预测只读无标签的题目文件，逐次向 `Inspector.at` 发送确切选区及 `facts="inferred_constraints"`，不发送家族、证明、标签或期望类型。每题独立创建快照并重复一次，再用新进程逆序重放。首次计时含快照创建。超限中断记录为缺失，不能缩小分母。

## 判定标准

完整结论要求 `complete=true` 且 `reasons=[]`。必须提供超出类型全集的信息。区间 `interval` 的 `lower` 和 `upper` 使用整数或 null。端点按 [RFC 8259 第 6 节](https://www.rfc-editor.org/rfc/rfc8259#section-6)限定到 ±(2⁵³−1)。空端点只保留静态类型对应的原始边界。可选的 `values` 是非空、互异、安全整数的集合，最多 65,536 项。有严格集合时区间可以省略。未决回答应为 `complete=false`、非空原因、没有区间和集合。

- 对每份区间及每份集合独立计算与真值的交集基数。分别记多给数 `extra` 和少给数 `missing`。任一少给即作过窄记录，另一份回答正确也不能抵消。没有缺失但集合超出区间记作不一致。若两者均可用，使用更精确的集合比较前后版本。
- 完整且有用的结论分精确区间、精确集合、精确包络但包含空隙、仅可展示端点紧、较宽区间、较宽集合和展示受限的保守界。精确包络的多给值照实记录。仅类型域的信息、全集拒答、空域误报、空域正确拒答、可示界缺答、仅集合可用时缺答、展示受限拒答、类型注释差异和位置错位均单列。没有返回可选的静态类型注释不作错误判定。
- 初始基线和候选均使用同一公开接口。逐题比较两份有效值域的交集与各自大小，区分相同、收紧、变宽、互不包含、丢失与新增。新结果未能保留原有全集或空域保护时单独报告。任一逆序差异、重复不稳定、异常或缺失都不得用其他题的收益抵消。

## 复现

[九组模拟单测](../../tests/test_restriction_oracle.py)无需加载引擎。基线包使用 [engine_digest](public_python_bindings.py) 校验，固定为 `de993b1ec5f046837862b3aa646e25d1dedf6e8df427a013103db44d2aaeb55a`。逐步运行下列命令，输出文件必须不存在。

```sh
python -B -m unittest discover -s tests -p test_restriction_oracle.py
python -B -m evaluation.quality.restriction_oracle freeze --cohort dev --questions questions.json --labels labels.json
python -B -m evaluation.quality.restriction_oracle measure --cohort dev --questions questions.json --engine-sha256 "$BASE" --out first.json
python -B -m evaluation.quality.restriction_oracle score --cohort dev --questions questions.json --labels labels.json --run first.json --out first-score.json
python -B -m evaluation.quality.restriction_oracle measure --cohort dev --questions questions.json --engine-sha256 "$CANDIDATE" --out new.json
python -B -m evaluation.quality.restriction_oracle score --cohort dev --questions questions.json --labels labels.json --run new.json --baseline first.json --out new-score.json
```

逆序复查在测量时加 `--reverse`，另设输出文件名。启封后选 `--cohort sealed`，使用该组独立题目、标签与基线响应。
