# Four contracts over one pair of snapshots

Freeze the [workload and acceptance](overlap_study.py) before changing the
reviewer. Use 24 edited files and four distinct questions per workload.
The object family uses Python calls, helper returns and writes. The text
family uses JavaScript reads and different JSON observers. Overlap selects
the same point four times, independent selection assigns one question to
each point. Keep records in both revisions, including uncertainty.
This measures batching and does not add language or CWE evidence.

Run `python -m evaluation.quality.overlap_study --capture NEW.json` in each
revision and on each system. First compare every rule's items against separate
invocations. After warmup, time five complete batched reviews and keep all
samples. Check the full reports and rendered queue pages on every run outside
the timer. Record peak Python allocation in a separate traced review.
Compare input, report, page and independent rule signatures across systems
and revisions. Publish any overhead or memory tradeoff as well as speedups.
These are in-memory PR workloads with frozen matches, excluding the locator,
Git, page encoding and transport.
