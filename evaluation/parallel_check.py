"""Run the complete unittest inventory in a bounded number of independent processes."""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from multiprocessing import get_context
import sys
from time import perf_counter
import unittest


def _cases(suite):
    for item in suite:
        if type(item) is unittest.TestSuite:
            yield from _cases(item)
        elif isinstance(item, unittest.TestCase):
            yield item
        else:
            raise ValueError("a custom suite needs its own runner")


def partition(suite, jobs):
    """Never split module/class fixtures. Keep original order inside a worker."""
    if type(jobs) is not int or not 1 <= jobs <= 4:
        raise ValueError("expected one to four workers")
    modules, identities = defaultdict(list), set()
    for case in _cases(suite):
        key = case.id()
        if key in identities:
            raise ValueError("duplicate unittest identity: " + key)
        identities.add(key)
        modules[type(case).__module__].append(case)
    if not modules:
        raise ValueError("empty test inventory")
    slots = [0] * min(jobs,len(modules))
    owners = {}
    for name in sorted(modules, key=lambda k:-len(modules[k])):
        pos = slots.index(min(slots))
        slots[pos] += len(modules[name])
        owners[name] = pos
    groups = [[] for _ in slots]
    for name, cases in modules.items():
        groups[owners[name]].extend(cases)
    return tuple(tuple(g) for g in groups)


class _Result(unittest.TextTestResult):
    def startTestRun(self):
        self.ids = []
        super().startTestRun()

    def startTest(self, test):
        self.ids.append(test.id())
        super().startTest(test)


def run_group(cases):
    planned = [case.id() for case in cases]
    log = StringIO()
    start = perf_counter()
    with redirect_stdout(log), redirect_stderr(log):
        runner = unittest.TextTestRunner(stream=log, verbosity=0, resultclass=_Result, buffer=True)
        result = runner.run(unittest.TestSuite(cases))
    ok = bool(planned) and result.wasSuccessful() and result.ids == planned and result.testsRun == len(planned)
    if result.ids != planned:
        print("Actual test identities disagree with discovery.", file=log)
    return dict(run=result.testsRun, ok=ok, skipped=len(result.skipped), ids=result.ids,
                expectedFailures=len(result.expectedFailures), unexpectedSuccesses=len(result.unexpectedSuccesses),
                failures=len(result.failures), errors=len(result.errors), seconds=perf_counter()-start,
                log="" if ok else log.getvalue())


def _digest(groups):
    return sha256(json.dumps([[test.id() for test in row] for row in groups],
                            separators=(",",":")).encode()).hexdigest()


def _discover(jobs):
    loader = unittest.TestLoader()
    suite = loader.discover("tests")
    if loader.errors:
        raise ValueError("\n".join(loader.errors))
    return partition(suite,jobs)


def _worker(index,jobs,expected):
    # Rediscover in a clean interpreter, as on Windows. Only IDs and the
    # result summary cross the process boundary, never unittest objects.
    groups = _discover(jobs)
    if _digest(groups) != expected:
        raise ValueError("worker discovery differs from parent")
    return run_group(groups[index])


def _execute(groups):
    size = len(groups)
    if size == 1:
        return [run_group(groups[0])]
    expected = _digest(groups)
    with ProcessPoolExecutor(max_workers=size-1, mp_context=get_context("spawn")) as pool:
        jobs = [pool.submit(_worker, i, size, expected) for i in range(1,size)]
        return [run_group(groups[0]), *(f.result() for f in jobs)]


def summarize(groups, results):
    if len(groups) != len(results):
        raise ValueError("missing or duplicate worker result")
    counts = {k:sum(r[k] for r in results)
              for k in ("run","skipped","expectedFailures","unexpectedSuccesses","failures","errors")}
    valid = True
    for cases, reply in zip(groups,results,strict=True):
        ids = [case.id() for case in cases]
        if not reply["ok"] or ids != reply["ids"] or reply["run"] != len(ids):
            valid = False
    counts["ok"] = (valid and counts["run"] > 0 and not any(counts[k] for k in
                    ("errors","failures","unexpectedSuccesses")))
    return counts


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1,5), default=2)
    args = parser.parse_args(argv)
    start = perf_counter()
    groups = _discover(args.jobs)
    results = _execute(groups)
    outcome = summarize(groups, results)
    for i, result in enumerate(results,1):
        print(f"Group {i} ran {result['run']} tests in {result['seconds']:.3f}s, skipped {result['skipped']}")
        if result["log"]:
            print(result["log"],file=sys.stderr)
    print(f"Ran {outcome['run']} tests in {perf_counter()-start:.3f}s")
    if outcome["ok"]:
        print(f"OK (skipped={outcome['skipped']}, expected failures={outcome['expectedFailures']})")
        return 0
    print("FAILED", json.dumps(outcome,sort_keys=True), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
