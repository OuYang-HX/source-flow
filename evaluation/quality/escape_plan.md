# 跨调用的显式异常来源

给定唯一的绘画助手调用，区分调用是否执行、是否传出异常、外层是否因异常退出，以及二者是否是原样传播的同一次抛出。就算异常种类或抛出位置相同，重新执行抛出语句也会创建新的事件。对应 [CWE-248](https://cwe.mitre.org/data/definitions/248.html) 的有限条件，不推断外部调用方最终行为。

[处理器](escape_cards.py)和[清理](escape_cleanup_cards.py)各 24 个逻辑输入，校准/留出各 12 个，分别含 5 个保留、5 个排除和 2 个保护。Java、Python、JS、TS、TSX、ArkTS 两组，C++ 只取处理器。[适配](escape_sources.py)不运行目标源码。[评分](escape_study.py)用每次抛出新对象的独立解释核对手标，对齐四个输入组合的四种问题。全部未选调用保留。冻结后用 `python -m evaluation.quality.escape_study --capture NEW` 在两个平台采集。
