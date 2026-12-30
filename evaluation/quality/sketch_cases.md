# 教学绘图配对登记

从项目根目录调用 `evaluation.quality.sketch_cases.cases()`，按固定顺序得到 240 对源码字符串。每种语法有六个家族，前四个归 calibration，后两个归 heldout。按家族分组可使同一份基线的四种改动留在同一分区。跨语言共享教学模板，不宜把各语言视为相互独立的实验。

每个家族包含原样 same、文件开头增加一个空行 move、改为直返另一个参数 redirect、改为返回二元算术表达式 opaque。最后一次出现的 picked 是读取位置。标签描述手写的文本改动。样本编号与顺序仅供登记和回查，评估时应仅提交语言、相对文件名和源码。

登记文件位于 [registration.json](results/sketch_cases/registration.json)。按原列表顺序，分别对完整记录、每条去掉 kind 的记录、每条仅含 id 和 kind 的记录执行 `hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()`。计数按配对、家族和分区统计。

运行 `python3 -B -m unittest discover -s tests -p test_sketch_cases.py` 可复核文本结构、分组与登记摘要。检查不编译或执行样本，也不调用分析器。
