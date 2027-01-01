# 先固定文字片段、字段策略与预期行

[解码](percent_cards.py)和[表单](form_cards.py)两组独立手标，每个问题在校准和留出区各 3 个存在差异、2 个相同、1 个未知。相同标题按十种过程语法和 SQL 各输入一次，共 48 道原题、528 个选点。比较一次和两次解码、原文和一次解码、同名字段的数量上限、额外名字是否允许。只比较实际能到达的两种输入，SQL 另含 NULL 分支。沿用现有[定位器、分母、验收方式](caption_trial.py)，所有判断行和分歧行均应相符。未知和未标注候选留队。[驱动](form_study.py)分别核算选中项和全体候选。

[独立公开对照](public_form.py)仅提取 [Web Platform Tests 固定版本的首个数组](https://github.com/web-platform-tests/wpt/blob/b0099c748bac89b857e77ba9e132123b7db61693/url/urlencoded-parser.any.js)。[文件](https://raw.githubusercontent.com/web-platform-tests/wpt/b0099c748bac89b857e77ba9e132123b7db61693/url/urlencoded-parser.any.js)按原始字节检验，35 条输入、44 个有序字段对，不跳过空输入或重复字段。将每个正文直接嵌入 11 种语法，使用精确选点，分别比较公开输出数组及末尾追加一项的负对照。各语法间复用了相同的 35 条外部原题。记录每个正例是否被拒、负对照是否被接受、未知和不一致。公开组只读文字，不执行脚本、浏览器或网络请求，不将参考答案传给解码器。不将这组数据追加为新的 CWE 场景。
