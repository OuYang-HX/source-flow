# 从命中的实参向上追踪整数范围

在 [guarded_range](shade_guard.md) 的调用模式中增加 `"callers":"locals"`，即可从调用所在的过程继续向上追索本文件的直接调用方。可以同时启用 [helpers](range_helpers.md)，以解释沿途调用的整数函数。

```python
from jstring import Inspector, Request

source = b"""class Palette {
    static void panel(int low, int high) { emit(high - low); }
    static void light(int x) { panel(x, x + 4); }
    static void dark(int x) {
        if (x >= 0 && x <= 7) { panel(0, x + 1); }
    }
}"""
term = b"emit(high - low)"
a = source.index(term)
policy = dict(selection="argument",argument=0,callers="locals",
              minParameter=-20,maxParameter=30,minAllowed=0,maxAllowed=7)
request = Request("Palette.java",a,a+len(term),"guarded_range",policy)
f = Inspector({"Palette.java":source}).decide(request).answer["facts"]["guarded_range"]
assert f["reachedByRoute"] == [51, 8]
assert (f["reached"],f["below"],f["above"]) == (59,0,1)
```

第一个入口的两个实参始终相差 4。第二个入口放行 8 个值，其中 1 个使色号到达 8。队列会保留这个命中点。两条路径上的同一个整数分别计数。`routes` 按入口到命中点的顺序记录每条路径各层的参数和传递程序。`pieces` 的每段在原有四个数前增加从零起算的路径序号。

每个最外层过程只有一个普通整数参数，中间过程可有 1 至 8 个。路径上的守卫、早退和实参变换均会参与重放。某一路径不可达时该路径计为零。全部不可达、没有调用方、存在未解析的调用或别名、递归、超限时都保留复核。最多 8 条路径，每条最多 6 层来访调用，和辅助函数共享展开额度。见[测试](../../tests/test_range_callers.py)。

只对当前显式提供的单个文件及假设的入口范围作答。跨文件调用、运行时分派、回调和其他入口没有得到证明。若不传 `callers`，输入范围仍绑定在命中点所在过程的形参上。SQL 不使用调用方模式。
