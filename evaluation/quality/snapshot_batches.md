# Git 双快照输入对照

在仓库根目录运行，两个参数依次指向可信的旧版和候选版 Source Flow 根目录，也可直接给出各自的 git_snapshot.py。需要 Python 3.10+ 和支持 SHA-1 格式选项的 Git。脚本直接执行两个分析器文件，仅适用于可信版本。

```sh
python -I -B evaluation/quality/snapshot_batches.py OLD NEW > samples.json
python -B -c "import json; from evaluation.quality.snapshot_batches import summary; print(json.dumps(summary(json.load(open('samples.json'))), indent=2))"
```

临时仓库只含圆形绘图注释。Git 直接写入对象和树，无检出、远程或用户配置。两次提交使用相同路径。以下大小是未压缩内容，逻辑大小按前后两侧逐路径相加，唯一大小按对象去重。

| 组 | 逻辑大小 | 唯一大小 | 关注点 |
| --- | ---: | ---: | --- |
| small | 16 KiB | 12 KiB | 小输入固定成本 |
| single | 20 MiB | 10 MiB | 两侧同一超大对象 |
| shared | 32 MiB | 8 MiB | 四个对象反复共享，含协议头后跨批 |
| distinct | 16 MiB | 16 MiB | 八个不同对象跨批 |

每一对轮换先后顺序，每版每轮独立启动 Python 隔离进程，按表序各调用一次 read_pair。总执行预算 300 秒，每次读取上限 20 秒。前六对用 perf_counter_ns 计时，不开分配追踪。后两对独立使用 tracemalloc，bytes 为读取期间峰值减返回时存活分配，反映暂时多占用的 Python 内存，不含 Git 子进程，不能视为 RSS。建仓、启动解释器、加载分析器及计算摘要都在测量外。文件系统缓存未清空。

summary 核对样本数、顺序、分析器内容哈希和每组两侧提交号、路径、长度、原始内容组成的答案摘要。before、after 为各自中位数，ratio 为逐对候选除以旧版的中位数。两对内存样本只作方向性对照。结果不代表解析、事实查询或整条 PR 流程的性能。
