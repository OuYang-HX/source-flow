# 已声明方言的文档内引用

冻结[独立的结构测试](../../tests/test_schema_documents.py)。只有显式指定
[2020-12](https://json-schema.org/draft/2020-12/json-schema-core#section-8.2)
的文档才解释资源边界、锚点、动态作用域以及递归引用。未声明方言沿用已有单文档指针能力和保护测试。
引用必须能在输入内定位，不根据 URI 取文件或访问网络。按
[RFC 6901](https://www.rfc-editor.org/rfc/rfc6901.html#section-6)
和 [RFC 3986](https://www.rfc-editor.org/rfc/rfc3986.html#section-2.4)
仅解码一次。循环必须经过更小的值，名字冲突、缺少目标和超限仍留队。

使用[固定的公开回归集](shape_public.py)和[逐项对照](shape_delta.py)，
从 [0.207](results/shape_patterns/public.json) 出发，保留 46 文件 1300 个断言，
两个语言入口、300 个教学位置、原顺序和所有未知。公开断言只衡量结构判定，
不折算 CWE 覆盖。分别给出正确、错误、漏留、误留、未知、丢失旧答案和耗时。
